#!/usr/bin/env python3
"""SG-GeoFiles 01: deterministic independent regional routing and protection DAT build."""
import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
import re
from urllib.request import urlopen
from urllib.parse import urlparse

SOURCES = {
    "security": ("https://github.com/Chocolate4U/Iran-v2ray-rules/releases/download/202612081552/security.dat", "c71216e6ed774d3ffbc2d408d51f4ccea9d07e2d63a39ea058f82c54a17fec4e"),
    "tracking": ("https://raw.githubusercontent.com/AdguardTeam/cname-trackers/53e33aac13e2962c81eca83ed80664d7a2c78542/data/combined_disguised_trackers_justdomains.txt", "4f974b2ba5f87edbe4f6293dea9d8ddeba7ea06646f6d39e8ff2945875aeed01"),
    "country_ru": ("https://raw.githubusercontent.com/ipverse/country-ip-blocks/db9238142594aaee8f17b93b26c7a265e000fd09/country/ru/aggregated.json", "git-blob:5f6005daab741e3c1d8e747612acf138f6d7cd66"),
    "country_by": ("https://raw.githubusercontent.com/ipverse/country-ip-blocks/db9238142594aaee8f17b93b26c7a265e000fd09/country/by/aggregated.json", "git-blob:f1c98351d6f2c8e2f979bb6aa847947ea11ec892"),
    "country_kz": ("https://raw.githubusercontent.com/ipverse/country-ip-blocks/db9238142594aaee8f17b93b26c7a265e000fd09/country/kz/aggregated.json", "git-blob:41b52ca9281ff390afebf4c3c4e694631d0a9bd8"),
    "standard_site": ("https://github.com/runetfreedom/russia-v2ray-rules-dat/releases/download/202612080432/geosite.dat", "f3990c612876f94f79b58a0d08d73643a150909950f923046285fc68429f9ffc"),
    "standard_ip": ("https://github.com/runetfreedom/russia-v2ray-rules-dat/releases/download/202612080432/geoip.dat", "c85eff994bec05525cbced5268fa35c5fc56d10e5a6afb72b5304742c4fa080e"),
}
# Security, advertising and regional routing are separate categories.
# Existing Russian-only names retain their upstream meanings.
SITE_REQUIRED = {
    "CATEGORY-RU": ("CATEGORY-RU",),
    "TLD-RU": ("TLD-RU",),
    "PRIVATE": ("PRIVATE",),
    "RU-BLOCKED": ("RU-BLOCKED",),
    "CATEGORY-ADS-ALL": ("CATEGORY-ADS-ALL",),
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
    p = cache / (key + "-" + expected.replace(":", "-") + ".dat")
    if p.exists():
        data = p.read_bytes()
    else:
        with urlopen(url, timeout=90) as r:
            data = r.read(MAX_INPUT + 1)
    actual = ("git-blob:" + hashlib.sha1(("blob %d\0" % len(data)).encode() + data).hexdigest()
              if expected.startswith("git-blob:") else digest(data))
    if len(data) > MAX_INPUT or actual != expected:
        raise ValueError("source size/hash mismatch: " + key)
    if not p.exists():
        p.write_bytes(data)
    return data

def tracking_category(data):
    domains = set()
    for raw in data.decode("utf-8-sig").splitlines():
        raw = raw.strip().lower().rstrip(".")
        if not raw or raw.startswith(("#", "!")):
            continue
        name = raw.encode("idna").decode("ascii")
        if len(name) > 253 or "." not in name or not all(
            re.fullmatch(r"[a-z0-9_-]{1,63}", label)
            for label in name.split(".")
        ):
            raise ValueError("unexpected non-domain in tracker source: " + name)
        domains.add(name)
    if not domains:
        raise ValueError("empty tracker source")
    return field(1, b"TRACKING") + b"".join(
        field(2, vi(8) + vi(3) + field(2, name.encode("ascii"))) for name in sorted(domains))

def country_networks(data, cc):
    obj = json.loads(data)
    if obj["countryCode"] != cc or obj["exportMode"] != "aggregated":
        raise ValueError("unexpected country export: " + cc)
    result = []
    for version in (4, 6):
        group = [ipaddress.ip_network(s, strict=True) for s in obj["prefixes"]["ipv"+str(version)]]
        if not group or any(x.version != version or x.prefixlen == 0 for x in group):
            raise ValueError("invalid address family or default route: " + cc)
        result.extend(ipaddress.collapse_addresses(group))
    return result

def ip_category(name, nets):
    collapsed = [n for version in (4,6) for n in ipaddress.collapse_addresses(
        x for x in nets if x.version == version)]
    return field(1, name.encode()) + b"".join(field(2,
        field(1, n.network_address.packed) + vi(16) + vi(n.prefixlen)) for n in collapsed)

def suffix_rule(domain):
    return vi(8) + vi(2) + field(2, domain.encode("ascii"))

def domain_category(name, messages, extra_suffixes=()):
    # Preserve complete upstream rule messages, attributes and relative order.
    seen = set()
    domains = []
    for msg in messages:
        for n,w,value,_ in fields(msg):
            if (n,w)==(2,2) and value not in seen:
                seen.add(value)
                domains.append(value)
    for name_ in extra_suffixes:
        value = suffix_rule(name_)
        if value not in seen:
            seen.add(value)
            domains.append(value)
    return field(1, name.encode()) + b"".join(field(2, d) for d in domains)

def build(cache, out):
    inputs = {k: read_source(k, cache) for k in SOURCES}
    base_site, base_ip = parse(inputs["standard_site"]), parse(inputs["standard_ip"])
    security = parse(inputs["security"])
    site, ip, provenance = {}, {}, {}
    for name, choices in SITE_REQUIRED.items():
        selected = select(site, name, base_site, choices)
        provenance["geosite:" + name.lower()] = "standard_site:" + selected
        # Keep original source aliases, so existing manually saved rules survive.
        if selected != name and selected not in site:
            select(site, selected, base_site, (selected,))
            provenance["geosite:" + selected.lower()] = "standard_site:" + selected
    for name in ("MALWARE", "PHISHING", "CRYPTOMINERS"):
        select(site, name, security, (name,))
        provenance["geosite:" + name.lower()] = "security:" + name
    site["TRACKING"] = tracking_category(inputs["tracking"])
    provenance["geosite:tracking"] = "tracking:exact CNAME tracker hosts"
    for name in SITE_OPTIONAL:
        if name in base_site and name not in site:
            select(site, name, base_site, (name,))
            provenance["geosite:" + name.lower()] = "standard_site:" + name
    # Curated optional service categories from the licensed standard source.
    for name in ("APPLE","MICROSOFT","GITHUB","GOOGLE-DEEPMIND","GOOGLE-PLAY",
                 "STEAM","EPICGAMES","ESCAPEFROMTARKOV","FACEIT","PINTEREST",
                 "RIOT","TELEGRAM","TWITCH","YOUTUBE"):
        if name in base_site and name not in site:
            select(site, name, base_site, (name,))
            provenance["geosite:" + name.lower()] = "standard_site:" + name
    # BY/KZ country suffixes are independent, with optional upstream country
    # service lists when available. They do not inherit unrelated global TLDs.
    for cc, suffixes in (("BY", ("by","xn--90ais")), ("KZ", ("kz","xn--80ao21a"))):
        upstream = [base_site[k] for k in ("CATEGORY-"+cc,"TLD-"+cc) if k in base_site]
        site["CATEGORY-"+cc] = domain_category("CATEGORY-"+cc, upstream, suffixes)
        provenance["geosite:category-"+cc.lower()] = "standard_site country categories if present + explicit IDN/TLD"
    site["RU-REGIONAL"] = domain_category("RU-REGIONAL",
        [site[k] for k in ("CATEGORY-RU","CATEGORY-BY","CATEGORY-KZ")])
    provenance["geosite:ru-regional"] = "union of category-ru/by/kz"
    for name in ("RU", "PRIVATE", "RU-BLOCKED"):
        chosen = select(ip, name, base_ip, (name,), required=name != "RU-BLOCKED")
        if chosen:
            provenance["geoip:" + name.lower()] = "standard_ip:" + name
    regional = []
    for cc in ("RU","BY","KZ"):
        nets = country_networks(inputs["country_"+cc.lower()], cc)
        name = "RU-DELEGATED" if cc == "RU" else cc
        ip[name] = ip_category(name, nets)
        regional.extend(nets)
        provenance["geoip:"+name.lower()] = "ipverse country-"+cc.lower()+" RIR allocations (not reachability)"
    ip["RU-REGIONAL"] = ip_category("RU-REGIONAL", regional)
    provenance["geoip:ru-regional"] = "union of RU/BY/KZ delegated networks"
    out.mkdir(parents=True, exist_ok=True)
    report = {"format": 1, "build": "SG-GeoFiles-01-Hybrid", "sources": {k: {"url": u, "pinned_integrity": h, "sha256": digest(inputs[k]), "bytes": len(inputs[k])}
                                       for k,(u,h) in SOURCES.items()},
              "provenance": provenance, "licenses": {"standard_site":"GPL-3.0", "standard_ip":"GPL-3.0", "security":"GPL-3.0", "tracking":"MIT", "country_ru":"CC0-1.0", "country_by":"CC0-1.0", "country_kz":"CC0-1.0"}, "files": {}}
    for filename, cats in (("geosite.dat", site), ("geoip.dat", ip)):
        data = serialize(cats)
        assert parse(data) == cats
        (out / filename).write_bytes(data)
        report["files"][filename] = {"bytes": len(data), "sha256": digest(data),
            "categories": {name.lower(): sum((n,w)==(2,2) for n,w,_,_ in fields(msg))
                           for name,msg in sorted(cats.items())}}
    (out / "manifest.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    (out / "SHA256SUMS.txt").write_text("".join(f"{digest((out / name).read_bytes())}  {name}\n" for name in ("geoip.dat","geosite.dat","manifest.json")))

    return report

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--source-lock", type=Path, help="Reviewed candidate lock produced by refresh_sg_geofiles_sources.py")
    args = p.parse_args()
    if args.source_lock:
        lock = json.loads(args.source_lock.read_text())
        if set(lock) != set(SOURCES):
            raise ValueError("unexpected source lock keys")
        for key, entry in lock.items():
            url, integrity = entry
            original = urlparse(SOURCES[key][0])
            updated = urlparse(url)
            if updated.scheme != "https" or updated.netloc != original.netloc or (
                updated.path.split("/")[:3] != original.path.split("/")[:3]
            ) or not re.fullmatch(r"(?:[a-f0-9]{64}|git-blob:[a-f0-9]{40})", integrity):
                raise ValueError("unexpected source lock entry: " + key)
        SOURCES.update({k: tuple(v) for k,v in lock.items()})
    args.cache.mkdir(parents=True, exist_ok=True)
    print(json.dumps(build(args.cache, args.out), indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
