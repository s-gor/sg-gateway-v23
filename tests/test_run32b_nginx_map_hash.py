from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _extract(text: str, start: str, end: str) -> str:
    begin = text.index(start) + len(start)
    finish = text.index(end, begin)
    return text[begin:finish].strip() + "\n"


def _run_python(script: str, config: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-", str(config)],
        input=script,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def _duplicate_stream_config() -> str:
    return """user www-data;
events {}
http {
    server_names_hash_bucket_size 32;
    server_names_hash_bucket_size 64;
}
stream {
    map_hash_bucket_size 32;
    map_hash_bucket_size 128;
    include /etc/nginx/stream-conf.d/sg-gateway-443.conf;
}
"""


def test_installer_normalizes_duplicate_hash_directives(tmp_path: Path) -> None:
    source = (ROOT / "install.sh").read_text(encoding="utf-8")
    script = _extract(
        source,
        "python3 - /etc/nginx/nginx.conf <<'PYNGINXMAIN'\n",
        "\nPYNGINXMAIN",
    )
    config = tmp_path / "nginx.conf"
    config.write_text(_duplicate_stream_config(), encoding="utf-8")

    _run_python(script, config)
    body = config.read_text(encoding="utf-8")

    assert body.count("server_names_hash_bucket_size 128;") == 1
    assert body.count("map_hash_bucket_size 128;") == 1
    assert "map_hash_bucket_size 32;" not in body


def test_panel_access_normalizes_duplicate_stream_map_hash(tmp_path: Path) -> None:
    source = (ROOT / "deploy/configure-panel-access.sh").read_text(encoding="utf-8")
    anchor = "ensure_stream_include(){ python3 - \"$NGINX_MAIN\" <<'PY'\n"
    script = _extract(source, anchor, "\nPY\n}")
    config = tmp_path / "nginx.conf"
    config.write_text(_duplicate_stream_config(), encoding="utf-8")

    _run_python(script, config)
    body = config.read_text(encoding="utf-8")

    assert body.count("server_names_hash_bucket_size 128;") == 1
    assert body.count("map_hash_bucket_size 128;") == 1
    assert "map_hash_bucket_size 32;" not in body


def test_full_uninstall_removes_sg_map_hash_residue(tmp_path: Path) -> None:
    source = (ROOT / "deploy/full-uninstall-ubuntu.sh").read_text(encoding="utf-8")
    script = _extract(
        source,
        "python3 - /etc/nginx/nginx.conf <<'PYNGINXCLEAN'\n",
        "\nPYNGINXCLEAN",
    )
    config = tmp_path / "nginx.conf"
    config.write_text(
        """events {}
http {}
# SG_GATEWAY_PLACEHOLDER_80_443_V3
stream {
    map_hash_bucket_size 128;
    include /etc/nginx/stream-conf.d/sg-gateway-443.conf;
}
""",
        encoding="utf-8",
    )

    _run_python(script, config)
    body = config.read_text(encoding="utf-8")

    assert "sg-gateway-443.conf" not in body
    assert "SG_GATEWAY_PLACEHOLDER_80_443_V3" not in body
    assert "map_hash_bucket_size 128;" not in body


def test_run32b_keeps_vless_reality_channels() -> None:
    template = (ROOT / "app/web/templates/cascade.html").read_text(encoding="utf-8")
    bundle = (ROOT / "app/cascade/bundle.py").read_text(encoding="utf-8")
    runtime = (ROOT / "app/cascade/runtime.py").read_text(encoding="utf-8")

    for channel_id in ("reality_tcp", "xhttp_reality"):
        assert channel_id in template
        assert channel_id in bundle
        assert channel_id in runtime


def test_stream_hash_precedes_include_on_fresh_existing_and_retry(tmp_path: Path) -> None:
    sources = (
        (ROOT / "install.sh", "python3 - /etc/nginx/nginx.conf <<'PYNGINXMAIN'\n", "\nPYNGINXMAIN"),
        (ROOT / "deploy/configure-panel-access.sh", "ensure_stream_include(){ python3 - \"$NGINX_MAIN\" <<'PY'\n", "\nPY\n}"),
    )
    direct = "include /etc/nginx/stream-conf.d/sg-gateway-443.conf;"
    bucket = "map_hash_bucket_size 128;"
    for source, start, end in sources:
        script = _extract(source.read_text(encoding="utf-8"), start, end)
        for initial in (
            "events {}\nhttp {}\n#stream {\n#}\n",
            "events {}\nhttp {}\nstream {\n    # existing stream\n}\n",
            "events {}\nhttp {}\n#stream {\n#}\nstream {\n    " + direct + "\n    " + bucket + "\n}\n",
            _duplicate_stream_config(),
        ):
            config = tmp_path / "nginx.conf"
            config.write_text(initial, encoding="utf-8")
            for _ in range(3):
                _run_python(script, config)
                body = config.read_text(encoding="utf-8")
                assert body.count(bucket) == 1, body
                assert body.count(direct) == 1, body
                assert body.index(bucket) < body.index(direct), body
                assert "\n#stream {\n    " not in body, body
