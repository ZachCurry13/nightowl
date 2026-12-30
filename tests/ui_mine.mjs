// The choices that follow a person from phone to phone (mine.js), against the pretend page (fake_page.mjs). UI is a folder with a copy of the page's scripts. Prints "ok" or throws.
import assert from "node:assert/strict";
import { pass, server } from "./fake_page.mjs";

const VIEW = "nightowl-cam-view", COLORS = "nightowl-theme", phones = { hers: {}, his: {} };
let visit = 0, heard = 0;
addEventListener("nightowl-mine", () => heard++);
// Open the page on a phone: its own storage, and a fresh copy of the module as after a reload.
async function open(phone) {
  localStorage.m = phones[phone];
  const m = await import(new URL(`mine.js?${++visit}`, `file://${process.env.UI}/`));
  heard = 0; m.watchMine(); await pass(100);
  return m;
}
// The server: what each person chose.
const kept = { 0: {}, 3: {}, 4: {} };
let who = 3, ownerKeeps = false;
const keeps = () => who !== 0 || ownerKeeps;
const up = () => {
  server.answers["/api/me"] = () => ({ id: who, name: "x", owner: who === 0, keep: keeps(), choices: keeps() ? kept[who] : {} });
  server.answers["/api/me/choices"] = ({ key, value }) => { assert.ok(keeps(), "nothing is sent for a sign-in that does not keep choices"); kept[who][key] = value; return { ok: true }; };
  server.answers["/api/me/keep"] = ({ on }) => { ownerKeeps = on; return { keep: on }; };
};
up();

// ---- the first sign-in keeps the look this phone already had ----
phones.hers[VIEW] = "hers";
let page = await open("hers");
assert.deepEqual(kept[3], { [VIEW]: "hers" });
assert.equal(phones.hers[VIEW], "hers");

// ---- a second phone takes it over, and tells the open screens ----
phones.his[VIEW] = "older"; phones.his["nightowl-local"] = "stays here";
page = await open("his");
assert.equal(phones.his[VIEW], "hers");
assert.equal(heard, 1);
assert.deepEqual(Object.keys(kept[3]), [VIEW], "what belongs to the phone is not sent");

// ---- a change goes out a moment later, once ----
for (const v of ["a", "b", "c"]) { page.keep(VIEW, v); await pass(200); }
server.asked.length = 0;
await pass(3000);
assert.deepEqual([kept[3][VIEW], server.asked], ["c", ["/api/me/choices"]]);
page.keep(VIEW, "c"); await pass(3000);
assert.equal(server.asked.length, 1, "the same choice again is no change");

// ---- a change without a connection is not lost, and an older one on the server does not undo it ----
server.answers = {};
page.keep(VIEW, "offline"); await pass(5000);
page = await open("his");
assert.equal(phones.his[VIEW], "offline");
up();
page = await open("his");
assert.deepEqual([kept[3][VIEW], phones.his[VIEW], heard], ["offline", "offline", 0]);

// ---- colors back to the default is a choice too ----
page.keep(COLORS, "day"); await pass(3000);
page.keep(COLORS, ""); await pass(3000);
page = await open("hers");
assert.deepEqual([phones.hers[COLORS], phones.hers[VIEW]], ["", "offline"]);

// ---- someone else signs in on the same phone: their look, and nothing of the first person's overwritten ----
who = 4; kept[4] = { [VIEW]: "sams" };
page = await open("hers");
assert.deepEqual([phones.hers[VIEW], kept[3][VIEW], kept[4][VIEW]], ["sams", "offline", "sams"]);

// ---- the account from the settings file: nothing is kept until it is switched on, and then from this phone ----
who = 0; phones.shared = { [VIEW]: "mine" };
page = await open("shared");
page.keep(VIEW, "still only here"); await pass(3000);
assert.deepEqual(kept[0], {});
await page.keepWithSignIn(true);
assert.deepEqual(kept[0], { [VIEW]: "still only here" });
console.log("ok");
process.exit(0);
