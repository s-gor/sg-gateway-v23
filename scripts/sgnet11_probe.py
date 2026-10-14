"""Local SG-Net/1 acceptance probe for transactional server upgrades.

Never sends keys to remote hosts. Uses a temporary loopback HTTP endpoint and
real SOCKS5/TLS-authenticated SG-Net traffic whenever a device is provisioned.
"""
from __future__ import annotations

import argparse
import base64
import http.server
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time

MARKER = b"SGNET11_TCP_RELAY_ACCEPTED"
TLS_STATE = Path("/var/lib/sg-gateway/security/tls-state.json")


def _domain(cert_path: str) -> str:
    try:
        state = json.loads(TLS_STATE.read_text())
        domain = state.get("domain") if state.get("https_ready") else None
        if isinstance(domain, str) and domain.strip():
            return domain
    except (OSError, ValueError, TypeError):
        pass
    # Validated from the X509 certificate, not a hard-coded Google hostname.
    details = ssl._ssl._test_decode_cert(cert_path)  # stdlib OpenSSL decoder
    sans = [name for kind, name in details.get("subjectAltName", ()) if kind == "DNS"]
    if not sans:
        raise RuntimeError("no DNS name in TLS certificate; cannot validate SNI")
    return sans[0]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_tls(address: str, domain: str, cert_file: str, timeout: float = 15.0) -> None:
    host, port = address.rsplit(":", 1)
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.load_verify_locations(cafile=cert_file)
    context.set_alpn_protocols(["sg-net/1"])
    deadline = time.monotonic() + timeout
    last: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, int(port)), timeout=1.5) as raw:
                with context.wrap_socket(raw, server_hostname=domain) as conn:
                    if conn.version() != "TLSv1.3" or conn.selected_alpn_protocol() != "sg-net/1":
                        raise RuntimeError("wrong TLS/ALPN for SG-Net")
                    return
        except (OSError, ssl.SSLError) as exc:
            last = exc
        time.sleep(.15)
    raise RuntimeError(f"TLS/ALPN readiness failed: {type(last).__name__}")


def _recv_exact(conn: socket.socket, count: int) -> bytes:
    data = bytearray()
    while len(data) < count:
        chunk = conn.recv(count - len(data))
        if not chunk:
            raise RuntimeError("SOCKS5 closed unexpectedly")
        data.extend(chunk)
    return bytes(data)


def _http_relay(socks_port: int, http_port: int) -> None:
    with socket.create_connection(("127.0.0.1", socks_port), timeout=5) as conn:
        conn.settimeout(8)
        conn.sendall(b"\x05\x01\x00")
        if _recv_exact(conn, 2) != b"\x05\x00":
            raise RuntimeError("SOCKS5 authentication negotiation failed")
        conn.sendall(b"\x05\x01\x00\x01\x7f\x00\x00\x01" + struct.pack("!H", http_port))
        reply = _recv_exact(conn, 10)
        if reply[0] != 5 or reply[1] != 0:
            raise RuntimeError("SG-Net TCP CONNECT failed")
        conn.sendall(b"GET /sgnet11 HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n")
        out = bytearray()
        while True:
            chunk = conn.recv(64 * 1024)
            if not chunk:
                break
            out.extend(chunk)
            if len(out) > 4096:
                raise RuntimeError("unexpectedly large HTTP response")
        if b"200 OK" not in out or MARKER not in out:
            raise RuntimeError("end-to-end HTTP payload mismatch")


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(MARKER)))
        self.end_headers()
        self.wfile.write(MARKER)

    def log_message(self, *args):
        pass


def probe(config: Path, client: Path, candidate: Path | None) -> None:
    data = json.loads(config.read_text())
    if not isinstance(data, dict) or not isinstance(data.get("devices"), dict):
        raise RuntimeError("invalid SG-Net server.json")
    cert = str(data["cert_file"])
    domain = _domain(cert)
    address = str(data.get("listen", ""))
    if not address.startswith("127.0.0.1:"):
        raise RuntimeError("SG-Net must listen on 127.0.0.1 only")
    device = next(((name, record["secret_base64"])
                   for name, record in data["devices"].items()
                   if isinstance(record, dict) and not record.get("revoked")
                   and isinstance(record.get("secret_base64"), str)
                   and len(base64.b64decode(record["secret_base64"], validate=True)) >= 32), None)

    with tempfile.TemporaryDirectory(prefix="sgnet11-probe-") as name:
        directory = Path(name)
        os.chmod(directory, 0o700)
        server = None
        subprocess_client = None
        if candidate:
            p = _free_port()
            address = f"127.0.0.1:{p}"
            isolated = dict(data, listen=address)
            candidate_config = directory / "server.json"
            candidate_config.write_text(json.dumps(isolated))
            candidate_config.chmod(0o600)
            server = subprocess.Popen([str(candidate), "-config", str(candidate_config)],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            _wait_tls(address, domain, cert)
            if device is None:
                print("PASS TLS/ALPN (no non-revoked device; authenticated relay not tested)")
                return
            http_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            thread = threading.Thread(target=http_server.serve_forever, daemon=True)
            thread.start()
            try:
                proxy_port = _free_port()
                client_config = directory / "client.json"
                client_config.write_text(json.dumps({
                    "listen": f"127.0.0.1:{proxy_port}",
                    "server": address, "server_name": domain,
                    "device_id": device[0], "secret_base64": device[1],
                    "ca_file": cert,
                }))
                client_config.chmod(0o600)
                subprocess_client = subprocess.Popen(
                    [str(client), "-config", str(client_config)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                deadline = time.monotonic() + 12
                error = None
                while time.monotonic() < deadline:
                    if subprocess_client.poll() is not None:
                        raise RuntimeError("SG-Net client exited during relay probe")
                    try:
                        _http_relay(proxy_port, http_server.server_port)
                        print("PASS TLS/ALPN + per-device HMAC auth + SOCKS5 + TCP HTTP")
                        return
                    except (OSError, RuntimeError) as exc:
                        error = exc
                        time.sleep(.15)
                raise RuntimeError(f"authenticated SG-Net TCP probe failed ({type(error).__name__})")
            finally:
                http_server.shutdown()
                http_server.server_close()
        finally:
            for proc in (subprocess_client, server):
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--client", required=True, type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    try:
        probe(args.config, args.client, args.candidate)
    except (OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        raise SystemExit(f"FAIL SG-Net 1.1 probe: {type(exc).__name__}: {exc}")
