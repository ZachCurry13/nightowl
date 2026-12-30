// Live video and sound straight from the server at home (camlive.js, stream.js, camsound.js), against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass, server } from "./fake_page.mjs";

const media = [];
globalThis.MediaSource = class {
  static isTypeSupported(t) { return /^video\/mp4; codecs="avc1\.[0-9a-f]{6}"$|^audio\/mpeg$/.test(t); }
  constructor() { this.got = 0; media.push(this); }
  addEventListener(_, fn) { queueMicrotask(fn); }
  addSourceBuffer(type) { this.type = type; return { updating: false, appendBuffer: (b) => { this.got += b.length; }, remove() {} }; }
};
URL.createObjectURL = (o) => (o instanceof MediaSource ? "blob:stream" : "blob:picture"); URL.revokeObjectURL = () => {};
// A stream the test feeds by hand.
const streams = [];
const stream = () => {
  const waiting = [], s = { open: true, cancel() { s.open = false; }, send: (bytes) => waiting.shift()?.({ done: false, value: bytes }), close: () => waiting.shift()?.({ done: true }),
    getReader: () => ({ read: () => new Promise((r) => waiting.push(r)), cancel: async () => { s.open = false; } }) };
  streams.push(s);
  return s;
};
const H264 = new TextEncoder().encode("....ftyp....moov....avcC\u0001d\u0000\u001f...."), H265 = new TextEncoder().encode("....ftyp....moov....hvcC....moof....");
const load = (f) => import(new URL(f, `file://${process.env.UI}/`)), secs = () => Date.now() / 1000;
const { camCard } = await load("camcard.js"), { openFull } = await load("camfull.js"), home = await load("home.js");
const camera = (o = {}) => ({ on: true, reason: "", error: "", meter: false, rtsp: true, live: true, picture_age: null, trouble: [], last: { motion: null, sound: null, pose: null, cry: null }, ...o });
const bedside = document.createElement("div"); bedside.setAttribute("id", "bedside"); bedside.hidden = true;
const card = camCard(() => {}); document.body.append(card, bedside);
const picture = () => card.querySelector("img"), video = (where = document.body) => where.querySelector("video.cam-live"), label = () => card.querySelector(".cam-old");
const asked = (what) => server.asked.filter((p) => p === `/api/camera/${what}`).length;
let shot = ""; const newPicture = () => { const was = shot; shot = picture().src; return was !== shot; };   // whether a still picture was asked for since the last time
const plays = async (seconds) => { for (let i = 0; i < seconds * 2; i++) { const v = video(); v.currentTime = (v.currentTime || 0) + 0.5; v.buffered = { length: 1, start: () => 0, end: () => v.currentTime + 0.1 }; v.fire("timeupdate"); streams.at(-1).send(new Uint8Array(9)); await pass(500); } };
const another = async () => { const n = streams.length; for (let i = 0; i < 200 && streams.length === n; i++) await pass(500); assert.ok(streams.length > n, "it is tried again"); };
server.answers["/api/camera"] = camera(); server.answers["/api/camera/live"] = stream; server.answers["/api/status"] = { state: "ok", latest: null };

// ---- the video starts over the picture, and only shows once it really plays ----
await pass(6000);
picture().fire("load");
assert.equal(asked("live"), 1);
streams[0].send(H264); await pass(100);
assert.equal(media[0].type, 'video/mp4; codecs="avc1.64001f"', "read from the camera's own stream");
assert.ok(video(card) && !video().classList.contains("on") && video().muted, "it lies ready, unseen");
await plays(1);
assert.ok(video().classList.contains("on"));
server.asked.length = 0; newPicture();
await plays(30);
assert.equal(label().textContent, "Live");
assert.equal(newPicture(), false, "no still pictures while it plays: that is two streams for nothing");
assert.equal(asked("live"), 0);

// ---- full screen takes over the same video and gives it back ----
const v = video();
openFull(); await plays(6);
const full = document.querySelector(".cf");
assert.equal(video(full), v);
assert.equal(asked("live"), 0, "without asking the camera for a second one");
assert.match(full.textContent, /Live video/);
label().textContent = "old words"; full.button("Exit").onclick();
assert.equal(label().textContent, "Live", "the card is right the moment it is seen again");
await plays(6);
assert.equal(video(card), v);
assert.deepEqual([asked("live"), newPicture()], [0, false]);

// ---- it freezes: a new picture at once, and the last frame stays until that is there ----
await pass(5500);
assert.ok(!streams[0].open, "the stuck stream is let go");
assert.equal(newPicture(), true);
assert.equal(video(card), v);
assert.equal(label().visible, false, "a few seconds old is not worth a warning");
picture().fire("load");
assert.equal(video(card), null);
await pass(10_000);
assert.equal(asked("live"), 1, "and it is tried again");
streams[1].send(H264); await plays(2);
assert.ok(video(card).classList.contains("on"));

// ---- no video and no pictures either: it says how old the last frame is ----
delete server.answers["/api/camera"]; delete server.answers["/api/camera/live"];
await pass(60_000);
assert.match(label().textContent, /^Not live: this picture is .* old/);
server.answers["/api/camera"] = camera({ live: false });

// ---- away from home the server says there is no live video ----
await pass(6000); picture().fire("load"); await pass(1000);
server.asked.length = 0; server.answers["/api/camera/live"] = stream;
await pass(60_000);
assert.equal(asked("live"), 0);
assert.equal(newPicture(), true);

// ---- back home; then the Night screen covers the card: nobody sees the video, so it ends ----
server.answers["/api/camera"] = camera();
await pass(6000); streams.at(-1).send(H264); await plays(2);
assert.ok(video(card) && streams.at(-1).open);
bedside.hidden = false; await plays(15);
assert.ok(!streams.at(-1).open);
bedside.hidden = true;

// ---- the page is put away ----
await pass(8000); streams.at(-1).send(H264); await plays(2);
assert.ok(streams.at(-1).open);
document.hidden = true; await pass(1500);
assert.ok(!streams.at(-1).open, "no video while the phone is in a pocket");
document.hidden = false;

// ---- a connection that is too slow for the video ----
await another(); streams.at(-1).send(H264); await plays(10);
assert.ok(video(card).classList.contains("on"));
for (let i = 0; i < 12; i++) { video(card)?.fire("timeupdate"); if (video(card)) video(card).currentTime += 0.5; streams.at(-1).send(new Uint8Array(9)); await pass(1000); }
assert.ok(!streams.at(-1).open, "video that falls behind must not pass for live");

// ---- a camera that sends another kind of video ----
picture().fire("load"); await another(); streams.at(-1).send(H265); await pass(1000);
await pass(5000);
assert.match(card.textContent, /Live video does not play here/);
assert.equal(video(card), null);
picture().fire("load"); newPicture(); await pass(5000);
assert.equal(newPicture(), true, "the pictures go on");
server.answers["/api/camera"] = camera({ live: false }); await pass(6000);

// ---- Listen, straight from the server ----
const HOME = "http://192.168.1.20:8099";
server.answers["/api/home/pass"] = { url: HOME, nonce: "n", proof: "p", token: "t", ends: secs() + 9999, reads: ["/api/camera/sound"] };
server.answers[`${HOME}/api/home/hello`] = { proof: "p" }; server.answers[`${HOME}/api/camera/sound`] = stream;
assert.equal(await home.tryHome(), true);
const before = media.length;
card.button("Listen").onclick(); await pass(100);
streams.at(-1).send(new Uint8Array(800)); await pass(100);
assert.deepEqual([media.length, media.at(-1).type, media.at(-1).got, sounds[0].src], [before + 1, "audio/mpeg", 800, "blob:stream"]);
sounds[0].onplaying();
const heard = streams.at(-1);
await pass(11_000);
assert.ok(!heard.open, "ten seconds of nothing: that is not a quiet room");
await pass(600);
assert.ok(streams.at(-1) !== heard && streams.at(-1).open && card.button("Stop listening"), "so it connects again");
card.button("Stop listening").onclick(); await pass(100);
assert.ok(!streams.at(-1).open);
// away from home: as before
server.answers[`${HOME}/api/camera/sound`] = undefined;
card.button("Listen").onclick(); await pass(100);
assert.match(sounds.at(-1).src, /^\/api\/camera\/sound\?t=/);
console.log("ok");
process.exit(0);
