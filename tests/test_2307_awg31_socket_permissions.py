from pathlib import Path
import ctypes
import errno
import os
import socket
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]

def test_installer_does_not_recursively_chmod_live_uapi_or_netns():
    source = (ROOT / "install.sh").read_text()
    function = source.split("enforce_full_sg_permissions() {", 1)[1].split("verify_full_sg_permissions() {", 1)[0]
    paths = function.split("local -a paths=(", 1)[1].split(")", 1)[0]
    assert "/run/amneziawg" not in paths
    assert "/run/netns" not in paths
    assert 'chmod 0755 "$path"' in function
    assert "secure_warp_secrets" in function
    assert "set_xray_config_permissions" in function

@pytest.mark.skipif(sys.platform != "linux", reason="Linux inotify")
def test_live_socket_chmod_causes_awg_go_inotify_read_failure(tmp_path):
    lib = ctypes.CDLL(None, use_errno=True)
    path = tmp_path / "awg31.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        listener.listen()
        fd = lib.inotify_init1(os.O_NONBLOCK)
        assert fd >= 0
        try:
            assert lib.inotify_add_watch(fd, os.fsencode(path), 4 | 0x200 | 0x400) >= 0
            with pytest.raises(OSError) as exc:
                os.read(fd, 0)
            assert exc.value.errno == errno.EAGAIN
            path.chmod(0o777)
            with pytest.raises(OSError) as exc:
                os.read(fd, 0)
            assert exc.value.errno == errno.EINVAL
        finally:
            os.close(fd)
