// At home, straight to the server (home.js), against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass, server } from "./fake_page.mjs";

const HOME = "http://192.168.1.20:8099", asked = () => server.asked.splice(0), at = (list) => list.filter((p) => p.startsWith(HOME)).map((p) => p.slice(HOME.length));
let visit = 0, passes = 0;
async function open() {   // load the page: fresh copies of both modules
  const n = ++visit, load = (f) => import(new URL(f, `file://${process.env.UI}/`));
  server.asked.length = 0;
  const [{ api }, home] = [await load("api.js"), await load(`home.js?${n}`)];
  home.watchHome(); await pass(100);
  return { api, home };
}
const outside = () => {
  server.answers["/api/home/pass"] = () => ({ url: HOME, nonce: `n${++passes}`, proof: `p${passes}`, token: "secret-pass", ends: Date.now() / 1000 + 3600, reads: ["/api/status", "/api/camera/picture"] });
  server.answers["/api/status"] = { from: "outside" }; server.answers["/api/trends"] = { from: "outside" }; server.answers["/api/marks"] = { from: "outside" };
};
const atHome = () => { server.answers[`${HOME}/api/home/hello`] = () => ({ proof: `p${passes}` }); server.answers[`${HOME}/api/status`] = { from: "home" }; };
outside(); atHome();

// ---- not switched on: the home address is never asked ----
let { api, home } = await open();
await pass(300_000);
assert.deepEqual(asked(), []);
assert.equal((await api("/api/status")).from, "outside");

// ---- switched on with a tap ----
assert.equal(await home.tryHome(), true);
assert.equal(server.options.targetAddressSpace, "local", "an https page has to say that the plain http address is on the home network");
assert.equal(server.options.credentials, "omit");
assert.equal(server.options.headers, undefined, "the pass is not sent before the server has shown who it is");
asked();
assert.equal((await api("/api/status")).from, "home");
assert.equal(server.options.headers.Authorization, "Bearer secret-pass");
assert.equal((await api("/api/trends")).from, "outside", "what the pass does not open goes the usual way");
await api("/api/marks", { kind: "woke" });
assert.deepEqual(asked(), [`${HOME}/api/status`, "/api/trends", "/api/marks"], "and so does every change");

// ---- the next visit finds it by itself ----
({ api, home } = await open());
assert.deepEqual([home.isDirect(), (await api("/api/status")).from], [true, "home"]);

// ---- leaving the house: the same question is answered from outside, and nothing waits long ----
server.slow = (key) => key.startsWith(HOME);
const before = Date.now(), question = api("/api/status");
await pass(6000);
assert.equal((await question).from, "outside");
assert.ok(Date.now() - before <= 6000);
assert.equal(home.isDirect(), false);
await pass(5000); asked();
assert.equal((await api("/api/status")).from, "outside");
assert.deepEqual(asked(), ["/api/status"], "away from home the home address is left alone");
await pass(200_000);
assert.ok(at(asked()).length <= 4, "and only looked for about once a minute");
document.hidden = true; await pass(200_000);
assert.deepEqual(at(asked()), [], "and not at all while nobody is looking");
document.hidden = false; server.slow = null;
document.fire("visibilitychange"); await pass(1000);
assert.equal((await api("/api/status")).from, "home", "back home, back to the short way");

// ---- something else has that address: it gets a question, never the pass ----
server.answers[`${HOME}/api/home/hello`] = { proof: "a guess" };
({ api, home } = await open());
assert.equal((await api("/api/status")).from, "outside");
assert.deepEqual(at(asked()), ["/api/home/hello"]);
atHome();

// ---- the server was restarted: the old pass is refused, and a new one fetched a moment later ----
({ api, home } = await open());
server.answers[`${HOME}/api/status`] = { status_: 401 };
assert.equal((await api("/api/status")).from, "outside");
server.answers[`${HOME}/api/status`] = { from: "home" };
await pass(6000);
assert.equal((await api("/api/status")).from, "home");

// ---- the internet is out: at home the last pass still opens the door ----
for (const k of ["/api/home/pass", "/api/status"]) delete server.answers[k];
({ api, home } = await open());
assert.equal((await api("/api/status")).from, "home");
home.homeOff();
await assert.rejects(api("/api/status"));
({ api, home } = await open());
assert.equal(home.isDirect(), false, "switched off stays off");
console.log("ok");
process.exit(0);
