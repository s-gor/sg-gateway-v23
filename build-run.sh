#!/usr/bin/env bash
set -Eeuo pipefail
export LC_ALL=C LANG=C

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")"
BUILD_ID="$(tr -d '\r\n' < "$ROOT/BUILD-ID")"
[[ -n "$VERSION" ]] || { echo "[SG-Gateway Build] VERSION is empty" >&2; exit 1; }
[[ -n "$BUILD_ID" ]] || { echo "[SG-Gateway Build] BUILD-ID is empty" >&2; exit 1; }

DEFAULT_BASENAME="SG-Gateway-${VERSION}-FULL"
OUT="${1:-$ROOT/${DEFAULT_BASENAME}.run}"
SOURCE_FOLDER="SG-Gateway-${VERSION}-SOURCE"
PAYLOAD_MARKER="__SG_GATEWAY_BINARY_PAYLOAD_V1__"
BUILD_TMP_ROOT="${SG_GATEWAY_BUILD_TMPDIR:-$ROOT/.sg-build-tmp}"
mkdir -p "$BUILD_TMP_ROOT"
TMP="$(mktemp -d "$BUILD_TMP_ROOT/sg-gateway-build.XXXXXX")"
cleanup_build_tmp() {
  rm -rf "$TMP"
  rmdir "$BUILD_TMP_ROOT" 2>/dev/null || true
}
trap cleanup_build_tmp EXIT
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

# Public distribution contains runtime media only. Source-tree integrity was
# already checked above; build/test/legacy material remains in the source repo.
rm -rf "$STAGE/tests" "$STAGE/hostd/tests" "$STAGE/docs" "$STAGE/tools" \
  "$STAGE/.github" "$STAGE/scripts" "$STAGE/release-checkpoints" "$STAGE/release-targets"
rm -f "$STAGE/build-run.sh" "$STAGE/build-run-vendored.sh" "$STAGE/requirements-dev.txt" \
  "$STAGE/pyproject.toml" "$STAGE/DEVELOPMENT-VERSION" "$STAGE/.gitignore" "$STAGE/.gitattributes" \
  "$STAGE/SG-GATEWAY-021-REQUIREMENTS.json" "$STAGE/SG-GATEWAY-02112-FINAL-AWG2.json" \
  "$STAGE/SG-GATEWAY-02112-FINAL-AWG2.md" "$STAGE/deploy/GITHUB-COMMANDS.md" \
  "$STAGE/deploy/sg-geofiles-01-panel-update.sh"
# The Cascade ExecCondition is the only live Python helper outside the app
# tree. Compile it for both supported Python versions, preserving its behavior.
if [[ -f "$STAGE/deploy/cascade-enabled-check.py" ]]; then
  sed -i 's|/deploy/cascade-enabled-check\.py$|/deploy/cascade-enabled-check.pyc|' \
    "$STAGE/deploy/sg-gateway-cascade.service"
fi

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

  for runtime_root in app engines hostd/sg_hostd deploy; do
    [[ -d "$STAGE/$runtime_root" ]] || continue
    "$executable" -m compileall -q -b -f -s "$STAGE" --invalidation-mode unchecked-hash "$STAGE/$runtime_root"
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

for runtime_root in app engines hostd/sg_hostd deploy; do
  [[ -d "$STAGE/$runtime_root" ]] || continue
  find "$STAGE/$runtime_root" -type f -name '*.py' -delete
  find "$STAGE/$runtime_root" -type d -name '__pycache__' -prune -exec rm -rf {} +
done
rm -f "$STAGE/SOURCE-SHA256SUMS"
if find "$STAGE" -type f \( -name '*.py' -o -name '*.pyw' \) -print -quit | grep -q .; then
  echo "[SG-Gateway Build] Unexpected readable first-party Python in release payload" >&2
  exit 1
fi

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

tar --sort=name --mtime="@${SOURCE_DATE_EPOCH}" --owner=0 --group=0 --numeric-owner \
  -C "$TMP" -czf "$PAYLOAD" "$SOURCE_FOLDER"
PAYLOAD_SHA="$(sha256sum "$PAYLOAD" | awk '{print $1}')"
PACKAGE="SG-Gateway ${VERSION} (${BUILD_ID})"

{
  printf '%s\n' '#!/usr/bin/env bash' 'set -Eeuo pipefail' 'export LC_ALL=C LANG=C'
  printf 'PACKAGE=%q\n' "$PACKAGE"
  printf 'EXPECTED_VERSION=%q\n' "$VERSION"
  printf 'EXPECTED_BUILD_ID=%q\n' "$BUILD_ID"
  printf 'EXPECTED_SOURCE_SHA=%q\n' "$SOURCE_SHA"
  printf 'EXPECTED_SOURCE_TREE=%q\n' "$SOURCE_TREE"
  printf 'SOURCE_FOLDER=%q\n' "$SOURCE_FOLDER"
  printf 'PAYLOAD_SHA256=%q\n' "$PAYLOAD_SHA"
  printf 'PAYLOAD_MARKER=%q\n' "$PAYLOAD_MARKER"
} > "$OUT"

cat >> "$OUT" <<'EOSG'
SELF="$(readlink -f "${BASH_SOURCE[0]}")"
TEMP_DIR=""
RUN_TMP_ROOT="${SG_GATEWAY_RUN_TMPDIR:-/opt/sg-gateway-bootstrap-tmp}"

cleanup() { [[ -z "${TEMP_DIR:-}" || ! -d "$TEMP_DIR" ]] || rm -rf "$TEMP_DIR"; }
trap cleanup EXIT INT TERM
fail() { printf '[SG-Gateway] [ERROR] %s\n' "$*" >&2; exit 1; }

prepare_temp_root() {
  local available_kb payload_bytes payload_kb required_kb
  install -d -m 0700 "$RUN_TMP_ROOT" || fail "Не удалось создать временный каталог: $RUN_TMP_ROOT"
  available_kb="$(df -Pk "$RUN_TMP_ROOT" | awk 'NR==2 {print $4}')"
  [[ "$available_kb" =~ ^[0-9]+$ ]] || fail "Не удалось определить свободное место: $RUN_TMP_ROOT"
  payload_bytes="$(wc -c < "$SELF" | tr -d '[:space:]')"
  [[ "$payload_bytes" =~ ^[0-9]+$ ]] || fail "Не удалось определить размер RUN"
  payload_kb=$(( (payload_bytes + 1023) / 1024 ))
  required_kb=$(( payload_kb * 3 + 65536 ))
  (( available_kb >= required_kb )) || fail "Недостаточно места в $RUN_TMP_ROOT: нужно не менее $(( (required_kb + 1023) / 1024 )) MiB"
}

extract_payload() {
  local command payload actual payload_line token
  for command in awk tail sha256sum tar python3 bash readlink mktemp install df wc tr; do
    command -v "$command" >/dev/null 2>&1 || fail "Не найдена команда: $command"
  done
  prepare_temp_root
  token="${EXPECTED_VERSION//[^A-Za-z0-9]/}"
  TEMP_DIR="$(mktemp -d "$RUN_TMP_ROOT/sg-gateway-${token}.XXXXXX")"
  payload="$TEMP_DIR/payload.tar.gz"
  payload_line="$(awk -v marker="$PAYLOAD_MARKER" '$0 == marker { print NR + 1; exit }' "$SELF")"
  [[ "$payload_line" =~ ^[0-9]+$ ]] || fail "Не найден встроенный binary payload"
  tail -n "+$payload_line" "$SELF" > "$payload" || fail "Не удалось извлечь встроенный payload"
  actual="$(sha256sum "$payload" | awk '{print $1}')"
  [[ "$actual" == "$PAYLOAD_SHA256" ]] || fail "Контрольная сумма payload не совпала"
  tar -xzf "$payload" -C "$TEMP_DIR" || fail "Не удалось распаковать payload"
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
  if find "$root" -type f \( -name '*.py' -o -name '*.pyw' \) -print -quit 2>/dev/null | grep -q .; then
    fail "Public payload содержит readable Python source"
  fi
  [[ -f "$root/app/main.pyc" ]] || fail "Нет compiled app/main.pyc"
  [[ -f "$root/app/production.pyc" ]] || fail "Нет compiled app/production.pyc"
  [[ -f "$root/.sg-pyc/3.12/app/main.pyc" ]] || fail "Нет Python 3.12 bytecode bundle"
  [[ -f "$root/.sg-pyc/3.14/app/main.pyc" ]] || fail "Нет Python 3.14 bytecode bundle"
  [[ -f "$root/install.sh" ]] || fail "Нет installer"
  for forbidden in scripts tests hostd/tests release-checkpoints release-targets .github build-run.sh build-run-vendored.sh requirements-dev.txt; do
    [[ ! -e "$root/$forbidden" ]] || fail "Unexpected development material: $forbidden"
  done
  if grep -Fq 'cascade-enabled-check.pyc' "$root/deploy/sg-gateway-cascade.service"; then
    for py in 3.12 3.14; do
      [[ -f "$root/.sg-pyc/$py/deploy/cascade-enabled-check.pyc" ]] || fail "Missing Python $py Cascade helper"
    done
  fi
}

extract_payload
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
