#!/usr/bin/env python3
"""Stage and verify the exact SG-GeoFiles Hybrid 01 pair in a disposable build tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

EXPECTED = {
    "geoip.dat": "9bf9a2e1d0c535588c44d6c43b2a24b09325f9e9730e3df9ebf778dd52fcb12d",
    "geosite.dat": "1751e489b4c34c3962b06c4c83a921ac48de1963178c5236a8d15e70ab420dc0",
}
XRAY_SHA = "e87bce586acdb9136aa5b1f1d9c8db9f1ea1d145b6d86368c7f6f662f9f6a66d"

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def validate_pair(path):
    manifest = json.loads((path / "manifest.json").read_text())
    for name, expected in EXPECTED.items():
        p = path / name
        if not p.is_file() or sha(p) != expected:
            raise ValueError(f"{name}: wrong SG-GeoFiles 01 snapshot")
        report = manifest["files"][name]
        if report["sha256"] != expected or report["bytes"] != p.stat().st_size:
            raise ValueError(f"{name}: manifest mismatch")
    ip = manifest["files"]["geoip.dat"]["categories"]
    site = manifest["files"]["geosite.dat"]["categories"]
    if not {"private","ru","ru-blocked","by","kz","ru-delegated","ru-regional"} <= ip.keys():
        raise ValueError("required GeoIP categories missing")
    if not {"private","category-ru","tld-ru","ru-blocked","category-ads-all","tracking",
            "malware","phishing","cryptominers","win-spy","category-by","category-kz","ru-regional"} <= site.keys():
        raise ValueError("required GeoSite categories missing")
    if any("speedeminer" in s["url"].lower() for s in manifest["sources"].values()):
        raise ValueError("unexpected upstream")
    return manifest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    target = root / "assets/geofiles"
    country = root / "assets/geoip/sg-country-geoip.dat"
    country_digest = sha(country)
    with tempfile.TemporaryDirectory(prefix="sg-embedded-geofiles-") as tmp:
        tmp = Path(tmp)
        for out in (tmp/"first", tmp/"second"):
            subprocess.run([sys.executable,str(root/"scripts/build_sg_geofiles.py"),
                            "--cache",str(args.cache.resolve()),"--out",str(out)],check=True)
            validate_pair(out)
        files = ("geoip.dat","geosite.dat","manifest.json","SHA256SUMS.txt")
        for name in files:
            if sha(tmp/"first"/name) != sha(tmp/"second"/name):
                raise ValueError("non-reproducible file: " + name)
        first = tmp/"first"
        manifest = validate_pair(first)
        with zipfile.ZipFile(root/"vendor/cores/Xray-linux-64.zip") as z:
            binary = tmp/"xray"
            with z.open("xray") as source, binary.open("wb") as dest:
                shutil.copyfileobj(source,dest)
        if sha(binary) != XRAY_SHA:
            raise ValueError("unexpected vendor Xray")
        binary.chmod(0o755)
        rules = [{"type":"field", key:[prefix+category], "outboundTag":"direct"}
                 for filename,key,prefix in (("geosite.dat","domain","geosite:"),("geoip.dat","ip","geoip:"))
                 for category in manifest["files"][filename]["categories"]]
        cfg = {"log":{"loglevel":"warning"},"inbounds":[{"port":18089,"listen":"127.0.0.1",
                 "protocol":"socks","settings":{"udp":True}}],
                 "outbounds":[{"protocol":"freedom","tag":"direct"},{"protocol":"blackhole","tag":"block"}],
                 "routing":{"domainStrategy":"IPIfNonMatch","rules":rules}}
        config = tmp/"parser.json"
        config.write_text(json.dumps(cfg))
        subprocess.run([str(binary),"run","-test","-config",str(config)],check=True,
                       env={**os.environ,"XRAY_LOCATION_ASSET":str(first)})
        target.mkdir(parents=True,exist_ok=True)
        for name in files:
            shutil.copyfile(first/name,target/name)
        validate_pair(target)
        if sha(country) != country_digest:
            raise ValueError("country database changed")
    print("Embedded SG-GeoFiles 01: exact pair, reproducible, vendor Xray parser PASS; country database unchanged")

if __name__ == "__main__":
    main()
