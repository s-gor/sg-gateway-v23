from pathlib import Path


def test_clean_installer_keeps_mihomo_ready():
    text = Path("install.sh").read_text(encoding="utf-8")
    assert "Mihomo runtime: clean install idle configuration ready" in text
    assert "systemctl enable --now mihomo.service" in text
    assert "systemctl disable sg-gateway-awg.service sg-gateway-singbox.service mihomo.service" not in text
    assert "listeners: []" in text
    assert "/usr/local/bin/mihomo -t -f /etc/mihomo/config.yaml" in text


def test_zero_client_apply_keeps_mihomo_active():
    text = Path("hostd/sg_hostd/client_runtime.py").read_text(encoding="utf-8")
    marker = 'def _apply_mihomo() -> EngineResult:'
    block = text.split(marker, 1)[1].split('def _singbox_binary()', 1)[0]
    assert '["systemctl", "stop", "mihomo.service"]' not in block
    assert '["systemctl", "enable", "mihomo.service"]' in block
    assert '["systemctl", "restart", "mihomo.service"]' in block
    assert '"Mihomo runtime готов; активных клиентов нет"' in block


def test_health_treats_idle_mihomo_as_ready_not_unused():
    text = Path("app/mihomo/service.py").read_text(encoding="utf-8")
    block = text.split('def health_status()', 1)[1].split('def build_device_yaml', 1)[0]
    assert "Не используется: служба Mihomo выключена" not in block
    assert "runtime готов; активных клиентов нет" in block


def test_installer_recovers_stopped_mihomo_without_rewriting_config(tmp_path):
    import re
    import shlex
    import subprocess

    source = Path("install.sh").read_text(encoding="utf-8")
    match = re.search(r"(?ms)^ensure_mihomo_runtime_ready\(\) \{\n.*?^\}\n", source)
    assert match
    config = tmp_path / "config.yaml"
    config.write_text("mode: rule\nlisteners: []\n")
    binary = tmp_path / "mihomo"
    binary.write_text("#!/bin/sh\n[ \"$1\" = -t ] && [ \"$2\" = -f ] && [ -f \"$3\" ]\n")
    binary.chmod(0o755)
    script = '''
set -euo pipefail
active=0
enabled=0
systemctl_with_retry() {
    case "$1" in
      enable) enabled=1 ;;
      start) active=1 ;;
      *) return 2 ;;
    esac
}
systemctl() {
    case "$1" in
      is-active) [[ "$active" = 1 ]] ;;
      is-enabled) [[ "$enabled" = 1 ]] ;;
      *) return 2 ;;
    esac
}
''' + match.group(0) + "\nensure_mihomo_runtime_ready " + shlex.quote(str(config)) + " " + shlex.quote(str(binary))
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "active and enabled" in result.stdout
    assert config.read_text() == "mode: rule\nlisteners: []\n"
    failed = subprocess.run(["bash", "-c", script.replace("start) active=1", "start) active=0")], capture_output=True, text=True)
    assert failed.returncode != 0
    assert "active and enabled" not in failed.stdout
    assert "inactive allowed" not in source


def test_explicitly_disabled_listeners_keep_idle_core_ready(tmp_path, monkeypatch):
    from app.mihomo import helper

    candidate = tmp_path / "candidate.yaml"
    candidate.write_text("mode: rule\nlisteners: []\n")
    config = tmp_path / "config.yaml"
    calls = []
    monkeypatch.setattr(helper, "MIHOMO_CANDIDATE", candidate)
    monkeypatch.setattr(helper, "MIHOMO_CONFIG", config)
    monkeypatch.setattr(helper, "_meta", lambda: {"protocols": [], "client_count": 0})
    monkeypatch.setattr(helper, "_backup_current", lambda: tmp_path / "backup")
    monkeypatch.setattr(helper, "_test", lambda path: calls.append(("test", path)))
    monkeypatch.setattr(helper, "_copy_atomic", lambda src, dst, mode: dst.write_bytes(src.read_bytes()))
    monkeypatch.setattr(helper, "_run", lambda command, **kw: calls.append(tuple(command)))
    monkeypatch.setattr(helper, "_write_applied_meta", lambda meta: None)
    def unexpected(*args):
        raise AssertionError("Idle mode must not open listeners or configure TLS/firewall")
    monkeypatch.setattr(helper, "_configure_local_firewall", unexpected)
    monkeypatch.setattr(helper, "_sync_tls", unexpected)
    result = helper.apply_candidate()
    assert result["ok"] and result["protocols"] == []
    assert config.read_text() == candidate.read_text()
    assert ("systemctl", "enable", "mihomo.service") in calls
    assert ("systemctl", "restart", "mihomo.service") in calls
    assert ("systemctl", "is-active", "--quiet", "mihomo.service") in calls
    assert not any("stop" in call or "disable" in call for call in calls)
