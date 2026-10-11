# SG-Gateway 23.05 · RUN09 Security/UFW AWG/Cascade (PREVIEW)

**Parent:** field-tested RUN08 (do not modify checkpoint/2305-run08-working-20261011).

**Status:** packaged local preview installer passed embedded `--verify-only` and offline checks; **not field-tested on VMware, do not call stable**.

Installer: `09-SG-Gateway-0.1.0-023.05-SECURITY-UFW-AWG-CASCADE-PREVIEW.run`

SHA256: `7b328b0380c26d28b6db0e337157fe622997195d7d56fc9d712ae788f51eb5e1`

Embedded payload SHA256: `5cc5adb066607c9f358ed2d35956f4519b052ec1fab0fd634d3f6a490fc035b2`

## What the preview installer changes

- Security template: new UFW status card with three diagnostic LEDs (package, service, AWG/Cascade).
- Status, SSH ports, existing UFW rules, recent AWG blocks, working state, refresh.
- Install, enable, disable, repair controls; explicit confirmation. Install and enable are distinct.
- A protected Flask same-origin endpoint `/security/ufw/api`; actions via the existing localhost sg-hostd privileged dispatcher. No new public ports.
- Root dispatcher registers **only** fixed `ufw.status`, `ufw.install`, `ufw.enable`, `ufw.disable`, `ufw.repair` actions.
- Prior to enabling UFW, permit the SSH port, TCP 80/443/63443, UDP 443.
- AWG31 + Cascade TPROXY persistent exception in `/etc/ufw/before.rules` uses ingress `awg31`, source `10.131.0.0/24`, mark `0x2302`; includes legacy `awg0` mark exception. Generic client traffic isn't opened.
- Existing RUN08 engines and the verified subscription naming hook unchanged.

## Offline checks passed

- Embedded package SHA256, runtime manifest 756/756, `--verify-only` PASS.
- Five root-side simulated UFW tests PASS (idempotence, mark-limited exceptions, unknown layout fail-closed, SSH custom port, root privilege, enable ordering).
- JavaScript syntax, Python syntax, Jinja parse and installer Bash syntax PASS.

## Installation validation still required

On test VMware with an open SSH session, install the preview, confirm the Security panel loads and buttons work, check AWG 3.1 URL test and Cascade when UFW enabled, reboot/reload UFW and repeat. Test other protocols. Verify admin access through custom SSH/HTTPS ports before promoting to stable.

**Repository caveat:** this note records the locally packaged binary; the bundle itself has not yet been published as a GitHub Release and the source overlay has not yet been fully uploaded to this branch. Do not assume building the GitHub tree yields the exact SHA above.
