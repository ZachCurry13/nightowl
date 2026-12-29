// Moving and zooming the full-screen picture, against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import "./fake_page.mjs";

const load = (f) => import(new URL(f, `file://${process.env.UI}/`));
const { cleanView, coverZoom, panZoom, place } = await load("pan.js"), { loadFull, viewFor } = await load("camfullprefs.js");
const W = 400, H = 800, RATIO = 16 / 9, near = (a, b, why) => assert.ok(Math.abs(a - b) < 0.5, `${why}: ${a} is not ${b}`);
const whole = { z: 1, x: 0.5, y: 0.5 };

// ---- where the picture goes ----
const p = place(W, H, RATIO, whole);
assert.deepEqual([p.width, p.height, p.left, p.top], [400, 225, 0, 287.5], "all of it, in the middle of a phone held upright");
const c = place(W, H, RATIO, { ...whole, z: coverZoom(W, H, RATIO) });
near(c.height, H, "filling the screen"); assert.ok(c.width > W);
assert.deepEqual([cleanView(null), cleanView({ z: "x" }), cleanView({ z: 99, x: -4, y: NaN })], [null, null, { z: 8, x: 0, y: 0.5 }], "a damaged copy cannot lose the picture");

// ---- fingers ----
const stage = document.createElement("div"), pic = document.createElement("div");
stage.width = W; stage.height = H;
let saved = null, taps = 0, under = 0;
const v = panZoom(stage, pic, { view: whole, ratio: () => RATIO, inset: () => under, changed: (n) => { saved = n; }, tapped: () => { taps++; } });
const finger = (what, x, y, ms, id = 1) => stage["onpointer" + what]({ pointerId: id, clientX: x, clientY: y, timeStamp: ms });
const spot = (view, at) => { const q = place(W, H, RATIO, view); return [q.left + at.x * q.width, q.top + at.y * q.height]; };   // where a point of the picture is on the screen

finger("down", 200, 300, 0); finger("move", 200, 304, 20); finger("up", 200, 304, 60);
assert.deepEqual([taps, saved], [1, null], "a tap moves nothing");
finger("down", 200, 300, 1000);
for (let i = 1; i <= 10; i++) finger("move", 200 + 5 * i, 300 + 10 * i, 1000 + 20 * i);
finger("up", 250, 400, 1300);
near(spot(saved, whole)[1], 400 + 100, "the picture follows the finger down (it could only be moved sideways before)");
near(spot(saved, whole)[0], 200 + 50, "and sideways too, although all of it was showing");
finger("down", 200, 300, 1400); finger("move", 200, 780, 1500); finger("up", 200, 780, 1600);
near(spot(saved, { x: 0.5, y: 0 })[1], 400, "it stops with its edge in the middle, so it can never get lost");

v.set(whole);
const baby = { x: 0.8, y: 0.7 }, [bx, by] = spot(whole, baby);
finger("down", bx - 20, by, 2000, 1); finger("down", bx + 20, by, 2010, 2);
for (let i = 1; i <= 10; i++) { finger("move", bx - 20 - 4 * i, by, 2010 + 20 * i, 1); finger("move", bx + 20 + 4 * i, by, 2015 + 20 * i, 2); }
finger("up", bx - 60, by, 2300, 1); finger("up", bx + 60, by, 2310, 2);
near(saved.z * 100, 300, "two fingers three times as far apart: three times as big");
near(spot(saved, baby)[0], bx, "what was between the fingers stays between them"); near(spot(saved, baby)[1], by, "both ways");

v.set(whole);
finger("down", bx, by, 5000); finger("up", bx, by, 5050); finger("down", bx, by, 5150); finger("up", bx, by, 5200);
near(spot(saved, baby)[0], W / 2, "a double tap brings that spot to the middle"); near(spot(saved, baby)[1], H / 2, "both ways");
near(saved.z * 10, coverZoom(W, H, RATIO) * 10, "big enough to fill the screen");

under = 100;   // a panel covers the bottom of the screen
v.set(whole);
finger("down", 200, 350, 9000); finger("up", 200, 350, 9050); finger("down", 200, 350, 9150); finger("up", 200, 350, 9200);
const q = place(W, H - under, RATIO, saved);
near(q.top + q.height / 2, 350, "with a panel the middle is the middle of what is above it");
assert.ok(q.top <= 0.5 && q.top + q.height >= H - 0.5, "and the picture still reaches down behind the panel");
finger("down", 200, 300, 9900); finger("move", 260, 300, 9950); finger("cancel", 260, 300, 9960);
assert.ok(v.key("+") && v.key("ArrowLeft") && !v.key("x"), "the keyboard can do it too");

// ---- the first time, before it was ever moved ----
localStorage.setItem("nightowl-cam-view", JSON.stringify({ z: 2, x: 0, y: 1 }));
assert.deepEqual(viewFor(loadFull(), W, H, RATIO, "tall"), { z: 2, x: 0.25, y: 0.75 }, "it starts with the zoom and place chosen on Live");
localStorage.setItem("nightowl-fullscreen", JSON.stringify({ fit: "fill" }));
assert.equal(viewFor(loadFull(), W, H, RATIO, "tall").z, coverZoom(W, H, RATIO), "or fills the screen for someone who had chosen that before");
localStorage.setItem("nightowl-fullscreen", JSON.stringify({ fit: "fill", view: { tall: { z: 3, x: 0.4, y: 0.6 } } }));
assert.deepEqual(viewFor(loadFull(), W, H, RATIO, "tall"), { z: 3, x: 0.4, y: 0.6 }, "once moved, that is where it stays");
assert.equal(viewFor(loadFull(), W, H, RATIO, "wide").z, coverZoom(W, H, RATIO), "held sideways has a place of its own");
console.log("ok");
process.exit(0);
