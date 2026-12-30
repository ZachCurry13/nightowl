// Settings, Alerts: the card for room temperature from a Nest thermostat (nestcard.js), against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass, server } from "./fake_page.mjs";

const { nestCard } = await import(new URL("nestcard.js", `file://${process.env.UI}/`));
const nothing = { project: "", client: "", ready: false, connected: false, link: "", devices: [], device: "", error: "", lost: false, f: null, age: null };
const ready = { ...nothing, ready: true, project: "p-1", client: "c-1", link: "https://nestservices.example/auth" }, two = [{ name: "a", label: "Hallway" }, { name: "b", label: "Upstairs" }];
const on = { ...ready, connected: true, devices: two.slice(0, 1), device: "a", f: 69.8, age: 120 };
let loads = 0;
const show = (d) => { const c = nestCard(d, () => { loads++; }); document.body.replaceChildren(c); return c; }, status = (c) => c.querySelector("small").textContent;
const inputs = (c) => c.all((e) => e.tagName === "INPUT"), type = (el, v) => { el.value = v; el.fire("input"); };
const sent = []; server.answers["/api/nest"] = (b) => { sent.push(b); return {}; };

// ---- not set up: three codes, and Save only once something was typed ----
let c = show(nothing);
assert.equal(status(c), "Optional");
assert.equal(c.button("Save").disabled, true);
["p-1", "c-1", "s-1"].forEach((v, i) => type(inputs(c)[i], v));
assert.equal(inputs(c)[2].type, "password");
c.button("Save").onclick(); await pass(10);
assert.deepEqual([sent.pop(), loads], [{ project: "p-1", client: "c-1", secret: "s-1" }, 1]);

// ---- the permission: Google's page, then the address it ended on; a refusal stays on the card ----
c = show(ready);
assert.equal(status(c), "Waiting for Google's permission");
assert.equal(c.all((e) => e.textContent === "Open Google's permission page" && e.tagName === "A")[0].href, ready.link);
server.answers["/api/nest"] = () => ({ status_: 400, text_: "That code was used already or is too old." });
type(inputs(c)[0], "https://www.google.com/?code=x"); c.button("Connect").onclick(); await pass(10);
assert.match(c.querySelector("p.warn-text").textContent, /too old/);
server.answers["/api/nest"] = (b) => { sent.push(b); return {}; };

// ---- connected: the temperature and where it was measured; the earlier steps only when asked for ----
c = show(on);
assert.equal(status(c), "70°F, 2 min ago");
assert.match(c.textContent, /Now 69\.8°F at the thermostat \(Hallway\), measured 2 min ago/);
assert.equal(inputs(c).length, 0);
c.button("Give the permission again").onclick();
assert.ok(c.button("Connect") && !c.button("Give the permission again"));

// ---- two thermostats are a question, not a problem ----
c = show({ ...on, devices: two, device: "", f: null, error: "There is more than one thermostat. Pick one." });
assert.equal(status(c), "Pick a thermostat");
assert.equal(c.querySelector("p.warn-text").textContent, "");
const pick = c.querySelector("select"); pick.value = "b"; pick.onchange(); await pass(10);
assert.deepEqual(sent.pop(), { device: "b" });

// ---- trouble is said; a lost permission opens that step by itself; forgetting asks first ----
c = show({ ...on, error: "Google did not answer." });
assert.equal(status(c), "Problem: Google did not answer.");
assert.ok(!/Now 69/.test(c.textContent) && !c.button("Connect"));
c = show({ ...on, error: "Give it again.", lost: true });
assert.ok(c.button("Connect"));
globalThis.confirm = () => globalThis.yes;
globalThis.yes = false; c.button("Forget this connection").onclick(); await pass(10);
assert.equal(sent.length, 0);
globalThis.yes = true; c.button("Forget this connection").onclick(); await pass(10);
assert.deepEqual(sent, [{ forget: true }]);
console.log("ok");
process.exit(0);
