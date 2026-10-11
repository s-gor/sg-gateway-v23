# SG-Gateway 23.06-dev RUN01 / SG-InfoSec integration

Status: **PREVIEW BUILT AND VERIFIED / VM ACCEPTANCE PENDING** (2026-10-11).

## Preserved base
- SG-Gateway 23.05 RUN08 from public GCS object `08-SG-Gateway-0.1.0-023.05.run`.
- The RUN08 built-in `--verify-only` passed and identified protected source SHA `20ab267a4dd66db061eb1deb12f07fcfe866a7aa`.
- Working checkpoint: `checkpoint/2305-run08-working-20261011`. Do not modify.
- Gateway integration branch: `feature/2306-dev-sg-infosec`.

## Current verified RUN01 preview
- Source branch: `s-gor/sg-infosec:feature/2306-offline-gateway-bundle`.
- Source commit: `968f9e823993f9071f58bfbedd9274d24764697f`.
- Release: https://github.com/s-gor/sg-infosec/releases/tag/sg-gateway-2306-run01-preview-9
- File: `01-SG-Gateway-0.1.0-023.06-dev-INFOSEC.run`.
- SHA256: `488a1113ee762b5d38dc5b984227a2dc64b9d8a263d7f38a4ed28c0189970e2b`.
- Size: 122613643 bytes.
- GitHub Actions: https://github.com/s-gor/sg-infosec/actions/runs/38142976583

## What is included
- Original protected RUN08 installer, not rebuilt from a different source branch.
- Precompiled Linux amd64 SG InfoSec core, enforcer, CLI and standalone HTTPS web.
- Minimal runtime configs, systemd units, nginx site and local installer only; **private Go sources excluded**.
- Security page link to independent `https://<host>:64443/infosec/` via idempotent template insertion with a backup.
- Standalone admin login with CSRF enforcement in the existing upstream web app.
- Certificate selection from exactly one existing Let's Encrypt domain, or explicit environment cert pair. No self-signed TLS auto-generation.
- Autonomous SSH bans disabled for initial access validation; no UFW changes.

## Validation
- `go test ./...` passed.
- `go vet ./...` passed.
- Bash syntax and Python integration tests passed.
- RUN08 `--verify-only` passed.
- RUN01 `--verify-only` passed.
- GitHub Release asset digest was confirmed.
- **Not yet tested through a real VM install / reboot / traffic check**.

## Release constraints
Do not publish as stable or claim that sshd custom ports, firewall rules or client VPN protocols have been tested on a live VM. GCS object for 23.06 has not been uploaded; do not invent its URL as an available download. Preview releases 6-8 are superseded by preview 9.

## Test sequence
1. Download RUN01 from the GitHub Release using an authenticated browser, transfer to the VMware machine's home directory.
2. Verify SHA256 and run `sudo bash ./01-SG-Gateway-0.1.0-023.06-dev-INFOSEC.run --verify-only`.
3. Confirm TLS certificate available (unique Let's Encrypt domain or explicit pair).
4. Install while maintaining an open SSH session, and choose the InfoSec administrator password.
5. Verify SG-Gateway, sg-hostd, nginx, sg-infosec, sg-infosec-enforcer and sg-infosec-web services.
6. Verify Security link, HTTPS port 64443, login/logout, block/unblock, allowlist and audit.
7. Verify user traffic over AWG 3.1, Cascade, Xray, Mihomo and NaiveProxy; then reboot and repeat.
8. Upload this exact validated binary to Google Cloud Storage and verify the URL and SHA256 before promoting.
