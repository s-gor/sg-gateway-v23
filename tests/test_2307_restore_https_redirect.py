from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "app/web/static/sg-maintenance-recovery-v1.js"


def test_https_panel_redirect_preserves_operation_and_uses_certificate_domain():
    source = (ROOT / "deploy/configure-panel-access.sh").read_text()
    panel = source.split("server {\n    listen $PUBLIC_PORT ssl;", 1)[1].split("\nEOF", 1)[0]
    assert r"error_page 497 =303 https://$domain:$PUBLIC_PORT\$request_uri;" in panel
    assert "error_page 502 503 504 =200 /__sg_gateway_restarting;" in panel
    assert "maintenance-recovery-v3" in (ROOT / "app/web/templates/base.html").read_text()
    assert subprocess.run(["bash", "-n", str(ROOT / "deploy/configure-panel-access.sh")]).returncode == 0


def test_restore_reconnect_without_receiving_https_address():
    if not shutil.which("node"):
        pytest.skip("Node.js is required for JavaScript state-machine regression")
    harness = """
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const code = fs.readFileSync(process.argv[1], 'utf8');
async function scenario({url, log, kind, status, response, error, expected, secureProbe=false}) {
  const timers = [];
  const navigations = [];
  const requests = [];
  const root = {dataset: {kind, statusUrl: '/operations/test/status'}};
  const items = {'opjob-log': {textContent: log}, 'opjob-status': {textContent: status}, 'opjob-message': {}};
  const document = {
    querySelectorAll: () => [],
    querySelector: s => s.includes('data-restart-expected') ? root : null,
    getElementById: id => items[id] || null,
    body: {dataset: {}}
  };
  const window = {location:{href:url,pathname:'/operations/test',search:'?x=1',hash:'',
    replace:v=>navigations.push(v)}, setTimeout: fn=>timers.push(fn)};
  const fetch = async (target, options) => {
    requests.push({target, options});
    if (options.redirect === 'manual') {
      if (error) throw Error('temporary outage');
      return {type: response, status: response === 'opaqueredirect' ? 0 : 200};
    }
    if (secureProbe) return {type:'opaque',status:0};
    throw Error('old IP TLS certificate mismatch');
  };
  vm.runInNewContext(code, {window,document,URL,fetch,console});
  assert(timers.length>0, 'restore reconnect timer');
  await timers.shift()();
  for(let i=0; i<4 && navigations.length===0 && timers.length && expected; i++) {
    await timers.shift()();
  }
  assert.deepStrictEqual(navigations, expected ? [expected] : []);
  if(response==='opaqueredirect' && kind==='full_backup_restore') {
    assert.equal(requests[0].options.redirect,'manual');
    assert.equal(requests[0].options.credentials,'same-origin');
    assert.equal(requests[0].target,'http://127.0.0.1:63443/operations/test/status');
  }
}
(async()=>{
  const base={url:'http://127.0.0.1:63443/operations/test?x=1',log:'before address',kind:'full_backup_restore',status:'running'};
  await scenario({...base,response:'opaqueredirect',expected:base.url});
  await scenario({...base,response:'basic',expected:null});
  await scenario({...base,error:true,expected:null});
  await scenario({...base,kind:'panel_update_channel',response:'basic',expected:null});
  await scenario({...base,url:'https://panel.test:63443/operations/test?x=1',response:'basic',expected:null});
  await scenario({...base,log:'[Restore 6/8] Адрес панели после переключения: https://panel.test:63443',response:'basic',secureProbe:true,expected:'https://panel.test:63443/operations/test?x=1'});
  console.log('restore reconnect state-machine: PASS');
})().catch(err=>{console.error(err);process.exit(1)});
"""
    result = subprocess.run(["node", "-e", harness, str(SCRIPT)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr + result.stdout


def test_restore_http_to_https_with_real_nginx_and_browser(tmp_path):
    """Exercise the actual generated server block, including a missed log poll."""
    import http.client
    import os
    import socket
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    image = os.environ.get("SG_NGINX_TEST_IMAGE")
    if not image:
        pytest.skip("isolated Nginx image not requested")
    from playwright.sync_api import sync_playwright

    source = (ROOT / "deploy/configure-panel-access.sh").read_text()
    start = source.index("server {\n    listen $PUBLIC_PORT ssl;")
    end = source.index("\nEOF", start)
    template = source[start:end]
    js = SCRIPT.read_text()
    cert = tmp_path / "cert.pem"
    key = tmp_path / "key.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-subj", "/CN=panel.test", "-addext", "subjectAltName=DNS:panel.test",
         "-keyout", str(key), "-out", str(cert)],
        check=True, capture_output=True,
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    job = "/operations/restore-test?tab=backups"
    switched = False

    class Backend(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path.startswith("/operations/restore-test/status"):
                body = b'{"status":"running"}'
                content_type = "application/json"
            else:
                status = "success" if switched else "running"
                body = (
                    '<!doctype html><section class="opjob-page" data-restart-expected="1" '
                    'data-kind="full_backup_restore" data-status-url="/operations/restore-test/status">'
                    f'<span id="opjob-status">{status}</span>'
                    '<pre id="opjob-log">Address not received in the last HTTP poll</pre>'
                    '<span id="opjob-message"></span></section><script>' + js + '</script>'
                ).encode()
                content_type = "text/html"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.end_headers()
            self.wfile.write(body)

    backend = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
    worker = threading.Thread(target=backend.serve_forever, daemon=True)
    worker.start()
    env = dict(os.environ, PUBLIC_PORT=str(port), BACKEND_PORT=str(backend.server_port),
               domain="panel.test", cert="/case/cert.pem", key="/case/key.pem",
               PLACEHOLDER_ROOT="/case", cookie_security_directive="")
    tls_block = subprocess.check_output(
        ["bash", "-c", "cat <<EOF\n" + template + "\nEOF\n"], env=env, text=True
    )
    conf = tmp_path / "nginx.conf"

    def write(block):
        conf.write_text("pid /tmp/sg-restore-nginx.pid;\nerror_log stderr;\nevents {}\nhttp { access_log off;\n" + block + "\n}\n")

    def request(method="GET"):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request(method, job, body="unused" if method == "POST" else None,
                               headers={"Host": "untrusted.example"})
            response = connection.getresponse()
            result = response.status, response.getheader("Location")
            response.read()
            return result
        finally:
            connection.close()

    write(f"server {{ listen {port}; location / {{ proxy_pass http://127.0.0.1:{backend.server_port}; }} }}")
    cid = None
    try:
        cid = subprocess.check_output(
            ["docker", "run", "-d", "--network=host", "-v", str(tmp_path) + ":/case:ro",
             "--entrypoint", "nginx", image, "-c", "/case/nginx.conf", "-g", "daemon off;"],
            text=True, timeout=60,
        ).strip()
        for _ in range(50):
            try:
                if request()[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(0.2)
        else:
            pytest.fail("HTTP test listener never became ready")

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=["--host-resolver-rules=MAP panel.test 127.0.0.1", "--no-proxy-server"],
            )
            try:
                context = browser.new_context(ignore_https_errors=True)
                page = context.new_page()
                # Model the old IP's certificate mismatch explicitly; allow the
                # synthetic certificate only on the canonical test hostname.
                page.route(f"https://127.0.0.1:{port}/**", lambda route: route.abort())
                page.goto(f"http://127.0.0.1:{port}{job}")
                assert page.locator("#opjob-status").inner_text() == "running"
                switched = True
                write(tls_block)
                subprocess.run(["docker", "exec", cid, "nginx", "-t", "-c", "/case/nginx.conf"],
                               check=True, capture_output=True, timeout=20)
                subprocess.run(["docker", "exec", cid, "nginx", "-s", "reload", "-c", "/case/nginx.conf"],
                               check=True, capture_output=True, timeout=20)
                expected = (303, f"https://panel.test:{port}{job}")
                for _ in range(50):
                    try:
                        if request() == expected:
                            break
                    except OSError:
                        pass
                    time.sleep(0.2)
                else:
                    pytest.fail("HTTP request on TLS panel port did not redirect")
                assert request("POST") == expected
                page.wait_for_url(expected[1], timeout=20000)
                assert page.locator("#opjob-status").inner_text() == "success"
            finally:
                browser.close()
    finally:
        if cid:
            subprocess.run(["docker", "rm", "-f", cid], check=False, capture_output=True, timeout=30)
        backend.shutdown()
        backend.server_close()
