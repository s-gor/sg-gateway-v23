# SG-Gateway 23.06 — SG-Net 1.1 transactional integration

Status: **preview source branch; do not deploy as a full RUN until its own CI
run acquires a runner and all tests pass.** No Google or VMware service has
been modified by this work.

Pinned upstream SG-Net 1.1:
\`726e39a35da9820353e7ba8573146ea8f6c162d0\`
(Tested in SG-Net upstream with Go tests, triple race gates, old/new wire
interop, 48 concurrent and 480 sequential TCP streams).

## Server installation
- Package the **server and Linux probe client** from the same pinned tree.
- New install: SG-Net/1.1 is installed on the loopback
  \`127.0.0.1:18443\`, serving through existing Nginx TCP 443 ALPN.
- Existing installed server: preserve current binary and device configuration.
  A candidate first runs on a *different loopback port* using a private
  temporary config; test TLS 1.3, ALPN, device HMAC, SOCKS5 TCP and actual
  local HTTP payload before replacing the running binary.
- Create a root-only SHA256 backup, atomically replace binary, restart
  only \`sg-gateway-sgnet.service\`, repeat authenticated acceptance test.
- If restart or the post-swap acceptance test fails, restore original binary
  atomically and restart SG-Net. Never touch Nginx, firewall, other protocols,
  certificate files, subscriptions or server.json credentials.
- If the server has no active device, only TLS/ALPN readiness is provable,
  and probe must explicitly say **authenticated relay not tested**.
- Existing SG-Net installation that is inactive is left intact; unattended
  replacement is refused. Operator can upgrade after restoring TLS/service.
- The previous binary backup is retained under
  \`/var/backups/sg-gateway/sgnet/\`.
- BBR is **opt-in**, not changed automatically.

## Windows SG-Client 101 source patch
The actual Windows 101 buildable sources were provided as a 144 MB archive.
The private \`sg-client-win\` repository contains a different layout
(\`v2rayN/\`) and is *not* silently treated as the same source tree.

SG-Client stages:
- \`bin/sgnet/sgnet-client.exe\` — preserved SG-Net 1.0 binary;
- \`bin/sgnet/sgnet-client-11.exe\` — SG-Net 1.1 preview binary;
- Core selection prefers 1.1, attempts 1.0 if startup fails,
  latency test fails or the working core unexpectedly exits.
- 1.1 is quarantined for the remainder of the app process after rollback.
- Both filenames are included in sing-box/TUN bypass and Kill Switch allow
  rules, preserving FIX01; FIX02 latency logic is not overwritten.
- Source patch verifies exact old hashes, checks SHA256 of the v1.1 core
  before changes, saves the old source and built application, and restores
  them if \`.NET\` publishing fails.

## Verification gates and boundaries
Completed: upstream SG-Net 1.1 triple Go/race, vet, old/new authenticated
interop and benchmarks; source patch static integrity; ZIP CRC.
Pending: SG-Gateway full 23.06 integration CI (GitHub runner currently
not assigned), isolated installer rollback fault-injection, Windows .NET 10
compile and real Windows TUN/System Proxy test.

The existing SG-Net 1.0 server/client is the operational fallback and
**must not be deleted**. A successful preflight does not guarantee long-term
network quality. No scheduled server watchdog/automatic rollback after
the install transaction has ended is claimed.
