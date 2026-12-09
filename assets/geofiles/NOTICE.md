# SG-GeoFiles Hybrid 01 — source data notices

This routing pair is produced at build time by scripts/build_sg_geofiles.py from a pinned, independently reproducible recipe. It does not contain SpeedeMiner data. Exact source URLs, integrity values, content hashes and category provenance are in manifest.json; SHA256SUMS.txt verifies the pair and manifest. The source recipe is maintained in the public SG-Gateway repository.

* RunetFreedom/russia-v2ray-rules-dat — GPL-3.0 project; selected standard routing and restriction categories. See https://github.com/runetfreedom/russia-v2ray-rules-dat and the licenses of its upstream datasets (including antifilter.download, re:filter, V2Fly and country IP feeds).
* ipverse/country-ip-blocks — CC0-1.0; see https://github.com/ipverse/country-ip-blocks. RIR allocation information does not establish physical location or service reachability.
* AdGuard/cname-trackers — MIT; see https://github.com/AdguardTeam/cname-trackers. Copyright and license retained from upstream.
* Chocolate4U/Iran-v2ray-rules — GPL-3.0 project; the selected security categories are drawn from URLhaus, malware-filter and NoCoin; see https://github.com/Chocolate4U/Iran-v2ray-rules#sources and respective source terms.

The project license identifiers do not automatically establish the terms of every upstream dataset. The embedded RUN is a laboratory candidate, not an approved public binary release. Before public redistribution, review the actual upstream data rights and include required license texts, copyright notices and corresponding source/material. No ownership claim is made over third-party source data.

The original complete country lookup database and other engine geodata remain separate; this pair is only for Xray Routing. Existing routing choices and active databases must be preserved during updates.