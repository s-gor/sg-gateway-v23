// Execute the actual Cascade AJAX handler with controlled, delayed fetches.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../app/web/static/sg-cascade-v23-02.js"), "utf8")
  .split("/* SG_GATEWAY_RUN32_OPTIMIZED:BEGIN */")[1]
  .split("/* SG_GATEWAY_RUN32_OPTIMIZED:END */")[0];
let updates = 0, posts = 0;
const calls = [], timers = [];
class HTMLElement {
  constructor() { this.dataset = {}; this.classList = {add(){}, remove(){}, toggle(){}}; this.textContent = ""; }
  querySelector() { return null; }
}
class HTMLInputElement extends HTMLElement {}
class HTMLButtonElement extends HTMLElement {
  constructor() { super(); this.textContent = "Сохранить"; this.disabled = false; }
  getAttribute() { return "/cascade/mode"; }
}
const output = new HTMLElement();
const host = new HTMLElement();
host.querySelector = () => output;
class HTMLFormElement extends HTMLElement {
  constructor() { super(); this.inert = false; this.parentElement = host; }
  addEventListener(name, fn) { this[name] = fn; }
  getAttribute() { return "/cascade/mode"; }
  closest() { return null; }
  querySelectorAll() { updates++; return []; }
}
const form = new HTMLFormElement(), button = new HTMLButtonElement();
const document = {hidden: false, querySelector(sel) {return sel === "[data-cascade-grid-form]" ? form : null;}};
const context = {document, HTMLElement, HTMLInputElement, HTMLButtonElement, HTMLFormElement,
  AbortController, FormData: class {}, console: {error(){}, warn(){}},
  window: {setInterval(){}, setTimeout(fn, ms){timers.push({fn, ms}); return timers.length;},
           clearTimeout(){}, location:{href:"/cascade"}},
  fetch(url, opts) {
    if (opts.method === "POST") posts++;
    return new Promise((resolve, reject) => {
      calls.push({url, opts, resolve, reject});
      opts.signal.addEventListener("abort", () => reject(new Error("aborted")), {once: true});
    });
  }
};
vm.runInNewContext(source, context);
const event = () => ({target:form, submitter:button, preventDefault(){}});
const ok = () => ({ok:true, json:async()=>({ok:true,state:{channels:[],available_channels:[]}})});
(async () => {
  assert.equal(calls.length, 1);
  const first = form.submit(event());
  assert.equal(posts, 1); assert(form.inert); assert(button.disabled);
  assert(timers.some(x => x.ms === 600000));
  await form.submit(event()); assert.equal(posts, 1);
  calls[1].resolve(ok()); await first;
  assert.equal(updates, 1); assert(!form.inert); assert(!button.disabled);
  calls[0].resolve(ok()); await new Promise(resolve => setImmediate(resolve));
  assert.equal(updates, 1, "stale GET ignored");
  const pending = form.submit(event()); assert.equal(posts, 2);
  timers.filter(x => x.ms === 600000).at(-1).fn(); await pending;
  assert(output.textContent.includes("Сервер не подтвердил операцию вовремя"));
  assert(!form.inert); assert(!button.disabled);
  console.log("PASS: no duplicate POST, long mutation timeout, stale GET ignored, actionable timeout, form restored");
})().catch(error => {console.error(error); process.exitCode = 1;});
