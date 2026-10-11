from __future__ import annotations

import importlib
import py_compile
import subprocess
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from flask import Flask

import app.system_disk_cleanup_http as cleanup_http
from sg_hostd import disk_cleanup, operation_jobs


ROOT = Path(__file__).resolve().parents[1]


def test_system_disk_cleanup_http_starts_live_terminal(monkeypatch) -> None:
    app = Flask(__name__)
    app.secret_key = "test"

    @app.get("/system")
    def system():
        return "system"

    cleanup_http.register_system_disk_cleanup(app)
    monkeypatch.setattr(
        cleanup_http,
        "run_hostd_command",
        lambda command, timeout=20: SimpleNamespace(
            status="ok",
            message="started",
            payload={"job_id": "20260820150000-abcdef123456"},
        ),
    )

    response = app.test_client().post("/system/disk/cleanup")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(
        "/system/disk/cleanup/20260820150000-abcdef123456"
    )


def test_disk_cleanup_removes_only_stale_operation_job_files(
    monkeypatch,
    tmp_path: Path,
) -> None:
    old_log = tmp_path / "old.log"
    new_log = tmp_path / "new.log"
    unrelated = tmp_path / "keep.txt"
    old_log.write_bytes(b"old terminal")
    new_log.write_bytes(b"new terminal")
    unrelated.write_bytes(b"unrelated")

    stale = time.time() - 30 * 86400
    os.utime(old_log, (stale, stale))
    os.utime(unrelated, (stale, stale))

    monkeypatch.setattr(disk_cleanup, "JOB_DIR", tmp_path)
    removed, removed_bytes = disk_cleanup._cleanup_old_job_files(days=14)

    assert removed == 1
    assert removed_bytes == len(b"old terminal")
    assert not old_log.exists()
    assert new_log.exists()
    assert unrelated.exists()


def test_disk_cleanup_job_uses_shared_operation_runner(monkeypatch) -> None:
    captured: dict = {}

    def fake_start(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return {"job_id": "20260820150000-abcdef123456"}

    monkeypatch.setattr(disk_cleanup, "_start", fake_start)
    result = disk_cleanup.start_disk_cleanup_job()

    assert result["job_id"] == "20260820150000-abcdef123456"
    assert captured["args"][0] == "disk_cleanup"
    assert captured["args"][2] == "/maintenance?tab=backups"
    assert captured["args"][3] == "/maintenance?tab=backups"
    assert captured["kwargs"] == {}


def test_operation_job_runner_command_uses_module_for_sourceless_payload() -> None:
    command = operation_jobs._runner_command(
        "disk_cleanup",
        "20261001120627-abcdef123456",
    )

    assert command == (
        str(operation_jobs.PYTHON),
        "-m",
        "sg_hostd.operation_job_runner",
        "disk_cleanup",
        "20261001120627-abcdef123456",
    )
    assert "operation_job_runner.py" not in command


def test_operation_job_runner_module_starts_from_pyc_without_source(tmp_path: Path) -> None:
    project_root = tmp_path / "payload"
    package = project_root / "hostd" / "sg_hostd"
    package.mkdir(parents=True)

    source = ROOT / "hostd" / "sg_hostd" / "operation_job_runner.py"
    runner_source = package / "operation_job_runner.py"
    init_source = package / "__init__.py"
    runner_source.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    init_source.write_text("", encoding="utf-8")

    py_compile.compile(
        str(runner_source),
        cfile=str(runner_source.with_suffix(".pyc")),
        doraise=True,
    )
    py_compile.compile(
        str(init_source),
        cfile=str(init_source.with_suffix(".pyc")),
        doraise=True,
    )
    runner_source.unlink()
    init_source.unlink()

    env = dict(os.environ)
    env["PYTHONPATH"] = str(project_root / "hostd")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "sg_hostd.operation_job_runner",
            "unknown_probe",
            "20261001120627-abcdef123456",
        ],
        cwd=str(project_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )

    # The runner itself loaded and reached main(). The deliberate unknown kind
    # is expected to fail inside the runner, not in the interpreter loader.
    assert result.returncode == 1
    assert "can't open file" not in result.stderr
    assert "Неизвестный тип задачи" in result.stderr


def test_operation_job_runner_dispatches_disk_cleanup(monkeypatch, tmp_path: Path) -> None:
    # operation_job_runner is an executable module that intentionally installs
    # production defaults at import time. Import it only inside this isolated
    # test after replacing every runtime path, so collection cannot leak
    # production paths into the rest of the test suite.
    monkeypatch.setenv("SG_GATEWAY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SG_GATEWAY_LOG_DIR", str(tmp_path / "log"))
    monkeypatch.setenv("SG_GATEWAY_SECURITY_STATE_DIR", str(tmp_path / "security"))
    monkeypatch.setenv("SG_GATEWAY_OPERATION_JOB_DIR", str(tmp_path / "jobs"))

    sys.modules.pop("sg_hostd.operation_job_runner", None)
    operation_job_runner = importlib.import_module("sg_hostd.operation_job_runner")
    called = {"count": 0}

    def fake_cleanup() -> int:
        called["count"] += 1
        return 0

    monkeypatch.setattr(disk_cleanup, "run_disk_cleanup", fake_cleanup)
    monkeypatch.setattr(
        sys,
        "argv",
        ["operation_job_runner.py", "disk_cleanup", "20260820150000-abcdef123456"],
    )

    assert operation_job_runner.main() == 0
    assert called["count"] == 1


def test_disk_cleanup_ui_is_moved_from_system_to_maintenance() -> None:
    system_javascript = (
        ROOT / "app" / "web" / "static" / "sg-disk-breakdown-v2.js"
    ).read_text(encoding="utf-8")
    maintenance_javascript = (
        ROOT / "app" / "web" / "static" / "sg-maintenance-recovery-v1.js"
    ).read_text(encoding="utf-8")
    production = (ROOT / "app" / "production.py").read_text(encoding="utf-8")
    http_source = (
        ROOT / "app" / "system_disk_cleanup_http.py"
    ).read_text(encoding="utf-8")
    hostd = (ROOT / "hostd" / "sg_hostd" / "app.py").read_text(encoding="utf-8")
    cleanup_source = (
        ROOT / "hostd" / "sg_hostd" / "disk_cleanup.py"
    ).read_text(encoding="utf-8")
    runner_source = (
        ROOT / "hostd" / "sg_hostd" / "operation_job_runner.py"
    ).read_text(encoding="utf-8")

    assert '/system/disk/cleanup' not in system_javascript
    assert "ensureCleanupButton" not in system_javascript
    assert 'action="/system/disk/cleanup"' in maintenance_javascript
    assert "data-sg-maintenance-disk-cleanup" in maintenance_javascript
    assert "Безопасная очистка диска" in maintenance_javascript
    assert 'active_page="maintenance"' in http_source
    assert 'url_for("maintenance", tab="backups")' in http_source
    assert '"/maintenance?tab=backups"' in cleanup_source
    assert "register_system_disk_cleanup(app)" in production
    assert 'SYSTEM_DISK_CLEANUP_COMMAND = "system.disk.cleanup.start"' in hostd
    assert "autoremove" not in cleanup_source
    assert "command=(str(PYTHON)" not in cleanup_source
    assert 'if sys.argv[1] == "disk_cleanup"' in runner_source


def test_disk_cleanup_keeps_only_two_newest_rollback_backups(monkeypatch, tmp_path: Path) -> None:
    root = tmp_path / "backups"
    root.mkdir()
    created = []
    now = time.time()
    for index in range(4):
        path = root / f"backup-{index}"
        path.mkdir()
        (path / "managed-paths.tar").write_bytes(b"x" * (index + 1))
        stamp = now - index * 100
        os.utime(path, (stamp, stamp))
        created.append(path)

    monkeypatch.setattr(disk_cleanup, "BACKUP_ROOT", root)
    removed, removed_bytes = disk_cleanup._cleanup_old_backups(keep=2)

    assert removed == 2
    assert removed_bytes > 0
    assert created[0].exists()
    assert created[1].exists()
    assert not created[2].exists()
    assert not created[3].exists()


def test_disk_cleanup_removes_superseded_run_artifacts_but_keeps_newest(monkeypatch, tmp_path: Path) -> None:
    old_run = tmp_path / "16-SG-Gateway-old.run"
    new_run = tmp_path / "17-SG-Gateway-new.run"
    old_zip = tmp_path / "16-SG-Gateway-old-TRANSFER.zip"
    new_zip = tmp_path / "17-SG-Gateway-new-TRANSFER.zip"
    for path in (old_run, new_run, old_zip, new_zip):
        path.write_bytes(b"x" * 32)

    now = time.time()
    os.utime(old_run, (now - 100, now - 100))
    os.utime(old_zip, (now - 100, now - 100))
    os.utime(new_run, (now, now))
    os.utime(new_zip, (now, now))

    monkeypatch.setattr(disk_cleanup, "_installer_artifact_roots", lambda: [tmp_path])
    removed, removed_bytes = disk_cleanup._cleanup_old_installer_artifacts()

    assert removed == 2
    assert removed_bytes == 64
    assert not old_run.exists()
    assert not old_zip.exists()
    assert new_run.exists()
    assert new_zip.exists()


def test_disk_cleanup_does_not_touch_non_sg_tmp(monkeypatch, tmp_path: Path) -> None:
    install_tmp = tmp_path / "install-tmp"
    install_tmp.mkdir()
    sg_tmp = install_tmp / "sg-gateway-old"
    sg_tmp.mkdir()
    unrelated = tmp_path / "tmp.unrelated"
    unrelated.mkdir()

    old = time.time() - disk_cleanup.TMP_MIN_AGE_SECONDS - 10
    os.utime(sg_tmp, (old, old))
    os.utime(unrelated, (old, old))

    monkeypatch.setattr(disk_cleanup, "INSTALL_TMP_ROOT", install_tmp)
    monkeypatch.setattr(disk_cleanup, "TMP_ROOTS", (tmp_path / "system-tmp",))
    monkeypatch.setattr(disk_cleanup, "TMP_MIN_AGE_SECONDS", 1)

    removed, _ = disk_cleanup._cleanup_installer_temp()

    assert removed == 1
    assert not sg_tmp.exists()
    assert unrelated.exists()
