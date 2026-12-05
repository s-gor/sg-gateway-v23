from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "deploy/full-uninstall-ubuntu.sh").read_text()


def test_uninstall_cleans_managed_dropins():
    for svc in ("mihomo", "sg-gateway-awg", "sg-gateway-awg3",
                "sg-gateway-awg31", "sg-gateway-singbox"):
        assert f"/etc/systemd/system/{svc}.service.d" in SOURCE


def test_runtime_residue_verifier_detects_live_objects():
    fn = re.search(r"(?ms)^verify_runtime_residue\(\) \{\n.*?^\}\n", SOURCE)
    assert fn
    script = r'''
systemctl() { [[ "$RESIDUE" == service && "$1" == is-active && "$3" == mihomo.service ]]; }
ip() {
    case "$1 $2" in
      "link show") [[ "$RESIDUE" == link && "$4" == awg31 ]] ;;
      "netns list") if [[ "$RESIDUE" == netns ]]; then echo "sg-cascade-awg (id: 0)"; fi ;;
      "rule show") if [[ "$RESIDUE" == rule ]]; then echo "10940: from all fwmark 0x2302 lookup 10940"; fi ;;
      *) return 1 ;;
    esac
}
nft() { if [[ "$RESIDUE" == nft ]]; then echo "table ip sg_routing_ingress"; else echo "table ip unrelated"; fi; }
'''
    body = fn.group().replace("/etc/systemd/system/", "/nonexistent-sg-test/")
    for residue in ("none", "service", "link", "netns", "rule", "nft"):
        result = subprocess.run(["bash", "-c", f"RESIDUE={residue}\n" + script + body + "\nverify_runtime_residue"], capture_output=True, text=True)
        assert (result.returncode == 0) == (residue == "none"), (residue, result.stderr)


def test_full_uninstall_requires_both_account_and_live_runtime_checks():
    assert 'run_stage 7 "Удаление service account и проверка чистоты" remove_account_and_verify_all' in SOURCE
    fn = re.search(r"(?ms)^remove_account_and_verify_all\(\) \{\n.*?^\}\n", SOURCE)
    assert fn
    for account_rc, runtime_rc in ((0, 0), (1, 0), (0, 1)):
        script = f"remove_account_and_verify() {{ return {account_rc}; }}\nverify_runtime_residue() {{ return {runtime_rc}; }}\n"
        result = subprocess.run(["bash", "-c", script + fn.group() + "\nremove_account_and_verify_all"])
        assert (result.returncode == 0) == (account_rc == runtime_rc == 0)
