// Checks the floating window's drawing against a fake canvas (no browser). Prints "ok" or throws.
import assert from "node:assert/strict";
import fs from "node:fs";

// Loaded from its text, so this works on any Node version (a plain .js file is only treated as a module by newer ones).
const src = fs.readFileSync(new URL("../src/nightowl/static/pipdraw.js", import.meta.url), "utf8");
const { H, W, cropRect, paint } = await import("data:text/javascript;base64," + Buffer.from(src).toString("base64"));

// Zoom 1 shows the whole picture; zoom 2 shows half of each side, centered where the view says.
assert.deepEqual(cropRect(1280, 720, { z: 1, x: 0.5, y: 0.5 }), [0, 0, 1280, 720]);
assert.deepEqual(cropRect(1280, 720, { z: 2, x: 0.5, y: 0.5 }), [320, 180, 640, 360]);
assert.deepEqual(cropRect(1280, 720, { z: 2, x: 0, y: 1 }), [0, 360, 640, 360]);          // a corner: never outside the picture
assert.deepEqual(cropRect(1280, 720, { z: 4, x: 1, y: 0 }), [960, 0, 320, 180]);

const calls = [];
const ctx = new Proxy({}, { get: (_, k) => k === "createLinearGradient" ? () => ({ addColorStop() {} }) : (...a) => calls.push([k, ...a]), set: (_, k, v) => { calls.push(["set " + k, v]); return true; } });
const texts = () => calls.filter((c) => c[0] === "fillText").map((c) => c[1]);
const info = { nums: ["118 bpm", "98 %"], right: ["Asleep", "Updated 8 s ago"], bottom: "movement 3:35 PM · 3:36 PM", alert: "", cry: false, stale: false };

paint(ctx, { naturalWidth: 1280, naturalHeight: 720 }, { z: 2, x: 0.5, y: 0.5 }, info);
assert.deepEqual(texts(), ["118 bpm  98 %", "Asleep", "Updated 8 s ago", "movement 3:35 PM · 3:36 PM"]);
assert.deepEqual(calls.find((c) => c[0] === "drawImage").slice(2), [320, 180, 640, 360, 0, 0, W, H]);
assert.ok(!calls.some((c) => c[0] === "strokeRect"), "no red frame without crying");

calls.length = 0;   // no picture yet, an alert and a recent cry
paint(ctx, null, { z: 1, x: 0.5, y: 0.5 }, { ...info, alert: "Low battery", cry: true, stale: true });
assert.ok(!calls.some((c) => c[0] === "drawImage"), "nothing drawn from a missing picture");
assert.ok(texts().includes("Low battery"));
assert.ok(calls.some((c) => c[0] === "strokeRect"), "red frame for crying");
console.log("ok");
