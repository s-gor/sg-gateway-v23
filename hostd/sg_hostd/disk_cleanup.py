from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Iterable, Sequence

from sg_hostd.operation_jobs import _start


DATA_DIR = Path(os.getenv("SG_GATEWAY_DATA_DIR", "/var/lib/sg-gateway"))
JOB_DIR = Path(
    os.getenv("SG_GATEWAY_OPERATION_JOB_DIR", "/var/log/sg-gateway/operation-jobs")
)
BACKUP_ROOT = Path(os.getenv("SG_GATEWAY_BACKUP_ROOT", "/root/sg-gateway-backups"))
INSTALL_TMP_ROOT = Path(
    os.getenv("SG_GATEWAY_INSTALL_TMPDIR", "/opt/sg-gateway-bootstrap-tmp")
)
STALE_JOB_DAYS = 2
BACKUP_KEEP_COUNT = 2
TMP_MIN_AGE_SECONDS = 6 * 3600


def _format_bytes(value: int) -> str:
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    size = float(max(0, int(value)))
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{int(value)} B"


def _usage():
    target = DATA_DIR if DATA_DIR.exists() else Path("/")
    return shutil.disk_usage(str(target))


def _run_command(label: str, command: Sequence[str], timeout: int = 180) -> bool:
    print(f"[Disk Cleanup] {label}", flush=True)
    try:
        result = subprocess.run(
            list(command),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[Disk Cleanup] ПРЕДУПРЕЖДЕНИЕ: {exc}", flush=True)
        return False

    stdout = (result.stdout or "").strip()
    stderr = (result.stderr or "").strip()
    if stdout:
        print(stdout[-12000:], flush=True)
    if stderr:
        print(stderr[-12000:], flush=True)
    if result.returncode:
        print(
            f"[Disk Cleanup] ПРЕДУПРЕЖДЕНИЕ: команда завершилась с кодом {result.returncode}",
            flush=True,
        )
        return False
    return True


def _path_size(path: Path) -> int:
    try:
        if path.is_symlink() or path.is_file():
            return max(0, int(path.stat().st_size))
    except OSError:
        return 0
    total = 0
    if not path.is_dir():
        return 0
    for root, _dirs, files in os.walk(path, onerror=lambda _exc: None):
        for name in files:
            try:
                total += max(0, int((Path(root) / name).stat().st_size))
            except OSError:
                pass
    return total


def _remove_path(path: Path) -> tuple[int, int]:
    size = _path_size(path)
    try:
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            return 0, 0
    except OSError as exc:
        print(f"[Disk Cleanup] ПРЕДУПРЕЖДЕНИЕ: не удалось удалить {path}: {exc}", flush=True)
        return 0, 0
    return 1, size


def _cleanup_old_job_files(days: int = STALE_JOB_DAYS) -> tuple[int, int]:
    cutoff = time.time() - max(1, int(days)) * 86400
    removed = 0
    removed_bytes = 0
    if not JOB_DIR.is_dir():
        return removed, removed_bytes

    for path in JOB_DIR.iterdir():
        if path.suffix not in {".json", ".status", ".log", ".sh"}:
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        if not path.is_file() or stat.st_mtime >= cutoff:
            continue
        count, size = _remove_path(path)
        removed += count
        removed_bytes += size
    return removed, removed_bytes


def _cleanup_old_backups(keep: int = BACKUP_KEEP_COUNT) -> tuple[int, int]:
    """Keep only the newest SG-Gateway rollback snapshots.

    Every update stores a complete managed-paths.tar under BACKUP_ROOT. On small
    VPS disks these snapshots are the dominant source of growth. Keep the two
    newest rollback points and delete only older SG-Gateway backup directories.
    """
    if not BACKUP_ROOT.is_dir():
        return 0, 0
    candidates = []
    for path in BACKUP_ROOT.iterdir():
        if not path.is_dir():
            continue
        try:
            stamp = path.stat().st_mtime
        except OSError:
            continue
        candidates.append((stamp, path))
    candidates.sort(key=lambda item: item[0], reverse=True)

    removed = 0
    removed_bytes = 0
    for _stamp, path in candidates[max(0, int(keep)):]:
        count, size = _remove_path(path)
        removed += count
        removed_bytes += size
    return removed, removed_bytes


def _cleanup_paths_older_than(paths: Iterable[Path], age_seconds: int) -> tuple[int, int]:
    cutoff = time.time() - max(0, int(age_seconds))
    removed = 0
    removed_bytes = 0
    seen: set[str] = set()
    for path in paths:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        try:
            if path.stat().st_mtime >= cutoff:
                continue
        except OSError:
            continue
        count, size = _remove_path(path)
        removed += count
        removed_bytes += size
    return removed, removed_bytes


def _cleanup_installer_temp() -> tuple[int, int]:
    paths: list[Path] = []
    if INSTALL_TMP_ROOT.is_dir():
        paths.extend(INSTALL_TMP_ROOT.iterdir())
    for root in (Path("/tmp"), Path("/var/tmp")):
        if not root.is_dir():
            continue
        for pattern in ("sg-gateway-*", "tmp.*"):
            paths.extend(root.glob(pattern))
    return _cleanup_paths_older_than(paths, TMP_MIN_AGE_SECONDS)


def _installer_artifact_roots() -> list[Path]:
    roots = [Path("/root")]
    home = Path("/home")
    if home.is_dir():
        for child in home.iterdir():
            if child.is_dir():
                roots.extend((child, child / "Downloads"))
    return roots


def _cleanup_old_installer_artifacts() -> tuple[int, int]:
    """Remove superseded RUN/transfer files while preserving the newest copy."""
    matches: list[Path] = []
    patterns = (
        "*SG-Gateway*.run",
        "*SG-Gateway*-TRANSFER.zip",
        "*SG-Gateway*-SHA256.txt",
    )
    for root in _installer_artifact_roots():
        if not root.is_dir():
            continue
        for pattern in patterns:
            matches.extend(path for path in root.glob(pattern) if path.is_file())

    by_suffix: dict[str, list[Path]] = {"run": [], "zip": [], "txt": []}
    for path in matches:
        if path.suffix == ".run":
            by_suffix["run"].append(path)
        elif path.suffix == ".zip":
            by_suffix["zip"].append(path)
        elif path.suffix == ".txt":
            by_suffix["txt"].append(path)

    removed = 0
    removed_bytes = 0
    for paths in by_suffix.values():
        paths.sort(key=lambda path: path.stat().st_mtime if path.exists() else 0, reverse=True)
        for path in paths[1:]:
            count, size = _remove_path(path)
            removed += count
            removed_bytes += size
    return removed, removed_bytes


def _cleanup_python_caches() -> tuple[int, int]:
    paths: list[Path] = []
    for root in (Path("/root"), Path("/home")):
        if not root.exists():
            continue
        if root == Path("/root"):
            homes = [root]
        else:
            homes = [p for p in root.iterdir() if p.is_dir()]
        for home in homes:
            paths.extend(
                [
                    home / ".cache" / "pip",
                    home / ".cache" / "uv",
                    home / ".cache" / "pip-tools",
                ]
            )
    removed = 0
    removed_bytes = 0
    for path in paths:
        if not path.exists():
            continue
        count, size = _remove_path(path)
        removed += count
        removed_bytes += size
    return removed, removed_bytes


def run_disk_cleanup() -> int:
    before = _usage()
    print("[Disk Cleanup] Полная безопасная очистка диска SG-Gateway", flush=True)
    print(
        f"[Disk Cleanup] До очистки: занято {_format_bytes(before.used)}, "
        f"свободно {_format_bytes(before.free)}",
        flush=True,
    )
    print(
        "[Disk Cleanup] База данных, GeoFiles, клиенты, ключи и текущая конфигурация "
        "не затрагиваются. Из rollback-бэкапов сохраняются два самых новых.",
        flush=True,
    )

    if shutil.which("apt-get"):
        _run_command("[1/8] Очищаю кэш загруженных пакетов APT", ("apt-get", "clean"))
    else:
        print("[Disk Cleanup] [1/8] APT не найден — пропускаю", flush=True)

    if shutil.which("journalctl"):
        _run_command(
            "[2/8] Ограничиваю systemd journal до 3 дней / 128 MiB",
            ("journalctl", "--vacuum-time=3d", "--vacuum-size=128M"),
        )
    else:
        print("[Disk Cleanup] [2/8] journalctl не найден — пропускаю", flush=True)

    if shutil.which("systemd-tmpfiles"):
        _run_command(
            "[3/8] Очищаю временные файлы по системным правилам",
            ("systemd-tmpfiles", "--clean"),
        )
    else:
        print("[Disk Cleanup] [3/8] systemd-tmpfiles не найден — пропускаю", flush=True)

    removed, removed_bytes = _cleanup_installer_temp()
    print(
        f"[Disk Cleanup] [4/8] Временные файлы SG-Gateway: "
        f"удалено {removed} ({_format_bytes(removed_bytes)})",
        flush=True,
    )

    removed, removed_bytes = _cleanup_old_installer_artifacts()
    print(
        f"[Disk Cleanup] [5/8] Старые RUN/TRANSFER артефакты: "
        f"удалено {removed} ({_format_bytes(removed_bytes)})",
        flush=True,
    )

    removed, removed_bytes = _cleanup_python_caches()
    print(
        f"[Disk Cleanup] [6/8] Python download caches: "
        f"удалено {removed} ({_format_bytes(removed_bytes)})",
        flush=True,
    )

    removed, removed_bytes = _cleanup_old_backups()
    print(
        f"[Disk Cleanup] [7/8] Старые rollback-бэкапы SG-Gateway: "
        f"удалено {removed} ({_format_bytes(removed_bytes)}), сохранено последних {BACKUP_KEEP_COUNT}",
        flush=True,
    )

    removed, removed_bytes = _cleanup_old_job_files()
    print(
        f"[Disk Cleanup] [8/8] Старые терминальные задачи SG-Gateway: "
        f"удалено {removed} файлов ({_format_bytes(removed_bytes)})",
        flush=True,
    )

    after = _usage()
    freed = max(0, int(after.free) - int(before.free))
    print(
        f"[Disk Cleanup] После очистки: занято {_format_bytes(after.used)}, "
        f"свободно {_format_bytes(after.free)}",
        flush=True,
    )
    print(f"[Disk Cleanup] Освобождено: {_format_bytes(freed)}", flush=True)
    print("[Disk Cleanup] Готово. Можно вернуться в Maintenance.", flush=True)
    return 0


def start_disk_cleanup_job() -> dict:
    return _start(
        "disk_cleanup",
        "Очистка диска SG-Gateway",
        "/maintenance?tab=backups",
        "/maintenance?tab=backups",
        {"restart_expected": False},
    )
