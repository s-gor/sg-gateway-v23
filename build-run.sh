#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")"
BUILD_ID="$(tr -d '\r\n' < "$ROOT/BUILD-ID")"
[[ -n "$VERSION" ]] || { echo "[SG-Gateway Build] VERSION is empty" >&2; exit 1; }
[[ -n "$BUILD_ID" ]] || { echo "[SG-Gateway Build] BUILD-ID is empty" >&2; exit 1; }

DEFAULT_BASENAME="SG-Gateway-${VERSION}-FULL"
OUT="${1:-$ROOT/${DEFAULT_BASENAME}.run}"
SOURCE_FOLDER="SG-Gateway-${VERSION}-SOURCE"
PAYLOAD_MARKER="__SG_GATEWAY_BINARY_PAYLOAD_V1__"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
STAGE="$TMP/$SOURCE_FOLDER"
PAYLOAD="$TMP/payload.tar.gz"
SHA_FILE="${OUT%.run}-SHA256.txt"
TRANSFER_ZIP="${OUT%.run}-TRANSFER.zip"

mkdir -p "$STAGE"
if command -v git >/dev/null 2>&1 && git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  SOURCE_SHA="$(git -C "$ROOT" rev-parse HEAD)"
  SOURCE_TREE="$(git -C "$ROOT" rev-parse HEAD^{tree})"
  git -C "$ROOT" archive --format=tar HEAD -- . ':(exclude).github' | tar -C "$STAGE" -xf -
  SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" show -s --format=%ct HEAD)}"
else
  SOURCE_SHA="${SG_GATEWAY_SOURCE_SHA:-}"
  SOURCE_TREE="${SG_GATEWAY_SOURCE_TREE:-}"
  [[ "$SOURCE_SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "[SG-Gateway Build] SG_GATEWAY_SOURCE_SHA must be an exact commit SHA" >&2; exit 1; }
  [[ "$SOURCE_TREE" =~ ^[0-9a-f]{40}$ ]] || { echo "[SG-Gateway Build] SG_GATEWAY_SOURCE_TREE must be an exact Git tree SHA" >&2; exit 1; }
  tar -C "$ROOT" \
    --exclude='./.git' \
    --exclude='./.venv' \
    --exclude='./venv' \
    --exclude='./.pytest_cache' \
    --exclude='./.ruff_cache' \
    --exclude='*/__pycache__' \
    --exclude='*.pyc' \
    --exclude='*.pyo' \
    --exclude='./SG-Gateway-*-FULL*.run' \
    --exclude='./SG-Gateway-*-FULL*-TRANSFER.zip' \
    --exclude='./SG-Gateway-*-FULL*-SHA256.txt' \
    -cf - . | tar -C "$STAGE" -xf -
  SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-0}"
fi
[[ "$SOURCE_SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "[SG-Gateway Build] source SHA is invalid" >&2; exit 1; }
[[ "$SOURCE_TREE" =~ ^[0-9a-f]{40}$ ]] || { echo "[SG-Gateway Build] source tree is invalid" >&2; exit 1; }
[[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]] || SOURCE_DATE_EPOCH=0

[[ "$(tr -d '[:space:]' < "$STAGE/VERSION")" == "$VERSION" ]] || { echo "[SG-Gateway Build] VERSION mismatch" >&2; exit 1; }
[[ "$(tr -d '\r\n' < "$STAGE/BUILD-ID")" == "$BUILD_ID" ]] || { echo "[SG-Gateway Build] BUILD-ID mismatch" >&2; exit 1; }
(cd "$STAGE" && sha256sum -c SOURCE-SHA256SUMS >/dev/null)

# 23.04 clean panel: the release payload must not ship the legacy frontend.
# Keep only backend helpers under app/web that are still imported by server code.
rm -rf "$STAGE/app/web/templates" "$STAGE/app/web/static"

if [[ -f "$STAGE/vendor/cores/SHA256SUMS" ]]; then
  (cd "$STAGE/vendor/cores" && sha256sum -c SHA256SUMS >/dev/null)
fi
python3 - "$STAGE/PACKAGE-SOURCE.json" "$SOURCE_SHA" "$SOURCE_TREE" <<'PYSOURCE'
import json
import sys
from pathlib import Path

Path(sys.argv[1]).write_text(
    json.dumps(
        {"source_sha": sys.argv[2], "source_tree": sys.argv[3]},
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ) + "\n",
    encoding="utf-8",
)
PYSOURCE

# Public release payload: ship sourceless bytecode for every supported
# system-Python line. Ubuntu 24 uses Python 3.12; Ubuntu 26 uses Python 3.14.
# The installer activates only the matching bytecode tree before creating its
# native virtualenv, so system Python upgrades do not produce "bad magic number".
PYTHON_312="${SG_GATEWAY_PYTHON_312:-$(command -v python3.12 || true)}"
PYTHON_314="${SG_GATEWAY_PYTHON_314:-$(command -v python3.14 || true)}"
BYTECODE_ROOT="$STAGE/.sg-pyc"

verify_build_python() {
  local executable="$1" expected="$2" actual=""
  [[ -x "$executable" ]] || { echo "[SG-Gateway Build] Python $expected compiler not found: $executable" >&2; exit 1; }
  actual="$("$executable" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  [[ "$actual" == "$expected" ]] || {
    echo "[SG-Gateway Build] expected Python $expected compiler, got $actual ($executable)" >&2
    exit 1
  }
}

compile_runtime_bytecode() {
  local version="$1" executable="$2" runtime_root="" pyc="" rel=""
  local target="$BYTECODE_ROOT/$version"
  verify_build_python "$executable" "$version"
  rm -rf "$target"
  mkdir -p "$target"

  for runtime_root in app engines hostd/sg_hostd scripts; do
    [[ -d "$STAGE/$runtime_root" ]] || continue
    "$executable" -m compileall -q -b -f --invalidation-mode unchecked-hash "$STAGE/$runtime_root"
    while IFS= read -r -d '' pyc; do
      rel="${pyc#"$STAGE/"}"
      mkdir -p "$target/$(dirname "$rel")"
      cp -a "$pyc" "$target/$rel"
    done < <(find "$STAGE/$runtime_root" -type f -name '*.pyc' -print0)
    find "$STAGE/$runtime_root" -type f -name '*.pyc' -delete
    find "$STAGE/$runtime_root" -type d -name '__pycache__' -prune -exec rm -rf {} +
  done

  [[ -f "$target/app/main.pyc" ]] || { echo "[SG-Gateway Build] Python $version app/main.pyc missing" >&2; exit 1; }
  [[ -f "$target/app/production.pyc" ]] || { echo "[SG-Gateway Build] Python $version app/production.pyc missing" >&2; exit 1; }
}

compile_runtime_bytecode "3.12" "$PYTHON_312"
compile_runtime_bytecode "3.14" "$PYTHON_314"

# Keep 3.12 as the payload's compatibility/default tree. The installer always
# replaces these files with the tree matching its system Python before import.
cp -a "$BYTECODE_ROOT/3.12/." "$STAGE/"

for runtime_root in app engines hostd/sg_hostd scripts; do
  [[ -d "$STAGE/$runtime_root" ]] || continue
  find "$STAGE/$runtime_root" -type f -name '*.py' -delete
  find "$STAGE/$runtime_root" -type d -name '__pycache__' -prune -exec rm -rf {} +
done
rm -rf "$STAGE/tests" "$STAGE/docs" "$STAGE/tools" "$STAGE/.github"
rm -f "$STAGE/SOURCE-SHA256SUMS"

python3 - "$STAGE" <<'PYRUNTIME'
import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
manifest = root / "RUNTIME-SHA256SUMS"
rows = []
for path in sorted(p for p in root.rglob("*") if p.is_file()):
    rel = path.relative_to(root).as_posix()
    if rel == "RUNTIME-SHA256SUMS":
        continue
    rows.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {rel}")
manifest.write_text("\n".join(rows) + "\n", encoding="utf-8")
PYRUNTIME

PAYLOAD_UNPACKED_BYTES="$(du -sb "$STAGE" | awk '{print $1}')"
[[ "$PAYLOAD_UNPACKED_BYTES" =~ ^[0-9]+$ ]] || {
  echo "[SG-Gateway Build] cannot determine unpacked payload size" >&2
  exit 1
}

tar --sort=name --mtime="@${SOURCE_DATE_EPOCH}" --owner=0 --group=0 --numeric-owner \
  -C "$TMP" -czf "$PAYLOAD" "$SOURCE_FOLDER"
PAYLOAD_SHA="$(sha256sum "$PAYLOAD" | awk '{print $1}')"
PACKAGE="SG-Gateway ${VERSION} (${BUILD_ID})"

{
  printf '%s\n' '#!/usr/bin/env bash' 'set -Eeuo pipefail'
  printf 'PACKAGE=%q\n' "$PACKAGE"
  printf 'EXPECTED_VERSION=%q\n' "$VERSION"
  printf 'EXPECTED_BUILD_ID=%q\n' "$BUILD_ID"
  printf 'EXPECTED_SOURCE_SHA=%q\n' "$SOURCE_SHA"
  printf 'EXPECTED_SOURCE_TREE=%q\n' "$SOURCE_TREE"
  printf 'SOURCE_FOLDER=%q\n' "$SOURCE_FOLDER"
  printf 'PAYLOAD_SHA256=%q\n' "$PAYLOAD_SHA"
  printf 'PAYLOAD_UNPACKED_BYTES=%q\n' "$PAYLOAD_UNPACKED_BYTES"
  printf 'PAYLOAD_MARKER=%q\n' "$PAYLOAD_MARKER"
} > "$OUT"

cat >> "$OUT" <<'EOSG'
SELF="$(readlink -f "${BASH_SOURCE[0]}")"
TEMP_DIR=""
BOOTSTRAP_ROOT=""

cleanup() { [[ -z "${TEMP_DIR:-}" || ! -d "$TEMP_DIR" ]] || rm -rf "$TEMP_DIR"; }
trap cleanup EXIT INT TERM
fail() { printf '[SG-Gateway] [ERROR] %s\n' "$*" >&2; exit 1; }

choose_bootstrap_root() {
  local requested="${SG_GATEWAY_RUN_TMPDIR:-/opt/sg-gateway-bootstrap-tmp}"
  if mkdir -p "$requested" 2>/dev/null && [[ -d "$requested" && -w "$requested" ]]; then
    BOOTSTRAP_ROOT="$requested"
    return 0
  fi
  if [[ "${1:-}" == "--verify-only" ]]; then
    requested="${XDG_CACHE_HOME:-${HOME:-$PWD}/.cache}/sg-gateway-bootstrap-tmp"
    mkdir -p "$requested" || fail "Не удалось создать каталог проверки RUN: $requested"
    BOOTSTRAP_ROOT="$requested"
    return 0
  fi
  fail "Не удалось создать дисковый bootstrap-каталог /opt/sg-gateway-bootstrap-tmp. Запустите RUN от root."
}

preflight_bootstrap_space() {
  local available_kib required_bytes required_kib
  required_bytes=$(( PAYLOAD_UNPACKED_BYTES + PAYLOAD_UNPACKED_BYTES / 4 + 134217728 ))
  required_kib=$(( (required_bytes + 1023) / 1024 ))
  available_kib="$(df -k --output=avail "$BOOTSTRAP_ROOT" | tail -n 1 | tr -d '[:space:]')"
  [[ "$available_kib" =~ ^[0-9]+$ ]] || fail "Не удалось определить свободное место для распаковки"
  if (( available_kib < required_kib )); then
    fail "Недостаточно места для установки: нужно не менее $(( (required_kib + 1023) / 1024 )) MiB, доступно $(( available_kib / 1024 )) MiB в $BOOTSTRAP_ROOT"
  fi
}

extract_payload() {
  local command actual payload_line token
  for command in awk tail sha256sum tar python3 bash readlink mktemp df tr; do
    command -v "$command" >/dev/null 2>&1 || fail "Не найдена команда: $command"
  done
  choose_bootstrap_root "${1:-}"
  preflight_bootstrap_space
  token="${EXPECTED_VERSION//[^A-Za-z0-9]/}"
  TEMP_DIR="$(mktemp -d "$BOOTSTRAP_ROOT/sg-gateway-${token}.XXXXXX")"
  payload_line="$(awk -v marker="$PAYLOAD_MARKER" '$0 == marker { print NR + 1; exit }' "$SELF")"
  [[ "$payload_line" =~ ^[0-9]+$ ]] || fail "Не найден встроенный binary payload"
  actual="$(tail -n "+$payload_line" "$SELF" | sha256sum | awk '{print $1}')"
  [[ "$actual" == "$PAYLOAD_SHA256" ]] || fail "Контрольная сумма payload не совпала"
  tail -n "+$payload_line" "$SELF" | tar -xzf - -C "$TEMP_DIR" || fail "Не удалось распаковать payload"
  [[ -d "$TEMP_DIR/$SOURCE_FOLDER" ]] || fail "Каталог исходника не извлечён"
}

verify_runtime() {
  local root
  root="$TEMP_DIR/$SOURCE_FOLDER"
  [[ "$(tr -d '[:space:]' < "$root/VERSION")" == "$EXPECTED_VERSION" ]] || fail "Версия payload не совпала"
  [[ "$(tr -d '\r\n' < "$root/BUILD-ID")" == "$EXPECTED_BUILD_ID" ]] || fail "Build ID payload не совпал"
  [[ -f "$root/RUNTIME-SHA256SUMS" ]] || fail "Нет runtime manifest"
  (cd "$root" && sha256sum -c RUNTIME-SHA256SUMS >/dev/null) || fail "Runtime payload повреждён"
  if [[ -f "$root/vendor/cores/SHA256SUMS" ]]; then
    (cd "$root/vendor/cores" && sha256sum -c SHA256SUMS >/dev/null) || fail "Vendored engines повреждены"
  fi
  find "$root" -type f -name '*.sh' -exec bash -n {} \; || fail "Ошибка shell-синтаксиса в package payload"
  if find "$root/app" "$root/engines" "$root/hostd/sg_hostd" -type f -name '*.py' -print -quit 2>/dev/null | grep -q .; then
    fail "Public payload содержит readable Python source"
  fi
  [[ -f "$root/app/main.pyc" ]] || fail "Нет compiled app/main.pyc"
  [[ -f "$root/app/production.pyc" ]] || fail "Нет compiled app/production.pyc"
  [[ -f "$root/.sg-pyc/3.12/app/main.pyc" ]] || fail "Нет Python 3.12 bytecode bundle"
  [[ -f "$root/.sg-pyc/3.14/app/main.pyc" ]] || fail "Нет Python 3.14 bytecode bundle"
  [[ -f "$root/install.sh" ]] || fail "Нет installer"
}

extract_payload "${1:-}"
verify_runtime
case "${1:-}" in
  --verify-only)
    printf '[SG-Gateway] [OK] %s: protected runtime payload проверен. Source SHA: %s.\n' "$PACKAGE" "$EXPECTED_SOURCE_SHA"
    exit 0
    ;;
  --extract-only)
    fail "Public release does not provide source extraction"
    ;;
esac
exec bash "$TEMP_DIR/$SOURCE_FOLDER/install.sh" "$@"
EOSG

printf '\n%s\n' "$PAYLOAD_MARKER" >> "$OUT"
cat "$PAYLOAD" >> "$OUT"
chmod +x "$OUT"

awk -v marker="$PAYLOAD_MARKER" '$0 == marker { exit } { print }' "$OUT" | bash -n
bash "$OUT" --verify-only
RUN_SHA="$(sha256sum "$OUT" | awk '{print $1}')"
printf '%s  %s\n' "$RUN_SHA" "$(basename "$OUT")" > "$SHA_FILE"
rm -f "$TRANSFER_ZIP"
(
  cd "$(dirname "$OUT")"
  zip -q -9 "$(basename "$TRANSFER_ZIP")" "$(basename "$OUT")" "$(basename "$SHA_FILE")"
)

# Verify the exact transfer artifact after extraction, not only the pre-ZIP files.
VERIFY_DIR="$TMP/transfer-check"
mkdir -p "$VERIFY_DIR"
unzip -q "$TRANSFER_ZIP" -d "$VERIFY_DIR"
(
  cd "$VERIFY_DIR"
  sha256sum -c "$(basename "$SHA_FILE")"
  bash "$(basename "$OUT")" --verify-only
)
printf '[SG-Gateway Build] RUN: %s\n' "$OUT"
printf '[SG-Gateway Build] SHA256: %s\n' "$SHA_FILE"
printf '[SG-Gateway Build] TRANSFER: %s\n' "$TRANSFER_ZIP"
