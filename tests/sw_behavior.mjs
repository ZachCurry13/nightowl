// Runs src/nightowl/static/sw.js against a fake cache and a fake network (no real network). Prints "ok" or throws.
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const V = "9.9.9", code = fs.readFileSync(new URL("../src/nightowl/static/sw.js", import.meta.url), "utf8").replace("{{VERSION}}", V);
const norm = (r) => new URL(typeof r === "string" ? r : r.url, "http://x").href;
class FakeCache { constructor() { this.m = new Map(); } async match(r) { const v = this.m.get(norm(r)); return v ? v.clone() : undefined; } async put(r, v) { this.m.set(norm(r), v); } async delete(r) { return this.m.delete(norm(r)); } async keys() { return [...this.m.keys()].map((u) => ({ url: u })); } }
const store = new Map();
const caches = { open: async (n) => { if (!store.has(n)) store.set(n, new FakeCache()); return store.get(n); }, keys: async () => [...store.keys()], delete: async (n) => store.delete(n) };
let net = async () => { throw new TypeError("offline"); }, hits = 0;
const handlers = {};
const self = { addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() {}, clients: { claim: async () => {}, matchAll: async () => [] }, registration: {} };
vm.runInContext(code, vm.createContext({ self, caches, location: { origin: "http://x" }, URL, Response, Request, AbortController, setTimeout, clearTimeout, fetch: async (...a) => { hits++; return net(...a); }, Promise, console }));

const html = `<link href="/static/v/${V}/style.css"><script type="module" src="/static/v/${V}/app.js"></script>`;
const ok = (body, type = "text/html") => new Response(body, { status: 200, headers: { "content-type": type } });
async function ask(path, { mode = "navigate" } = {}) {
  const ev = { request: { method: "GET", url: "http://x" + path, mode }, responded: null, respondWith(p) { this.responded = p; }, waitUntil() {} };
  handlers.fetch(ev);
  return ev.responded ? await ev.responded : null;
}
const wait = () => new Promise((r) => setTimeout(r, 20));

// 1. network works: page passes through and is kept
net = async () => ok(html);
let r = await ask("/"); assert.equal(await r.text(), html); await wait();
assert.ok(await (await caches.open("nightowl-" + V)).match("/"), "page kept");
// 2. Cloudflare-style error page: saved page is shown
net = async () => new Response("<html>cloudflare</html>", { status: 522, headers: { "content-type": "text/html" } });
r = await ask("/"); assert.equal(await r.text(), html);
// 3. network failure: saved page is shown
net = async () => { throw new TypeError("offline"); };
r = await ask("/"); assert.equal(await r.text(), html);
// 4. server error and nothing saved: the error itself comes back (not hidden)
store.clear(); net = async () => new Response("boom", { status: 502 });
r = await ask("/"); assert.equal(r.status, 502);
// 5. a page of another release is not kept
net = async () => ok(html.replaceAll(V, "1.0.0")); await ask("/"); await wait();
assert.equal(await (await caches.open("nightowl-" + V)).match("/"), undefined);
// 6. a redirect or a login page is not kept
const red = ok("login"); Object.defineProperty(red, "redirected", { value: true });
net = async () => red; await ask("/"); await wait(); assert.equal(await (await caches.open("nightowl-" + V)).match("/"), undefined);
// 7. /api and other paths and ?nosw are never handled
for (const p of ["/api/status", "/static/icon-192.png", "/?nosw=1", "/night"]) assert.equal(await ask(p, { mode: p === "/night" ? "navigate" : "cors" }), null, p);
// 8. versioned files: cached after the first fetch, then served without the network
net = async () => ok("console.log(1)", "application/javascript"); hits = 0;
r = await ask(`/static/v/${V}/app.js`, { mode: "cors" }); assert.equal(await r.text(), "console.log(1)"); await wait();
net = async () => { throw new TypeError("offline"); };
r = await ask(`/static/v/${V}/app.js`, { mode: "cors" }); assert.equal(await r.text(), "console.log(1)");
assert.equal(await ask("/static/v/1.0.0/app.js", { mode: "cors" }), null, "other release left alone");
// 9. switched off: everything goes to the network, nothing from the copy
await (await caches.open("nightowl-off")).put("/off", new Response("1"));
net = async () => ok("live"); r = await ask("/"); assert.equal(await r.text(), "live");
await caches.delete("nightowl-off");
// 10. activation keeps the page and every file it names, including files those import, and clears an older release's copy
store.clear(); await (await caches.open("nightowl-0.0.1")).put("/", ok("old"));
net = async (u) => { const p = new URL(typeof u === "string" ? u : u.url, "http://x").pathname; return p === "/" ? ok(html) : p.endsWith("app.js") ? ok('import { a } from "./api.js"; import("./late.js");', "application/javascript") : ok("//", "application/javascript"); };
let done; handlers.activate({ waitUntil: (p) => { done = p; } }); await done;
const c = await caches.open("nightowl-" + V);
for (const f of ["/", `/static/v/${V}/style.css`, `/static/v/${V}/app.js`, `/static/v/${V}/api.js`, `/static/v/${V}/late.js`]) assert.ok(await c.match(f), "kept " + f);
assert.ok(!(await caches.keys()).includes("nightowl-0.0.1"), "old copy removed");
// 11. a push message is shown, one per kind, and a second one of the same kind makes a sound again
const shown = [];
self.registration.showNotification = async (title, o) => { shown.push([title, o.body, o.tag, o.renotify]); };
for (const m of [{ title: "NightOwl", body: "Crying heard", tag: "cry" }, { title: "NightOwl", body: "Battery low", tag: "battery" }, { body: "old server, no tag" }]) handlers.push({ data: { json: () => m }, waitUntil() {} });
assert.deepEqual(shown, [["NightOwl", "Crying heard", "nightowl-cry", true], ["NightOwl", "Battery low", "nightowl-battery", true], ["NightOwl", "old server, no tag", "nightowl-note", true]]);
console.log("ok");
