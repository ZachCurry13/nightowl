// Settings, Camera, Position check: installing and choosing a model, comparing models on one picture, and teaching the sock's codes (cammodels.js, campicturecheck.js, camteach.js),
// against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass, server } from "./fake_page.mjs";

const load = (f) => import(new URL(f, `file://${process.env.UI}/`)), secs = () => Math.floor(Date.now() / 1000);
const { modelList } = await load("cammodels.js"), { pictureCheck } = await load("campicturecheck.js"), { teachCards } = await load("camteach.js");
const toggle = (label) => { const e = document.createElement("div"); e.textContent = label; return e; };
const saved = [], set = (o) => saved.push(o);
globalThis.confirm = (q) => { globalThis.asked = q; return globalThis.yes; };

// ---- models: nothing works yet, so the one that is installed is the one to use ----
const models = (o = {}, there = []) => ({ server: true, reachable: true, model: "moondream", works: false, date: "2026-12-28", pull: {},
  models: [["moondream", "Moondream", 1.7], ["gemma3:4b", "Gemma 3 4B", 3.4]].map(([name, label, size_gb]) => ({ name, label, size_gb, installed: there.includes(name) })), ...o });
server.answers["/api/camera/models"] = models();
const list = modelList({ ai: true }, set); document.body.append(list);
await pass(10);
assert.match(list.textContent, /^The check cannot work: the chosen model \(Moondream\) is not on your AI server/, "said at once, not after the next check");
const posts = [];
server.answers["/api/ai/install"] = (b) => { posts.push(["install", b]); return {}; };
server.answers["/api/camera/settings"] = (b) => { posts.push(["settings", b]); return {}; };
const install = (label) => list.all((e) => e.classList.contains("test-row") && e.textContent.startsWith(label))[0].button("Install");
globalThis.yes = false; install("Gemma").onclick(); await pass(10);
assert.deepEqual(posts, [], "a download is only started after a yes");
assert.match(globalThis.asked, /Download Gemma 3 4B\? It is about 3\.4 GB/);
globalThis.yes = true;
server.answers["/api/camera/models"] = models({ model: "gemma3:4b", pull: { model: "gemma3:4b", status: "pulling", total: 3 * 2 ** 30, completed: 2 ** 30, done: false } });
install("Gemma").onclick(); await pass(10);
assert.deepEqual(posts, [["install", { model: "gemma3:4b", confirm: true }], ["settings", { ai_model: "gemma3:4b" }]]);
assert.match(list.textContent, /Downloading gemma3:4b: pulling, 1\.0 of 3\.0 GB/);
assert.doesNotMatch(list.textContent, /cannot work/, "it is on its way");
assert.ok(install("Moondream").disabled, "one download at a time");
server.answers["/api/camera/models"] = models({ model: "gemma3:4b", works: true, pull: { model: "gemma3:4b", status: "done", done: true, error: "" } }, ["gemma3:4b"]);
await pass(2000);
assert.match(list.textContent, /3\.4 GB · already on your AI server✓ In use/, "it notices by itself when the download is done");
assert.doesNotMatch(list.textContent, /cannot work/);
// ---- one works: installing another does not switch to it, and it can be chosen ----
posts.length = 0; install("Moondream").onclick(); await pass(10);
assert.deepEqual(posts, [["install", { model: "moondream", confirm: true }]]);
server.answers["/api/camera/models"] = models({ model: "gemma3:4b", works: true }, ["gemma3:4b", "moondream"]);
const both = modelList({ ai: false }, set); document.body.append(both); await pass(10);
assert.match(both.textContent, /✓ Chosen/, "the check is switched off, so nothing is in use");
both.button("Use").onclick();
assert.deepEqual(saved, [{ ai_model: "moondream" }]);

// ---- every model gets the same picture ----
const checks = [];
server.answers["/api/camera/picturecheck"] = (b) => { checks.push(b); return b.model === "moondream" ? { answers: [["Baby in the crib", "yes"], ["Position", "side"], ["Blanket", "off the baby"]], seconds: 2.1 } : { status_: 400, text_: "The check did not work: the AI server took too long to answer." }; };
const compare = pictureCheck({ look_more: true }, toggle, set); document.body.append(compare);
compare.button("Check this picture now").onclick(); await pass(10); await pass(10); await pass(10);
assert.deepEqual(checks, [{ model: "moondream", same: false }, { model: "gemma3:4b", same: true }]);
assert.match(compare.textContent, /ModelBaby there\?PositionTimeMoondreamyesside2\.1 sBlanket: off the babyGemma 3 4BThe check did not work/);
assert.match(compare.querySelector("img").src, /^\/api\/camera\/tested\?t=/);
assert.equal(compare.button("Check this picture now").disabled, false);

// ---- was the camera right? ----
const state = { feet: [], asked: 0, right: 0, last: { ts: secs() - 60, word: "stomach", answer: null } };
server.answers["/api/camera/positions"] = () => state;
server.answers["/api/camera/answer"] = (b) => { posts.push(b); state.last.answer = b.position; state.asked = state.right = 1; return state; };
const [ask, codes] = teachCards(true); document.body.append(ask, codes); await pass(10);
const choices = () => ask.querySelector(".cam-choice").children.map((b) => b.textContent);
assert.match(ask.textContent, /The camera AI says: on the tummy · 1 min ago|The camera AI says: on the tummy · 60 s ago/);
assert.deepEqual(choices(), ["Yes, on the tummy", "Back", "Left side", "Right side"]);
assert.match(codes.textContent, /Nothing counted yet/);
posts.length = 0; ask.button("Left side").onclick(); await pass(10);
assert.deepEqual(posts, [{ ts: state.last.ts, position: "left side" }]);
assert.match(ask.textContent, /You said: on the left side/);
assert.ok(ask.button("Left side").classList.contains("on") && !ask.button("Yes, on the tummy").classList.contains("on"));
assert.match(codes.textContent, /You looked at 1 of the camera's answers: 1 was right/);
const img = ask.querySelector("img");
await pass(20_000);
assert.equal(ask.querySelector("img"), img, "the picture stays while it is the newest one");
state.last = { ts: secs() - 5, word: "side", answer: null };
await pass(20_000);
assert.match(ask.querySelector("img").src, new RegExp(`looked\\?ts=${state.last.ts}$`));
assert.deepEqual(choices(), ["Back", "Left side", "Right side", "Tummy"], "a side is only half an answer, so there is no Yes");
assert.match(ask.textContent, /Which side\?/);

// ---- what the codes mean; a name is only used after a tap ----
state.feet = [{ foot: "left", nights: 3, codes: [{ code: 4, label: "back", agree: 46, of: 49, own: false, needs: "", used: null }, { code: 9, label: "right side", agree: 6, of: 9, own: false, needs: "needs more", used: null }] }];
await pass(20_000);
assert.match(codes.textContent, /Left foot · 3 nightsCode 4: back46 of 49 checks agree\.Use thisCode 9: right side\?6 of 9 checks agree\. Needs more\.$/);
assert.equal(codes.all((e) => e.textContent === "Use this" && e.tagName === "BUTTON").length, 1);
server.answers["/api/position"] = (b) => { posts.push(b); state.feet[0].codes[0].used = b.label || null; return {}; };
posts.length = 0; codes.button("Use this").onclick(); await pass(10);
assert.deepEqual(posts, [{ code: 4, label: "back", foot: "left" }]);
assert.match(codes.textContent, /✓ In useStop using it/);
codes.button("Stop using it").onclick(); await pass(10);
assert.deepEqual(posts[1], { code: 4, label: "", foot: "left" });
assert.ok(codes.button("Use this"));
state.feet[0].codes[1].used = "right side"; await pass(20_000);
assert.match(codes.textContent, /6 of 9 checks agree\. Not confirmed yet: needs more\.✓ In use/, "a name given by hand is in use, and it says that the camera has not confirmed it");
Object.assign(state.feet[0].codes[1], { label: "side", agree: 27, of: 29, needs: "" }); await pass(20_000);
assert.match(codes.textContent, /Code 9: right side27 of 29 checks agree\.✓ In use/, "the camera only knows \"side\", so it does not offer to replace the exact name");
console.log("ok");
process.exit(0);
