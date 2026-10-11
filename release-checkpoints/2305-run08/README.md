# SG-Gateway 23.05 — RUN08 field-validated checkpoint

Status: **WORKING BASELINE / DO NOT OVERWRITE**  
Validated by operator: **2026-10-11**  
Checkpoint branch: `checkpoint/2305-run08-working-20261011`  
Repository: `s-gor/sg-gateway-v23`

## Exact deployable installer identity

**Use this binary, not an auto-generated artifact from the repository:**

- File: `08-SG-Gateway-0.1.0-023.05-SUBSCRIPTION-NAMES-FROM-RUN06-GREEN-CI.run`
- SHA256: `cd0a530cf2c569a4b3d8fc21809683e1c09652c3d457a1b9d1e527099f2e21d0`
- Embedded payload SHA256: `c157c16cec8342d4a2ab15285de5c8ceabcbf7df4b754584fec5b187b47da295`
- Embedded `PACKAGE-SOURCE.json` source commit: `20ab267a4dd66db061eb1deb12f07fcfe866a7aa`
- Embedded source tree: `4bd1d240023189da43ce32a09ef7bc2f8bb6f3bf`
- Previous stable installer: `06-SG-Gateway-0.1.0-023.05-NGINX-IDEMPOTENT-FROM-RUN05.run`
- Previous stable installer SHA256: `7ae5066b75325a8b0a43788864e4bceb34c0691b4a44d6a38e1692c02547c7ea`
- Tested complete uninstall script: `SG-Gateway-FULL-UNINSTALL-23.05-FIX3.sh`
- Uninstall script SHA256: `45b0dcf9579ebd72125da860aa562efbd783cb50f74cc7059fb4ef9d645d8071`

The exact deployed fix is preserved in `release-checkpoints/2305-run08/sg-export-label-hook.py`.
Its SHA256 is `b07f503e1d78cc4f3bfee7691dc4981a86edfd1c45234eab8d09bec179f1b096`.
The actual installer installs the hook from `deploy/sg-export-label-hook.py`.
The release package includes protected compiled `.pyc` runtime; the source changes tested
in GitHub are **not** a byte-for-byte replacement for that bundled runtime.

**Storage caveat:** the 99-MB validated `.run` binary has not been uploaded to
this GitHub repository by this checkpoint action. Preserve the original downloaded installer
and do not claim that a rebuild from this branch has the same SHA256.

## Acceptance confirmed in real deployment

- Complete uninstall via FIX3, clean installation, and subsequent use verified by operator.
- RUN06 clean installation: AWG 3.1 and Mihomo/Mieru operational.
- RUN08 installation: operator confirmed Cascade operational.
- RUN08 installation: operator confirmed NaiveProxy operational.
- RUN08 subscription label improvement accepted: client names and device labels
  (`MOB`, `TV`, etc.) preserved; transport/protocol titles removed.
- Working original RUN06 baseline is retained; previous similarly numbered,
  unrelated older RUN06–RUN09 packages are not interchangeable.

## GitHub test provenance (source-level, separate from the packaged .run)

- Source regression commit: `c073bb2fdf837f1090c4ece19cfc475e8707c7b1`
- GitHub Actions: https://github.com/s-gor/sg-gateway-v23/actions/runs/38125191625
- Result: **1466 passed, 1 skipped, 0 failed**, source checksum validation succeeded.
- RUN08 binary check locally: outer SHA256 matched; `--verify-only` passed,
  including internal runtime and core checksums. A byte-level binary identity is captured above.
- This checkpoint records field tests; it is not a claim that automated CI ran the exact 99-MB binary on Ubuntu.

## Verify and reinstall exact file

```bash
printf '%s  %s\n' \
  cd0a530cf2c569a4b3d8fc21809683e1c09652c3d457a1b9d1e527099f2e21d0 \
  08-SG-Gateway-0.1.0-023.05-SUBSCRIPTION-NAMES-FROM-RUN06-GREEN-CI.run |
  sha256sum -c -
sudo bash ./08-SG-Gateway-0.1.0-023.05-SUBSCRIPTION-NAMES-FROM-RUN06-GREEN-CI.run
```

## Release discipline

- Treat this branch as a frozen checkpoint; future development starts on a *new* branch.
- Do not merge untested changes into this checkpoint.
- For any new RUN, test clean install, AWG 3.1, Mihomo/Mieru, NaiveProxy, Cascade,
  direct/SG SUB/JSON/YAML subscription labels and full uninstall.
