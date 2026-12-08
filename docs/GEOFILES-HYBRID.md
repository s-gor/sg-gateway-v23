# SG-Gateway GeoFiles Hybrid — development candidate

Independent assembly tooling, not independent ownership of the source lists.
Do not use as the default until field and routing regression tests pass.

- RunetFreedom (GPL-3.0): existing Russian routing, private networks, blocked domains and advertising categories.
- Chocolate4U/Iran-v2ray-rules (GPL-3.0): Malware, Phishing and Cryptominers from security.dat; other security categories are not silently substituted.
- AdGuard CNAME trackers (MIT): exact tracker hostnames from a pinned Git commit and blob, not wildcard parent domains.
- SpeedeMiner Geosite-ru-light and Geoip-ru-server: opt-in regional RU/BY/KZ categories. No explicit redistribution license was found at the time of this build; no derived DAT binaries are published by this workflow.
- Source URLs and exact SHA-256 values are pinned in the builder, except the AdGuard source pinned by Git commit and blob ID with computed SHA-256 recorded in the manifest. A rolling upstream file that changes must fail validation rather than be silently accepted.

`category-ru` and `geoip:ru` retain the standard source's meaning. `geosite:ru-regional` and `geoip:ru-regional` are distinct optional rules. `geosite:speede-block` is never mapped to Russian restrictions, advertising or malware. Existing arbitrary user categories not included in Hybrid must be treated as incompatibilities, not silently deleted.

Build locally on a development machine with sufficient RAM, not on a production gateway:

```bash
python3 scripts/build_2307_geofiles_hybrid.py --cache ./geo-input --out ./geo-hybrid
```

The output contains geoip.dat, geosite.dat and manifest.json. The CI builds twice, compares all output bytes and tests the generated categories with Xray 26.11.9. Only the manifest is retained as a CI artifact.

After validation, an operator may use the existing Routing → GeoFiles → Upload two files → Check source facility for a candidate. Do not apply a candidate if any active category is absent, any security policy changes, or the real Xray check fails. The standard GeoFiles pair and separate full client-country lookup remain unchanged.

Not yet implemented: native UI preset, live Direct/Cascade/WARP integration tests, RAM/CPU measurement, SRS/MRS generation, autonomous update package. Redistribution requires license review and authorization where applicable.
