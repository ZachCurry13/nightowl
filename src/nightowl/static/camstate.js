// What the camera screens say (the Live card, Full screen and the floating window), worked out in one place and without page access, so it can be tested on its own.
import { aged, alertText, heroState } from "./hero.js";
import { ago, num } from "./format.js";

const NAMES = { motion: "movement", sound: "loud sound", cry: "crying", pose: "position" };
export const OLD_S = 20;    // a picture older than this says so, because a frozen picture must never look live
const LOST_S = 40;          // seconds without an answer before "can't reach NightOwl"
const STALE_S = 30;         // the server stops calling a picture current after this (camwatch.py)

// The camera's latest notes, newest first, such as "crying 3:12 AM". The server only sends the last 12 hours, so a clock time says enough. clock takes seconds.
export const camNotes = (cam, clock, at = " ") => Object.entries((cam && cam.last) || {}).filter(([k, v]) => v && NAMES[k]).sort((a, b) => b[1].ts - a[1].ts)
  .map(([k, v]) => `${NAMES[k]}${at}${clock(v.ts)}${k === "pose" ? `: ${v.value}` : ""}`);

const span = (s) => (s < 90 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${Math.round(s / 3600)} h`);

// { text, dim }: what to say over the picture ("" while it is live) and whether to dim it.
// feed: cam (the server's latest answer), at (when it came), loaded (when a picture last arrived), since (when this screen opened); times in ms, 0 for never.
export function pictureState({ cam, at, loaded, since }, now = Date.now()) {
  if (cam && cam.reason) return { dim: true, text: cam.reason === "paused" ? "Camera paused" : "Camera paused while the sock charges" };
  const quiet = (now - (at || since)) / 1000, why = quiet > LOST_S ? "can't reach NightOwl" : cam && cam.error ? cam.error.replace(/^No picture: /, "") : "";
  if (!loaded) return (now - since) / 1000 < OLD_S && !why ? { dim: false, text: "" } : { dim: true, text: `No picture${why ? `: ${why}` : " yet"}` };
  const said = !cam ? 0 : cam.picture_age != null ? cam.picture_age + quiet : loaded >= at ? 0 : STALE_S;   // no current picture when it answered: one that came after that is new
  const age = Math.max((now - loaded) / 1000, said);
  return age <= OLD_S ? { dim: false, text: "" } : { dim: true, text: `Not live: this picture is ${span(age)} old${why ? ` (${why})` : ""}` };
}

// The sock's numbers and state for a small overlay. items: what the person chose to see (camfullprefs.js); at: when the status came, in ms.
export function vitals(status, at, items, now = Date.now()) {
  const s = aged(status, at, now);
  if (!s) return { nums: [], state: "", age: "", right: [], alert: "", stale: true };
  const r = s.latest, [cls, text, detail] = heroState(s), noReading = !r || r.hr == null, nums = [];
  const alert = !items.alert ? "" : (now - at) / 1000 > LOST_S ? "Can't reach NightOwl" : cls === "good" || cls === "bad" ? alertText(s) : "";   // "on the charger" is not an alert
  if (items.hr && !noReading) nums.push([num(r.hr), "bpm"]);
  if (items.ox && r && r.ox != null) nums.push([num(r.ox), "%"]);
  const line = alert && alert === text ? detail : text;   // never say the same thing twice (as an alert and as text)
  const state = items.sleep || noReading ? line : "", age = s.latest_age != null && (noReading || items.updated) ? `${noReading ? "Last reading" : "Updated"} ${ago(s.latest_age)}` : "";
  return { nums, state, age, right: [state, age].filter(Boolean), alert, stale: !r || !(s.latest_age <= 180) };
}
