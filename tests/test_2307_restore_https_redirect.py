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
  while(navigations.length===0 && timers.length && expected) {
    if(requests.length>4) break;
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
