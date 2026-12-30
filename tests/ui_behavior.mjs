// Runs the real camera screens against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass, server } from "./fake_page.mjs";

const load = (f) => import(new URL(f, `file://${process.env.UI}/`));
const { camCard } = await load("camcard.js"), { faceEl, meterBar, show } = await load("metercard.js"), { pictureState, vitals, camNotes } = await load("camstate.js");
const { pipInfo } = await load("campip.js"), { openFull } = await load("camfull.js"), { loadFull } = await load("camfullprefs.js"), { aged, heroState } = await load("hero.js");
const secs = () => Math.floor(Date.now() / 1000), text = (e) => e.textContent;

// ---- the crying face and the lights ----
const face = faceEl("cam-face"), meter = meterBar(), quiet = { on: true, db: -60, cry_on: true, cry: 0.01, cry_age: 2, threshold: 50 };
assert.equal(face.visible, false, "a new face is hidden");
show(meter, face, quiet);
assert.equal(face.visible, false, "no crying: no face (it used to show all the time)");
assert.equal(meter.el.all((e) => e.className === "l1").length, 1, "a quiet room is one green light");
show(meter, face, { ...quiet, cry: 0.9 });
assert.equal(face.visible, true, "crying: face");
show(meter, face, { ...quiet, cry: 0.9, cry_age: 40 });
assert.equal(face.visible, false, "crying a while ago: no face");
show(meter, face, { ...quiet, db: null, error: "The camera sent no sound." });
assert.deepEqual([meter.el.all((e) => /^l\d/.test(e.className)).length, text(meter.el)], [0, "The camera sent no sound."], "no sound is said in words, not just dark lights");

// ---- how old a picture is ----
const at = (o) => pictureState({ cam: { picture_age: 3, error: "", reason: "" }, at: 100_000, loaded: 100_000, since: 0, ...o }, 105_000);
assert.equal(at({}).text, "");
assert.equal(at({ cam: { picture_age: null, error: "" }, loaded: 101_000 }).text, "", "the first picture after a quiet spell is new, although there was none when the server answered");
assert.match(at({ cam: { picture_age: 25, error: "" } }).text, /^Not live: this picture is 30 s old$/);
assert.match(at({ cam: { picture_age: null, error: "No picture: the camera did not answer" }, loaded: 90_000 }).text, /30 s old \(the camera did not answer\)/);
assert.match(at({ at: 40_000, loaded: 40_000 }).text, /68 s old \(can't reach NightOwl\)/, "nothing arrives any more: it counts on by itself");
assert.equal(at({ cam: { reason: "paused" } }).text, "Camera paused");

// ---- the sock's numbers over a picture ----
const status = { state: "ok", latest: { hr: 118, ox: 98, charging: 0, sleep_name: "light", alerts: "" }, latest_age: 8, run: { asleep_minutes: 90 } }, all = loadFull().items, none = Object.fromEntries(Object.keys(all).map((k) => [k, false]));
assert.deepEqual(vitals(status, 1000, all, 1000).right, ["Asleep · 1 h 30 m", "Updated 8 s ago"]);
assert.deepEqual(vitals(status, 1000, all, 31_000).right[1], "Updated 38 s ago", "the age keeps counting between answers (it used to stand still)");
assert.equal(vitals(status, 1000, all, 61_000).alert, "Can't reach NightOwl");
assert.equal(vitals(status, 1000, all, 301_000).stale, true);
assert.equal(vitals({ ...status, latest: { ...status.latest, hr: null, charging: 1 } }, 1000, all, 1000).alert, "", "being on the charger is not an alert");
assert.equal(heroState(aged(status, 0, 400_000))[1], "No recent data");
const cam = { last: { motion: { ts: 100, value: "9" }, cry: { ts: 300, value: "80%" }, pose: { ts: 200, value: "back" }, sound: null } }, clock = (t) => `t${t}`;
assert.deepEqual(camNotes(cam, clock), ["crying t300", "position t200: back", "movement t100"], "newest first, so the latest is never the part that is cut off");
const pip = (items) => pipInfo({ cam, picture: { text: "" }, status, statusAt: 1000, level: null, items, colors: [] }, 1000);
assert.deepEqual([pip(none).nums, pip(none).right, pip(none).bottom, pip(none).alert], [[], [], "", ""], "the floating window follows the choices for Full screen");
assert.deepEqual(pip({ ...none, ox: true }).nums, ["98 %"]);

// ---- settings: long help is one sentence and "More" ----
const { cryCard } = await load("camcry.js"), { fold } = await load("fold.js"), { make } = await load("api.js");
const boxed = (title, ...nodes) => { const c = make("div", "card"); c.append(make("h2", "", title), ...nodes); return c; };
for (const phone of [true, false]) {   // without a phone set up, a warning comes first
  const c = fold(cryCard({ cry_ok: true, cry: true, cry_push: true, cry_thr: 30 }, () => make("div"), () => {}, boxed, phone)), more = c.button("More"), help = more?.parentElement;
  assert.match(help ? text(help) : text(c), /^30 is a good start[^.]*\. More$/, `short at first (phone set up: ${phone})`);
  more.onclick();
  assert.match(text(help), /hides crying/, "all of it after More");
}

// ---- the Night tiles ----
const { nightTiles } = await load("nightcards.js"), tiles = make("div"), long = { avg_min: 105, count: 3, longest_min: 180, longest: [1_800_000_000, 1_800_010_800], wakings: 1, breaks: 1, awake_min: 45 };
const figures = (stretch) => { nightTiles(tiles, { series: [], summary: { asleep_min: 315, readings: 1, stretch } }); return tiles.children.map(text); };
const has = (list, want) => assert.ok(list.some((t) => want.test(t)), `${want} in: ${list.join(" | ")}`);
has(figures(long), /^Longest stretch3 h 00 m\d+:\d\d.* to \d+:\d\d/);
has(figures(long), /^Wakings13 min or more, plus 1 gap with no sleep reading$/);
has(figures({ ...long, longest: undefined, breaks: undefined }), /^Longest stretch3 h 00 m$/);   // a night saved on the phone by an older version
has(figures(long), /^Awake in the night0 h 45 mbetween bedtime and wake, gaps included$/);   // nobody knows whether the baby was awake then
has(figures({ ...long, breaks: 0 }), /^Wakings13 min or more$/);

// ---- the Live card ----
const camera = (o = {}) => ({ on: true, reason: "", error: "", meter: false, rtsp: true, picture_age: 2, trouble: [], last: { motion: null, sound: null, pose: null, cry: null }, ...o });
const card = camCard(() => {});
document.body.append(card);
await pass(100);
assert.match(text(card), /not available right now/);
server.answers["/api/camera"] = camera();
await pass(5000);
assert.ok(card.button("Listen"), "the card comes back by itself once the server answers (it used to stay stuck)");

const picture = () => card.all((e) => e.tagName === "IMG")[0], img = picture();
assert.match(img.src, /picture\?t=/);
img.fire("load");
card.button("Listen").onclick();
assert.equal(sounds.length, 1);
const listening = sounds[0];
listening.onplaying();
server.answers["/api/camera"] = camera({ last: { motion: { ts: secs(), value: "9" }, sound: null, pose: null, cry: { ts: secs() + 1, value: "81%" } } });
await pass(5000);
assert.match(text(card), /Latest: crying at .*; movement at /, "a crying note shows at once");
assert.equal(picture(), img, "a new note does not rebuild the picture");
assert.ok(listening.playing && card.button("Stop listening"), "a new note does not stop the sound (it used to, every time)");

server.answers["/api/camera"] = camera({ trouble: ["The position check did not work: the AI server took too long to answer."] });
await pass(5000);
assert.equal(picture(), img, "a problem with an extra does not take the picture away");
assert.match(text(card), /took too long/);

const label = () => card.querySelector(".cam-old");
img.fire("load");
await pass(5000);
assert.equal(label().visible, false);
delete server.answers["/api/camera"];   // the connection to NightOwl is gone
await pass(60_000);
assert.ok(label().visible && /Not live: this picture is .* old \(can't reach NightOwl\)/.test(text(label())) && img.parentElement.style.opacity < 1, "a frozen picture says so");
server.answers["/api/camera"] = camera();
await pass(5000); img.fire("load"); await pass(5000);
assert.equal(label().visible, false, "and is live again by itself");

// ---- listening ----
listening.onended();   // the server's half-hour limit, or a hiccup
await pass(600);
assert.ok(listening.playing && card.button("Stop listening"), "it carries on by itself");
for (let i = 0; i < 5; i++) { listening.onerror(); await pass(3000); }
const bar = document.body.all((e) => /not listening any more/.test(text(e)) && e.classList.contains("update-bar"))[0];
assert.ok(bar && globalThis.beeps >= 3 && card.button("Listen"), "when it cannot, it beeps and says so");
bar.button("Listen again").onclick();
assert.ok(card.button("Stop listening"));

server.answers["/api/camera"] = camera({ reason: "paused" });
await pass(5000);
assert.ok(card.button("Turn camera on") && !sounds.at(-1).playing, "paused: no picture and no sound");
server.answers["/api/camera"] = camera({ error: "No picture: wrong username or password" });
server.asked.length = 0;
await pass(5000);
assert.match(text(card), /wrong username or password/);
assert.ok(server.asked.includes("/api/camera/picture"), "a camera with a problem is asked again");

// ---- full screen ----
server.answers["/api/camera"] = camera({ meter: true, last: { motion: null, sound: null, pose: null, cry: { ts: secs(), value: "70%" } } });
server.answers["/api/status"] = status;
server.answers["/api/camera/level"] = { ...quiet };
openFull();
await pass(1000);
const full = document.body.all((e) => e.classList.contains("cf"))[0], big = full.all((e) => e.tagName === "IMG")[0];
big.fire("load"); await pass(5000);
assert.match(text(full), /118 bpm98 %Asleep 1 h 30 m.*quiet/, "numbers, state and the sound in one panel");
assert.equal(full.querySelector(".cf-face").visible, false, "no crying face while it is quiet");
assert.equal(full.querySelector(".cf-old").visible, false);
full.button("Hide numbers").onclick();
delete server.answers["/api/camera"]; delete server.answers["/api/status"];
await pass(60_000);
assert.ok(full.querySelector(".cf-old").visible, "a frozen picture says so, even with the numbers switched off");
assert.ok(full.querySelector(".cf-alert").visible && /Can't reach NightOwl/.test(text(full)), "and so does an alert (it used to go away with the numbers)");
assert.equal(full.querySelector(".cf-panel").visible, false);
full.button("Show numbers").onclick();
assert.ok(full.querySelector(".cf-panel").visible);
full.button("Exit").onclick();
assert.equal(document.body.all((e) => e.classList.contains("cf")).length, 0);
server.asked.length = 0;
await pass(20_000);
assert.ok(!server.asked.includes("/api/status"), "nothing of it keeps asking after it is closed");
console.log("ok");
process.exit(0);
