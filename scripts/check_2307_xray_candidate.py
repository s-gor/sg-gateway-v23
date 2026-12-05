"""Stage the pinned Xray candidate and exercise actual configuration builders.

No service install, release, root access, vendor overwrite or live credentials.
Parser PASS is not a REALITY handshake, Cascade egress, or load-test PASS.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlencode
import zipfile

from app.cascade.adapters import xray_outbound
from app.xray.encryption import build_mlkem_pair
from app.xray.sg_panel_vless import reality_tcp_inbound, reality_tcp_link, xhttp_reality_inbound, xhttp_reality_link
from app.xray.xmux import XMUX_STANDARD_PRESET, XMUX_REDUCED_PRESET
from scripts.stage_2307_engine_assets import download_asset
from scripts.verify_2307_engine_bundle import parse_lock


def command(binary: Path, *args: str) -> str:
    result = subprocess.run([str(binary), *args], capture_output=True, text=True, timeout=30)
    if result.returncode:
        # CLI output may contain generated test key material, so do not dump it.
        raise RuntimeError(f"Xray {args[0]} failed: exit {result.returncode}")
    return result.stdout + result.stderr


def field(output: str, *names: str) -> str:
    for name in names:
        match = re.search(r"(?im)^" + re.escape(name) + r":\s*(\S+)\s*$", output)
        if match:
            return match.group(1)
    raise RuntimeError("Missing CLI output field: " + "/".join(names))


def check(binary: Path, root: Path) -> None:
    version = command(binary, "version").splitlines()[0]
    if "Xray 26.11.9 " not in version:
        raise RuntimeError("Unexpected candidate version")
    uuid = "11111111-1111-4111-8111-111111111111"
    sid = "0123456789abcdef"
    key = command(binary, "x25519")
    private = field(key, "PrivateKey")
    public = field(key, "Password", "Password (PublicKey)", "PublicKey")
    kem = command(binary, "mlkem768")
    enc, dec = build_mlkem_pair(field(kem, "Seed", "PrivateKey"), field(kem, "Client", "PublicKey", "Password (PublicKey)"))
    pq = command(binary, "mldsa65")
    seed, verify = field(pq, "Seed"), field(pq, "Verify")
    user = {"id": uuid, "flow": "xtls-rprx-vision"}
    common = dict(clients=[user], port=39991, dest="example.com:443", server_name="example.com",
                  private_key=private, short_id=sid, listen="127.0.0.1")
    tcp = reality_tcp_inbound(**common)
    xhttp = xhttp_reality_inbound(**common, path="/test-xhttp", decryption=dec)
    path = root / "config.json"

    def parser(label: str, inbound: dict | None = None, outbound: dict | None = None) -> None:
        cfg = {"log": {"loglevel": "warning"},
               "inbounds": [inbound] if inbound else [],
               "outbounds": [outbound or {"protocol": "freedom"}]}
        path.write_text(json.dumps(cfg), encoding="utf-8")
        try:
            command(binary, "run", "-test", "-config", str(path))
        except RuntimeError as exc:
            raise RuntimeError("Candidate parser failed: " + label) from exc
        print("PARSER PASS:", label)

    parser("legacy REALITY TCP inbound", inbound=tcp)
    parser("legacy XHTTP REALITY inbound with ML-KEM", inbound=xhttp)
    tcp["streamSettings"]["realitySettings"]["mldsa65Seed"] = seed
    parser("ML-DSA-65 REALITY inbound", inbound=tcp)
    link_args = dict(uuid=uuid, host="127.0.0.1", port=39991, title="lab",
                     fingerprint="hellochrome_155", server_name="example.com",
                     public_key=public, short_id=sid)
    tcp_uri = reality_tcp_link(**link_args)
    parser("Chrome 155 REALITY outbound", outbound=xray_outbound({"id": "reality_tcp", "payload": tcp_uri}))
    pq_out = xray_outbound({"id": "reality_tcp", "payload": tcp_uri})
    pq_out["streamSettings"]["realitySettings"]["mldsa65Verify"] = verify
    parser("ML-DSA-65 REALITY outbound", outbound=pq_out)
    for mode in ("auto", "stream-one", "stream-up", "packet-up"):
        for preset, xmux in (("standard", XMUX_STANDARD_PRESET), ("reduced", XMUX_REDUCED_PRESET),
                             ("manual", dict(XMUX_STANDARD_PRESET, hKeepAlivePeriod=-1))):
            uri = xhttp_reality_link(**link_args, path="/test-xhttp", encryption=enc,
                                     client_mode=mode, xmux=xmux)
            out = xray_outbound({"id": "xhttp_reality", "payload": uri})
            parser(f"XHTTP REALITY {mode} / {preset}", outbound=out)
            params = {"security": "tls", "type": "xhttp", "sni": "example.com",
                      "fp": "hellochrome_155", "path": "/test-xhttp", "mode": mode,
                      "encryption": enc, "flow": "xtls-rprx-vision", "extra": json.dumps({"xmux": xmux})}
            uri = f"vless://{uuid}@127.0.0.1:39991?" + urlencode(params)
            out = xray_outbound({"id": "xhttp_tls", "payload": uri})
            parser(f"XHTTP TLS {mode} / {preset}", outbound=out)


def main() -> None:
    entry = next(item for item in parse_lock()["assets"] if item["engine"] == "xray")
    with tempfile.TemporaryDirectory(prefix="sg2307-xray-") as temp:
        root = Path(temp)
        download_asset(root, entry)
        with zipfile.ZipFile(root / entry["file"]) as bundle:
            with bundle.open("xray") as source, (root / "xray").open("wb") as target:
                shutil.copyfileobj(source, target)
        binary = root / "xray"
        binary.chmod(0o700)
        check(binary, root)
    print("Candidate parser checks complete; live and SG1 compatibility gates remain open.")


if __name__ == "__main__":
    main()
