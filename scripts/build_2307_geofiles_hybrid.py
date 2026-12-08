#!/usr/bin/env python3
"""Build a deterministic opt-in GeoFiles pair; never activate or publish it."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.request import urlopen

SOURCES = {
    "regional_site": ("https://github.com/SpeedeMiner/Geosite-ru-light/releases/download/latest-optimized/geosite_RU.dat", "ba098e91e33193ebb248a195f1fea7362662e45ad6ae8d3ac716fddc8e98b108"),
    "regional_ip": ("https://github.com/SpeedeMiner/Geoip-ru-server/releases/download/latest-geoip-client-v41/geoip_RU.dat", "0db828bfef71a1217d2f65ec143b5290e6c88b0fb93085d680bd6987caf86186"),
    "standard_site": ("https://github.com/runetfreedom/russia-v2ray-rules-dat/releases/download/202612080432/geosite.dat", "f3990c612876f94f79b58a0d08d73643a150909950f923046285fc68429f9ffc"),
    "standard_ip": ("https://github.com/runetfreedom/russia-v2ray-rules-dat/releases/download/202612080432/geoip.dat", "c85eff994bec05525cbced5268fa35c5fc56d10e5a6afb72b5304742c4fa080e"),
}
# Do not conflate BLOCK (SpeedeMiner), ads and Russian restrictions.
# Existing Russian-only names retain their upstream meanings.
SITE_REQUIRED = {
    "CATEGORY-RU": ("CATEGORY-RU",),
    "TLD-RU": ("TLD-RU",),
    "PRIVATE": ("PRIVATE",),
    "RU-BLOCKED": ("RU-BLOCKED",),
    "CATEGORY-ADS-ALL": ("CATEGORY-ADS-ALL",),
    "TRACKING": ("TRACKING", "CATEGORY-TRACKER", "CATEGORY-TRACKERS", "TRACKERS"),
    "MALWARE": ("MALWARE", "CATEGORY-MALWARE", "CATEGORY-MALICIOUS", "MALICIOUS"),
    "PHISHING": ("PHISHING", "CATEGORY-PHISHING"),
    "WIN-SPY": ("WIN-SPY",),
}
SITE_OPTIONAL = ("CATEGORY-ADS", "RU-AVAILABLE-ONLY-INSIDE", "CATEGORY-CRYPTOMINERS",
                 "CATEGORY-CRYPTO", "CRYPTOMINERS", "MINERS", "RU-BLOCKED-ALL")
# Do not include RU-BLOCKED-ALL by default; it is a separate, very large list.
SITE_OPTIONAL = tuple(x for x in SITE_OPTIONAL if x != "RU-BLOCKED-ALL")
MAX_INPUT = 160 * 1024 * 1024

def digest(data):
    return hashlib.sha256(data).hexdigest()

def vi(n):
    if n < 0:
        raise ValueError("negative varint")
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return bytes(out)

def read_vi(data, pos):
    n = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            raise ValueError("truncated varint")
        b = data[pos]
        pos += 1
        n |= (b & 127) << shift
        if not b & 128:
            return n, pos
    raise ValueError("oversized varint")

def field(n, payload):
    return vi(n << 3 | 2) + vi(len(payload)) + payload

def fields(data):
    pos = 0
    while pos < len(data):
        start = pos
        key, pos = read_vi(data, pos)
        n, wire = key >> 3, key & 7
        if not n:
            raise ValueError("invalid field")
        if wire == 2:
            size, pos = read_vi(data, pos)
            end = pos + size
            value = data[pos:end]
        elif wire == 0:
            value, end = read_vi(data, pos)
        elif wire in (1, 5):
            end = pos + (8 if wire == 1 else 4)
            value = data[pos:end]
        else:
            raise ValueError("unsupported wire type")
        if end > len(data):
            raise ValueError("truncated field")
        yield n, wire, value, data[start:end]
        pos = end

def parse(data):
    result = {}
    for n, wire, message, _ in fields(data):
        if (n, wire) != (1, 2):
            raise ValueError("unexpected list field")
        parts = list(fields(message))
        names = [v.decode("ascii").upper() for n, w, v, _ in parts if (n,w)==(1,2)]
        if len(names) != 1 or names[0] in result:
            raise ValueError("missing or duplicate category")
        if not any((n,w)==(2,2) for n,w,_,_ in parts):
            raise ValueError("empty category: " + names[0])
        result[names[0]] = message
    return result

def rename(message, name):
    return b"".join(field(1, name.encode("ascii")) if (n,w)==(1,2) else raw
                    for n,w,_,raw in fields(message))

def select(dst, output_name, src, choices, required=True):
    chosen = next((name for name in choices if name in src), None)
    if chosen is None:
        if required:
            raise ValueError("missing required category: " + output_name)
        return
    if output_name in dst:
        raise ValueError("duplicate output category: " + output_name)
    dst[output_name] = rename(src[chosen], output_name)
    return chosen

def serialize(categories):
    return b"".join(field(1, categories[name]) for name in sorted(categories))

def read_source(key, cache):
    url, expected = SOURCES[key]
    p = cache / (key + ".dat")
    if p.exists():
        data = p.read_bytes()
    else:
        with urlopen(url, timeout=90) as r:
            data = r.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT or digest(data) != expected:
        raise ValueError("source size/hash mismatch: " + key)
    if not p.exists():
        p.write_bytes(data)
    return data

def build(cache, out):
    inputs = {k: read_source(k, cache) for k in SOURCES}
    base_site, base_ip = parse(inputs["standard_site"]), parse(inputs["standard_ip"])
    regional_site, regional_ip = parse(inputs["regional_site"]), parse(inputs["regional_ip"])
    site, ip, provenance = {}, {}, {}
    for name, choices in SITE_REQUIRED.items():
        selected = select(site, name, base_site, choices)
        provenance["geosite:" + name.lower()] = "standard_site:" + selected
        # Keep original source aliases, so existing manually saved rules survive.
        if selected != name and selected not in site:
            select(site, selected, base_site, (selected,))
            provenance["geosite:" + selected.lower()] = "standard_site:" + selected
    for name in SITE_OPTIONAL:
        if name in base_site and name not in site:
            select(site, name, base_site, (name,))
            provenance["geosite:" + name.lower()] = "standard_site:" + name
    # Keep common service categories if the normal source has them; never
    # silently substitute SpeedeMiner definitions for existing categories.
    for name in sorted(regional_site):
        if name not in ("RU", "BLOCK") and name in base_site and name not in site:
            select(site, name, base_site, (name,))
            provenance["geosite:" + name.lower()] = "standard_site:" + name
    select(site, "RU-REGIONAL", regional_site, ("RU",))
    provenance["geosite:ru-regional"] = "regional_site:RU"
    select(site, "SPEEDE-BLOCK", regional_site, ("BLOCK",))
    provenance["geosite:speede-block"] = "regional_site:BLOCK"
    for name in ("RU", "PRIVATE", "RU-BLOCKED"):
        chosen = select(ip, name, base_ip, (name,), required=name != "RU-BLOCKED")
        if chosen:
            provenance["geoip:" + name.lower()] = "standard_ip:" + name
    select(ip, "RU-REGIONAL", regional_ip, ("RU",))
    provenance["geoip:ru-regional"] = "regional_ip:RU"
    out.mkdir(parents=True, exist_ok=True)
    report = {"format": 1, "sources": {k: {"url": u, "sha256": h, "bytes": len(inputs[k])}
                                       for k,(u,h) in SOURCES.items()},
              "provenance": provenance, "files": {}}
    for filename, cats in (("geosite.dat", site), ("geoip.dat", ip)):
        data = serialize(cats)
        assert parse(data) == cats
        (out / filename).write_bytes(data)
        report["files"][filename] = {"bytes": len(data), "sha256": digest(data),
            "categories": {name.lower(): sum((n,w)==(2,2) for n,w,_,_ in fields(msg))
                           for name,msg in sorted(cats.items())}}
    (out / "manifest.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    return report

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    args = p.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    print(json.dumps(build(args.cache, args.out), indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
