from __future__ import annotations

from pathlib import Path

import pytest

from app.xray import profiles, xmux

ROOT = Path(__file__).resolve().parents[1]

STANDARD = {
    "maxConcurrency": 0,
    "maxConnections": 3,
    "cMaxReuseTimes": 0,
    "hMaxRequestTimes": "600-900",
    "hMaxReusableSecs": "1800-3000",
    "hKeepAlivePeriod": 0,
}

RF_FAST_ROTATION = {
    "maxConcurrency": 5,
    "maxConnections": 0,
    "cMaxReuseTimes": 0,
    "hMaxRequestTimes": "300-600",
    "hMaxReusableSecs": "900-1800",
    "hKeepAlivePeriod": 0,
}


def test_02208_fixed_presets_match_xray_2699_contract() -> None:
    assert xmux.XMUX_STANDARD_PRESET == STANDARD
    assert xmux.XMUX_REDUCED_PRESET == RF_FAST_ROTATION
    assert profiles.XHTTP_XMUX_RF == RF_FAST_ROTATION
    assert xmux.XMUX_MODE_OPTIONS[1]["title"] == "Для РФ — быстрая ротация"


def test_02208_fixed_presets_replace_only_xmux() -> None:
    source = {
        "headers": {"X-Test": "kept"},
        "padding": "100-200",
        "xmux": {"maxConnections": 99},
    }
    effective = xmux.effective_client_extra(
        {"xhttp_xmux_mode": "auto", "xhttp_extra_client_json": source}
    )
    assert effective["headers"] == {"X-Test": "kept"}
    assert effective["padding"] == "100-200"
    assert effective["xmux"] == STANDARD


def test_02208_manual_form_builds_xmux_and_rejects_conflict() -> None:
    values = xmux.manual_xmux_from_form(
        {
            "xhttp_xmux_maxConcurrency": "5",
            "xhttp_xmux_maxConnections": "0",
            "xhttp_xmux_cMaxReuseTimes": "0",
            "xhttp_xmux_hMaxRequestTimes": "300-600",
            "xhttp_xmux_hMaxReusableSecs": "900-1800",
            "xhttp_xmux_hKeepAlivePeriod": "0",
        }
    )
    assert values == RF_FAST_ROTATION

    with pytest.raises(xmux.XmuxError, match="maxConnections и maxConcurrency"):
        xmux.manual_xmux_from_form(
            {
                "xhttp_xmux_maxConcurrency": "5",
                "xhttp_xmux_maxConnections": "3",
                "xhttp_xmux_cMaxReuseTimes": "0",
                "xhttp_xmux_hMaxRequestTimes": "600-900",
                "xhttp_xmux_hMaxReusableSecs": "1800-3000",
                "xhttp_xmux_hKeepAlivePeriod": "0",
            }
        )


def test_02208_manual_form_rejects_bad_ranges() -> None:
    with pytest.raises(xmux.XmuxError, match="hMaxRequestTimes"):
        xmux.manual_xmux_from_form(
            {
                "xhttp_xmux_maxConcurrency": "0",
                "xhttp_xmux_maxConnections": "3",
                "xhttp_xmux_cMaxReuseTimes": "0",
                "xhttp_xmux_hMaxRequestTimes": "900-600",
                "xhttp_xmux_hMaxReusableSecs": "1800-3000",
                "xhttp_xmux_hKeepAlivePeriod": "0",
            }
        )


def test_02208_ui_has_two_locked_presets_manual_fields_and_raw_json() -> None:
    partial = (ROOT / "app/web/templates/_xray_xmux_settings.html").read_text(encoding="utf-8")
    assert "Стандартный" in partial
    assert "Для РФ — быстрая ротация" in partial
    assert "Ручной" in partial
    assert "Client Extra JSON" in partial
    assert "Для РФ — уменьшенный" not in partial
    assert "XMUX · Xray 26.11.9" in partial
    assert "Xray-core 26.7.28" not in partial
    for key in (
        "maxConcurrency",
        "maxConnections",
        "cMaxReuseTimes",
        "hMaxRequestTimes",
        "hMaxReusableSecs",
        "hKeepAlivePeriod",
    ):
        assert f'name="xhttp_xmux_{key}"' in partial


def test_02208_xray_runtime_is_pinned_to_official_2699_asset() -> None:
    versions = (ROOT / "vendor/cores/VERSIONS.env").read_text(encoding="utf-8")
    sums = (ROOT / "vendor/cores/SHA256SUMS").read_text(encoding="utf-8")
    installer = (ROOT / "install.sh").read_text(encoding="utf-8")

    assert profiles.XRAY_MINIMUM_VERSION == "26.9.30"
    assert "XRAY_VERSION=v26.9.30-sg1" in versions
    assert 'XRAY_REQUIRED_VERSION="v26.9.30"' in installer
    assert 'XRAY_MINIMUM_VERSION="v26.9.30"' in installer
    assert (
        "d341354604dbbe8a3cb2c54ce024a3d7ae4c25976141697198113207837938a0  "
        "Xray-linux-64.zip"
    ) in sums


def test_2307_manual_xmux_keepalive_signed_and_bounded() -> None:
    fields = {f"xhttp_xmux_{key}": str(value) for key, value in STANDARD.items()}
    fields["xhttp_xmux_hKeepAlivePeriod"] = "-1"
    assert xmux.manual_xmux_from_form(fields)["hKeepAlivePeriod"] == -1
    fields["xhttp_xmux_hKeepAlivePeriod"] = "1-5"
    with pytest.raises(xmux.XmuxError, match="hKeepAlivePeriod"):
        xmux.manual_xmux_from_form(fields)
    fields["xhttp_xmux_hKeepAlivePeriod"] = "0"
    fields["xhttp_xmux_maxConnections"] = "2147483648"
    with pytest.raises(xmux.XmuxError, match="maxConnections"):
        xmux.manual_xmux_from_form(fields)


@pytest.mark.parametrize("key,value", [
    ("maxConnections", True),
    ("maxConcurrency", 1.5),
    ("hMaxRequestTimes", "20-10"),
    ("hMaxReusableSecs", "9" * 5000),
    ("hKeepAlivePeriod", "9" * 5000),
    ("hKeepAlivePeriod", "1-5"),
    ("maxConnections", {"from": 1}),
])
def test_2307_raw_manual_json_rejects_bad_known_values(key, value):
    with pytest.raises(xmux.XmuxError, match=key):
        xmux.validate_manual_json({"xmux": {key: value}})


def test_2307_manual_form_preserves_future_xmux_fields(monkeypatch):
    from types import SimpleNamespace
    captured = {}
    monkeypatch.setattr(xmux, "get_connection_settings", lambda _: SimpleNamespace(
        host="203.0.113.10", port=443, config={"xhttp_xmux_mode": "expert",
        "xhttp_extra_client_json": {"xmux": {"futureField": 123}, "h2Params": {"x": 1}}}))
    monkeypatch.setattr(xmux, "update_connection_settings",
        lambda _engine, _host, _port, config: captured.update(config) or True)
    form = {f"xhttp_xmux_{key}": str(value) for key, value in STANDARD.items()}
    form["xhttp_xmux_mode"] = "expert"
    xmux.update_from_form(form)
    assert captured["xhttp_extra_client_json"]["xmux"] == dict(STANDARD, futureField=123)
    assert captured["xhttp_extra_client_json"]["h2Params"] == {"x": 1}


def test_2307_existing_manual_export_is_not_rewritten():
    saved = {"xmux": {"maxConnections": 2, "hKeepAlivePeriod": -1, "futureField": 123}}
    assert xmux.effective_client_extra({"xhttp_xmux_mode": "expert", "xhttp_extra_client_json": saved}) == saved
