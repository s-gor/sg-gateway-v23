# SG-GeoFiles 01 Hybrid — development candidate

Independent assembly, no SpeedeMiner data. Sources are immutable releases or pinned Git commits; the manifest records their hashes, provenance and project license identifiers.

- [ipverse/country-ip-blocks](https://github.com/ipverse/country-ip-blocks) — CC0-1.0; regional IP allocations for RU, BY and KZ. Country registration is not a guarantee of geographic location, reachability, or suitability for Direct routing.
- [RunetFreedom/russia-v2ray-rules-dat](https://github.com/runetfreedom/russia-v2ray-rules-dat) — GPL-3.0 project, existing Russian routing, private networks, advertising and restriction categories. See upstream projects and their individual data terms.
- [AdGuard CNAME trackers](https://github.com/AdguardTeam/cname-trackers) — MIT; exact hostnames, not broad wildcard parent domains.
- [Chocolate4U/Iran-v2ray-rules](https://github.com/Chocolate4U/Iran-v2ray-rules) — GPL-3.0 project; selected Malware (URLhaus, CC0), Phishing (malware-filter, MIT) and Cryptominers (NoCoin, MIT) categories, subject to the upstream data licenses.

The existing category-ru and geoip:ru retain their upstream meanings. ru-delegated, by, kz and ru-regional are opt-in categories. The first BY/KZ domain categories cover their TLDs/IDN TLDs only; an independently curated service/ASN overlay is not yet implemented. No claim is made of matching SpeedeMiner coverage.

## Rebuild locally on a development machine
Requires Python 3.12+ and Internet access; no root or production service changes.

```bash
python3 scripts/build_sg_geofiles.py --cache ./sg-geo-input --out ./SG-GeoFiles-01
cd SG-GeoFiles-01
sha256sum -c SHA256SUMS.txt
```

The pair is built twice and compared byte-for-byte, with every category parsed by Xray 26.11.9 in CI. CI retains the manifest and checksums, not the derived data, pending individual upstream redistribution review. The builder is the exact reproducible recipe for a local copy. Do not apply to a production gateway until the installed-runtime acceptance and actual routing/rollback are tested. The native SG-GeoFiles Hybrid source accepts exactly the first verified DAT pair, preserves persisted Routing, rejects missing active categories or changed checksums, and requires Xray parser success. It does not activate data during panel patch installation. Do not replace the full country lookup database or Mihomo geodata. SRS/MRS and public binary release are not yet implemented.

## Candidate refresh and panel update

The refresh workflow resolves fresh versioned releases and pinned commits, builds twice, checks category counts and file-size thresholds against the first snapshot, and validates every category with Xray. It retains only candidate metadata. Its daily schedule is inactive until the workflow is on the default branch of a repository. It does not deploy to any server or change the approved first-pair hashes.

The panel-only update RUN is built in `.github/workflows/sg-geofiles-panel-update.yml`. It targets the exact published SG-Gateway 23.07.081226 build and has Python 3.12 and 3.14 bytecode, checks payload integrity, backs up the two panel files and restores them on a failed health check. The disposable lab must pass before use. The original gateway release and live servers are untouched.

Separate repository `s-gor/sg-geofiles` has not been created. Source code and notices can be transferred once the owner creates it. A public release of derived binary data also requires verification of all underlying data terms, including the upstream feeds used by RunetFreedom, not just repository license badges.
