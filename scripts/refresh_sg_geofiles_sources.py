#!/usr/bin/env python3
"""Resolve fresh upstream metadata; no production changes and no publishing."""
import argparse
import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen

def api(path):
    headers = {"Accept":"application/vnd.github+json","User-Agent":"SG-GeoFiles-source-lock"}
    if os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urlopen(Request("https://api.github.com/" + path, headers=headers), timeout=30) as r:
        return json.load(r)

def release(repo, names):
    rel = api("repos/"+repo+"/releases/latest")
    if rel.get("draft") or rel.get("prerelease"):
        raise ValueError("unexpected upstream release state")
    tag = rel["tag_name"]
    if not re.fullmatch(r"[A-Za-z0-9._-]+", tag):
        raise ValueError("unsupported release tag")
    results = {}
    for key, name in names.items():
        assets = [a for a in rel["assets"] if a["name"] == name]
        if len(assets) != 1:
            raise ValueError("missing/duplicate release asset: " + name)
        a = assets[0]
        expected_url = "https://github.com/"+repo+"/releases/download/"+tag+"/"+name
        if a["browser_download_url"] != expected_url or not re.fullmatch(r"sha256:[a-f0-9]{64}", a.get("digest") or ""):
            raise ValueError("missing digest or invalid URL for "+name)
        if a.get("state") != "uploaded" or not 1024 <= a["size"] <= 160 * 1024**2:
            raise ValueError("unexpected asset size/state: "+name)
        results[key] = [expected_url, a["digest"].split(":")[1]]
    return results

def files(repo, branch, names):
    commit = api("repos/"+repo+"/branches/"+branch)["commit"]["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("invalid commit")
    tree = api("repos/"+repo+"/git/trees/"+commit+"?recursive=1")
    if tree.get("truncated"):
        raise ValueError("incomplete upstream tree")
    entries = {item["path"]:item for item in tree["tree"] if item.get("type") == "blob"}
    result = {}
    for key, name in names.items():
        a = entries[name]
        if not re.fullmatch(r"[a-f0-9]{40}", a["sha"]) or not 100 <= a["size"] <= 160 * 1024**2:
            raise ValueError("unexpected upstream file")
        result[key] = ["https://raw.githubusercontent.com/"+repo+"/"+commit+"/"+name, "git-blob:"+a["sha"]]
    return result

def refresh():
    result = release("runetfreedom/russia-v2ray-rules-dat", {"standard_ip":"geoip.dat","standard_site":"geosite.dat"})
    result.update(release("Chocolate4U/Iran-v2ray-rules", {"security":"security.dat"}))
    result.update(files("AdguardTeam/cname-trackers","master",{"tracking":"data/combined_disguised_trackers_justdomains.txt"}))
    result.update(files("ipverse/country-ip-blocks","master",{"country_"+cc:"country/"+cc+"/aggregated.json" for cc in ("ru","by","kz")}))
    return result

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(refresh(),sort_keys=True,indent=2)+"\n")
