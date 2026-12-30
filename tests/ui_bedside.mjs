// The Bedside (Night) screen with the camera in it, against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass, server } from "./fake_page.mjs";

const el = (tag, id, ...kids) => { const e = document.createElement(tag); if (id) e.setAttribute("id", id); e.append(...kids); return e; };
const theme = document.createElement("link"); theme.setAttribute("href", "/themes/v/1.0.0/night.css");
const bedside = el("div", "bedside", el("div", "b-rot", el("div", "b-stage", el("div", "b-drift", el("div", "b-items"))), el("div", "b-alert"), el("div", "b-controls", el("button", "bedside-set"), el("button", "bedside-off")), el("div", "b-set")));
document.body.append(theme, bedside);
bedside.hidden = true;

const load = (f) => import(new URL(f, `file://${process.env.UI}/`));
// A look saved by a version that had no camera in it.
localStorage.setItem("nightowl-bedside-v1", JSON.stringify({ look: "Night", looks: { Night: { color: "blue", items: [{ id: "level", on: true, size: 3 }, { id: "clock", on: true, size: 1 }] } } }));
const { startBedside, stopBedside } = await load("bedside.js"), { load: prefs } = await load("bedsideprefs.js");
const $ = (id) => document.getElementById(id), shown = () => $("b-items").children.map((e) => e.dataset.id), secs = () => Math.floor(Date.now() / 1000);
server.answers["/api/status"] = { state: "ok", latest: { hr: 118, ox: 98, charging: 0, sleep_name: "light", alerts: "" }, latest_age: 8, run: { minutes: 12 } };
const camera = (o = {}) => ({ on: true, reason: "", error: "", meter: true, rtsp: true, picture_age: 2, trouble: [], last: { cry: null }, ...o }), level = { on: true, db: -60, cry_on: true, cry: 0.01, cry_age: 2, threshold: 30 };
server.answers["/api/camera"] = camera(); server.answers["/api/camera/level"] = level;

// ---- the plain Bedside screen stays as it was ----
startBedside(); await pass(6000);
assert.deepEqual(shown(), ["level", "clock"], "an older look does not get a camera by itself");
assert.ok(!server.asked.some((p) => p.startsWith("/api/camera")), "and asks the camera for nothing");
assert.match(theme.getAttribute("href"), /v\/1\.0\.0\/bluelight\.css$/);
stopBedside();
assert.match(theme.getAttribute("href"), /night\.css$/);

// ---- Night, from the full-screen camera ----
startBedside({ camera: true }); await pass(3000);
assert.deepEqual(shown(), ["cam", "level", "since", "vals", "sound", "clock"]);
const picture = $("b-items").children[0], img = picture.all((e) => e.tagName === "IMG")[0], bright = () => +$("b-stage").style["--bright"];
assert.match(img.src, /picture\?t=/);
assert.match($("b-items").textContent, /Light sleep12 min so far118 bpm · 98%quiet/);
assert.equal($("b-alert").hidden, true);
for (let i = 0; i < 16; i++) { img.fire("load"); await pass(5000); }
assert.ok(bright() < 0.3, "it dims when nothing changes");
assert.equal($("b-items").children[0], picture, "the picture is not taken out and put back all the time");
server.answers["/api/camera/level"] = { ...level, cry: 0.9 };
await pass(1000);
assert.ok($("b-alert").visible && /Crying/.test($("b-alert").textContent) && bright() > 0.5, "crying lights it up");
await pass(90_000);
assert.ok(bright() > 0.5, "for as long as it lasts");
server.answers["/api/camera/level"] = level; server.answers["/api/camera"] = camera({ last: { cry: { ts: secs() - 30, value: "80%" } } });
await pass(6000);
assert.match($("b-alert").textContent, /Crying/, "and for two minutes after the server noted it");
delete server.answers["/api/camera"];
await pass(60_000);
assert.ok(/Not live: this picture is/.test(picture.textContent), "a frozen picture says so here too");
stopBedside(); server.asked.length = 0;
await pass(30_000);
assert.deepEqual(server.asked, [], "nothing keeps asking after it is closed");
assert.equal(prefs().look, "Night", "opening it from the camera does not change the look of the Bedside button");

// ---- without a camera ----
server.answers["/api/camera"] = camera({ on: false });
startBedside({ camera: true }); await pass(6000);
assert.deepEqual(shown(), ["level", "since", "vals", "clock"], "no camera: no empty box");
stopBedside();
console.log("ok");
process.exit(0);
