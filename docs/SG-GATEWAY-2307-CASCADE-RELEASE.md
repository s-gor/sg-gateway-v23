# SG-Gateway 23.07 LAB — architecture and release contract

Status: **DRAFT / NO PRODUCTION RUN**. Based on exact 23.05 RUN14 commit `f068c67f8c68eeee2074259d69b51bf0b364af95` with preserved earlier RUN08 field-proven Cascade; do not overwrite RUN08 or SG-Net PR #21.

## Architecture: independent engines behind Nginx / Python

- Nginx: TLS/ALPN edge and HTTPS site routing. A certificate failure must preserve a tested HTTP fallback; it must never silently claim a working HTTPS site.
- Python Flask/Waitress Panel: control and management only. Separate privileged hostd handles system configuration; it is not the VPN data plane.
- Transport engines: Xray for Reality TCP, XHTTP Reality, XHTTP TLS and Xray-embedded Hysteria 2; sing-box for AnyTLS, TUIC, Naive outbound, AWG ingress bridge; Mihomo for legacy Mieru channel; native NaiveProxy listener; AWG 3.1 independent userspace.
- Optional independent SG-Net service: existing ALPN sg-net/1 listener survives if installed; it does not replace the nine Cascade channels. WARP must not gain an extra Xray dependency solely for WireGuard.
- Inside and Outside roles configurable **after** installation; no cloud-provider names in UI. Inside ingress → chosen Outside egress → internet; external IP must equal Outside. Preserve clients, devices, HTTPS keys, subscription URLs, routing and on-disk roles through update/restart/rollback.

## Nine 23.05 channels and the 23.07 test matrix

| Channel | Legacy engine | 23.07 target | Critical test |
|---|---|---|---|
| Reality TCP | Xray | 26.11.9 | REALITY keys, flow, encryption and SG1 vendor-compat |
| XHTTP Reality | Xray | 26.11.9 | HTTP transport / TLS / XHTTP options, generated URIs |
| AWG 3.1 | awg-tools + awg-go + sing-box bridge | tools v3.1.20260812; go v3.1.20261116 (source-build pending) | authentic handshake, UDP and egress IP |
| Mieru | Mihomo integrated | Mihomo 1.19.34 | old/new wire compatibility and embedded Mieru version |
| XHTTP TLS | Xray | 26.11.9 | TLS, ALPN and Nginx 443 route |
| Hysteria 2 | Xray embedded | Xray 26.11.9; standalone 2.14 optional adapter | Gecko/Salamander/FinalMask; udp hop setting changes |
| AnyTLS | sing-box | 1.14.7 | TCP, TLS and credentials |
| TUIC | sing-box | 1.14.7 | QUIC UDP, loss and NAT |
| NaiveProxy | NaiveProxy + sing-box client | native 154.0.8037.49-5; sing-box 1.14.7 | HTTPS, fixed certificate trust and UDP handling |

The separate Hysteria 2.14 and Mieru 3.40 artifacts are pinned as optional **replacement** engine candidates: merely downloading them does not upgrade the embedded implementations.

## Release blockers

1. SHA-256-check downloaded publisher assets against `release-targets/2307-protocol-engines.json`; build and checksum AWG Go v3.1.20261116. Do not copy 23.05 `vendor/cores` with modified filename/version labels.
2. Run `xray run -test`, `sing-box check`, `mihomo -t`, NaiveProxy config/launch checks for all exported 23.05 service channels on both sides. If custom Xray SG1/FinalMask semantics differ from official upstream, either adapt config or keep a *clearly documented* verified fork; never silently drop functionality.
3. Full 23.05 suite plus new security/performance tests. GitHub Actions currently fail **before any step**, so do not mark PASS on the basis of queued/failed workflows.
4. CPU baseline and after: 1 and 2 vCPU/1 GB RAM VM, idle/5-6 clients, TLS/UDP, 1h+ long soak; Panel, hostd, Nginx and per-engine process CPU separately; browser polling as of initial 23.07 branch is CPU-card-only 20s, Cascade 15s live and 60s readiness.
5. True service failover and restart: boot in Direct, choose Inside/Outside later, import/export bundle, 4-of-9 transport selection, kill active egress, move to next verified channel, no direct bypass on failure, restore after restart; verify external IP and IPv4/IPv6/DNS/UDP behavior.
6. Clean install, update, double install, uninstall, TLS certificate obtained/missing (HTTP fallback), rollback under injected faults, Core and Edge/other engine process survival, no cloud-specific provider labels; Ubuntu 24.04 and 26.04.
7. Only then change `VERSION`, `BUILD-ID`, `install.sh` engine refs, `SOURCE-SHA256SUMS`, package binary payload, sign/check integrity, run installer `--verify` and full VM acceptance. Do not publish a 23.07 RUN before these steps.

## Current source changes

- HTTPS-only Cascade management, no credential downgrade/redirect.
- New tiny CPU-only route instead of refreshing full System page every 10 seconds.
- Lower CPU/Cascade polling and peer heartbeat cadence.
- Verified release asset locks and fail-closed archive gate; unbuilt AWG remains release-blocking.

**Status distinction:** source changes are committed, **new engine binaries are not yet installed or tested**, no 23.07 deployment has been run.
