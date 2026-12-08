import ipaddress
import json
import pytest
from scripts import build_sg_geofiles as g

def test_sources_independent_and_pinned():
    assert all("speedeminer" not in url.lower() for url, _ in g.SOURCES.values())
    assert all("latest" not in url for url, _ in g.SOURCES.values())

def test_ip_aggregation_both_families():
    src = {"countryCode":"BY","exportMode":"aggregated",
           "prefixes":{"ipv4":["5.44.44.0/25","5.44.44.128/25"],"ipv6":["2a02:100::/32"]}}
    nets = g.country_networks(json.dumps(src).encode(), "BY")
    assert [str(n) for n in nets] == ["5.44.44.0/24","2a02:100::/32"]
    msg = g.ip_category("BY", nets)
    assert g.parse(g.serialize({"BY":msg}))["BY"] == msg
    with pytest.raises(ValueError):
        g.country_networks(json.dumps(src).encode(),"KZ")
    src["prefixes"]["ipv4"] = ["0.0.0.0/0"]
    with pytest.raises(ValueError):
        g.country_networks(json.dumps(src).encode(),"BY")

def test_domain_category_dedup_without_losing_rule_attributes():
    rule = g.suffix_rule("by")
    attr = rule + g.field(3,g.field(1,b"test"))
    msg = g.field(1,b"BY") + g.field(2,rule) + g.field(2,attr)
    out = g.domain_category("RU-REGIONAL",[msg,msg],("by","kz"))
    assert [v for n,w,v,_ in g.fields(out) if (n,w)==(2,2)] == [rule,attr,g.suffix_rule("kz")]

def test_preserve_exact_existing_categories_and_reproducibility(tmp_path, monkeypatch):
    item = lambda name, val: g.field(1,name.encode())+g.field(2,val)
    sites = {k:item(k,b"base-"+k.encode()) for k in g.SITE_REQUIRED}
    ips = {k:item(k,b"base-"+k.encode()) for k in ("RU","PRIVATE","RU-BLOCKED")}
    security = {k:item(k,b"security-"+k.encode()) for k in ("MALWARE","PHISHING","CRYPTOMINERS")}
    datasets = {"standard_site":g.serialize(sites),"standard_ip":g.serialize(ips),
        "security":g.serialize(security),"tracking":b"tracker.example.org\n"}
    for cc,prefix in [("RU","5.44.40.0/24"),("BY","5.44.41.0/24"),("KZ","5.44.42.0/24")]:
        datasets["country_"+cc.lower()] = json.dumps({"countryCode":cc,"exportMode":"aggregated",
            "prefixes":{"ipv4":[prefix],"ipv6":["2a02:100::/32"]}}).encode()
    monkeypatch.setattr(g,"read_source",lambda k,cache:datasets[k])
    first, second = tmp_path/"first", tmp_path/"second"
    g.build(tmp_path, first)
    g.build(tmp_path, second)
    assert {p.name:p.read_bytes() for p in first.iterdir()} == {p.name:p.read_bytes() for p in second.iterdir()}
    new_sites = g.parse((first/"geosite.dat").read_bytes())
    new_ips = g.parse((first/"geoip.dat").read_bytes())
    assert new_sites["CATEGORY-RU"] == sites["CATEGORY-RU"]
    assert new_ips["RU"] == ips["RU"]
    assert new_ips["PRIVATE"] == ips["PRIVATE"]
    assert new_ips["RU-BLOCKED"] == ips["RU-BLOCKED"]
    assert {"BY","KZ","RU-DELEGATED","RU-REGIONAL"} <= new_ips.keys()
    assert {"TRACKING","MALWARE","PHISHING","CRYPTOMINERS","CATEGORY-BY","CATEGORY-KZ","RU-REGIONAL"} <= new_sites.keys()


def test_independent_geo_update_preserves_every_persisted_route(tmp_path, monkeypatch):
    from app.routing import geofiles as gf
    from types import SimpleNamespace
    managed = tmp_path / "routing.json"
    old = {"routing":{"domainStrategy":"IPOnDemand","rules":[
        {"type":"field","domain":["geosite:tracking"],"outboundTag":"block"},
        {"type":"field","domain":["geosite:category-ru"],"outboundTag":"direct4"},
        {"type":"field","ip":["geoip:ru"],"outboundTag":"direct6"},
        {"type":"field","domain":["geosite:ru-blocked"],"outboundTag":"warp6"},
        {"type":"field","network":"tcp,udp","outboundTag":"cascade6"}]}}
    managed.write_text(json.dumps(old))
    monkeypatch.setattr(gf,"managed_routing_path",lambda:managed)
    monkeypatch.setattr(gf,"_active_family",lambda:"standard")
    def no_runtime_view():
        raise AssertionError("must preserve persisted rules, not paused runtime rules")
    monkeypatch.setattr(gf,"load_managed_fragment",no_runtime_view)
    report = SimpleNamespace(source_id="sg_geofiles", family="standard",
        geoip=SimpleNamespace(categories=("private","ru","ru-regional","ru-delegated","by","kz")),
        geosite=SimpleNamespace(categories=("tracking","category-ru","ru-blocked","ru-regional","category-by","category-kz")),
        missing_active_categories=())
    for source in ("sg_geofiles","upload"):
        report.source_id = source
        plan, info = gf._plan_routing_for_candidate(report,block_ads=False,
                 block_windows_telemetry=False,block_torrent=False)
        assert plan == old
        assert info["policy_source"] == "hybrid-preserve"
        assert not info["blockers"]
    report.geosite.categories = tuple(x for x in report.geosite.categories if x != "tracking")
    _, info = gf._hybrid_preserved_plan(report)
    assert any("geosite:tracking" in x for x in info["blockers"])

def test_native_source_card():
    from app.routing import geofiles as gf
    from pathlib import Path
    assert gf._source("sg_geofiles")["label"] == "SG-GeoFiles Hybrid"
    template = (Path(__file__).resolve().parents[1] / "app/web/templates/_geofiles_panel.html").read_text()
    assert 'data-source-info="sg_geofiles"' in template
    assert "value === 'sg_geofiles' ? 'upload' : value" in template
