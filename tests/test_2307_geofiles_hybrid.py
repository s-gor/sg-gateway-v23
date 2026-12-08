from pathlib import Path
import json
import pytest
from scripts import build_2307_geofiles_hybrid as h

def item(name, payload):
    return h.field(1, name.encode()) + h.field(2, payload)

def test_categories_roundtrip_and_attributes_preserved():
    payload = h.vi(8) + h.vi(2) + h.field(2, b"example.org") + h.field(3, h.field(1, b"test"))
    msg = item("RU", payload)
    original = h.serialize({"RU": msg})
    assert h.parse(original) == {"RU": msg}
    selected = {}
    h.select(selected, "RU-REGIONAL", h.parse(original), ("RU",))
    assert h.parse(h.serialize(selected))["RU-REGIONAL"] == item("RU-REGIONAL", payload)

def test_rejects_bad_inputs():
    with pytest.raises(ValueError):
        h.parse(b"\x0a\xff")
    with pytest.raises(ValueError):
        h.parse(h.field(1, item("RU", b"x")) * 2)
    with pytest.raises(ValueError):
        h.select({}, "PHISHING", {}, ("PHISHING",))
    with pytest.raises(ValueError):
        h.parse(h.field(1, h.field(1, b"RU")))

def test_hybrid_preserves_standard_and_separates_regional(tmp_path, monkeypatch):
    s = {k: item(k, b"standard-"+k.encode()) for k in h.SITE_REQUIRED}
    ip = {k: item(k, b"standard-"+k.encode()) for k in ("RU", "PRIVATE")}
    regional = {"RU": item("RU", b"regional"), "BLOCK": item("BLOCK", b"unrelated")}
    security = {k: item(k, b"security-"+k.encode()) for k in ("MALWARE", "PHISHING", "CRYPTOMINERS")}
    datasets = {"security": h.serialize(security), "tracking": b"! comment\ntracker.example.org\n",
                "standard_site":h.serialize(s), "standard_ip":h.serialize(ip),
                "regional_site":h.serialize(regional), "regional_ip":h.serialize({"RU":regional["RU"]})}
    monkeypatch.setattr(h, "read_source", lambda key, cache: datasets[key])
    out = tmp_path / "out"
    h.build(tmp_path, out)
    sites = h.parse((out / "geosite.dat").read_bytes())
    ips = h.parse((out / "geoip.dat").read_bytes())
    assert sites["CATEGORY-RU"] == s["CATEGORY-RU"]
    assert ips["RU"] == ip["RU"]
    assert ips["RU-REGIONAL"] == h.rename(regional["RU"], "RU-REGIONAL")
    assert sites["SPEEDE-BLOCK"] == h.rename(regional["BLOCK"], "SPEEDE-BLOCK")
    assert sites["RU-BLOCKED"] == s["RU-BLOCKED"]
    assert "BLOCK" not in sites
    first = (out / "manifest.json").read_bytes()
    h.build(tmp_path, out)
    assert (out / "manifest.json").read_bytes() == first


def test_tracker_is_exact_host_not_entire_parent():
    m = h.tracking_category(b"tracker.example.org\ntracker.example.org\n")
    inner = [v for n,w,v,_ in h.fields(m) if (n,w)==(2,2)]
    assert len(inner) == 1
    assert [(n,w,v) for n,w,v,_ in h.fields(inner[0])] == [(1,0,3),(2,2,b"tracker.example.org")]
    with pytest.raises(ValueError):
        h.tracking_category(b"||example.org^")


def test_preserve_persisted_ipv6_cascade_warp_and_security(tmp_path, monkeypatch):
    from app.routing import geofiles as g
    from types import SimpleNamespace
    managed = tmp_path / "routing.json"
    fragment = {"routing":{"domainStrategy":"IPOnDemand","rules":[
        {"type":"field","domain":["geosite:tracking"],"outboundTag":"block"},
        {"type":"field","domain":["geosite:category-ru"],"outboundTag":"direct4"},
        {"type":"field","ip":["geoip:ru"],"outboundTag":"direct6"},
        {"type":"field","domain":["geosite:ru-blocked"],"outboundTag":"warp6"},
        {"type":"field","network":"tcp,udp","outboundTag":"cascade6"}]}}
    managed.write_text(json.dumps(fragment))
    monkeypatch.setattr(g, "managed_routing_path", lambda: managed)
    monkeypatch.setattr(g, "_active_family", lambda: "standard")
    def no_runtime_view():
        raise AssertionError("must not load paused runtime rules")
    monkeypatch.setattr(g, "load_managed_fragment", no_runtime_view)
    report = SimpleNamespace(geoip=SimpleNamespace(categories=("private","ru","ru-regional")),
        geosite=SimpleNamespace(categories=("tracking","category-ru","ru-blocked","ru-regional","speede-block")),
        missing_active_categories=(), family="standard")
    result, plan = g._plan_routing_for_candidate(report, block_ads=False,
                                                block_windows_telemetry=False, block_torrent=False)
    assert result == fragment
    assert plan["policy_source"] == "hybrid-preserve"
    assert plan["blockers"] == []
    report.geosite.categories = ("category-ru","ru-blocked","ru-regional","speede-block")
    _, plan = g._hybrid_preserved_plan(report)
    assert any("geosite:tracking" in b for b in plan["blockers"])
