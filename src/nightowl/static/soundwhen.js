import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

const num = (v) => { const i = make("input"); i.type = "number"; i.value = v; i.inputMode = "numeric"; return i; };
const time = (v) => { const i = make("input"); i.type = "time"; i.value = v; return i; };
const check = (label, on) => { const i = make("input"); i.type = "checkbox"; i.checked = on; const l = make("label", "check"); l.append(label, i); return [l, i]; };

const MODES = [["asleep", "After he is asleep"], ["on_foot", "When the sock goes on"], ["at_time", "At a set time"]];
const fmt = (hhmm) => new Date(`2000-01-01T${hhmm}`).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

// Settings, Sound: when the sound starts, and when it stops. Each card saves only its own fields.
export function whenCards(s, reload) {
  const save = (body, msg) => async () => { try { await api("/api/sound", body()); toast("Saved"); reload(); } catch (e) { msg.textContent = e.message; } };

  // Starts
  const a = make("div", "card"), am = make("p", "sub");
  a.append(make("h2", "", "When it starts"), make("p", "sub", "Pick one way to start. 'When the sock goes on' starts once each time the sock is put on after you save this (a sock already on does not count), then waits the delay you set. The start window keeps a daytime nap from starting it. All of this only decides when the sound begins. Never a replacement for the Owlet app's alarms."));
  let mode = s.start_mode;
  const modes = make("div", "chips"), asleepF = num(s.minutes), delayF = num(s.delay), timeF = time(s.start_time);
  const [winL, win] = check("Only start between these times", s.win_on === "1"), wFrom = time(s.win_from), wTo = time(s.win_to);
  const saveA = make("button", "primary", "Save");
  const fields = make("div", "two"), winRow = make("div", "two");
  const show = () => {
    fields.replaceChildren(...(mode === "asleep" ? [field("Asleep for (min) before it starts", asleepF)] : mode === "on_foot" ? [field("Wait after the sock goes on (min)", delayF)] : [field("Start at", timeF)]));
    winL.hidden = winRow.hidden = mode === "at_time";
  };
  for (const [key, label] of MODES) {
    const c = make("button", "chip" + (key === mode ? " on" : ""), label);
    c.onclick = () => { mode = key; saveA.disabled = false; modes.querySelectorAll(".chip").forEach((x) => x.classList.toggle("on", x === c)); show(); };
    modes.append(c);
  }
  winRow.append(field("From", wFrom), field("To", wTo));
  saveOnChange(saveA, asleepF, delayF, timeF, win, wFrom, wTo);
  saveA.onclick = save(() => ({ start_mode: mode, minutes: +asleepF.value, delay: +delayF.value, start_time: timeF.value, win_on: win.checked, win_from: wFrom.value, win_to: wTo.value }), am);
  show();
  a.append(modes, fields, winL, winRow, saveA, am);
  const startText = s.start_mode === "asleep" ? `after ${s.minutes} min asleep` : s.start_mode === "on_foot" ? `${s.delay ? `${s.delay} min after ` : "when "}the sock goes on` : `at ${fmt(s.start_time)}`;

  // Stops
  const b = make("div", "card"), bm = make("p", "sub");
  b.append(make("h2", "", "When it stops"), make("p", "sub", "It stops at the first of these that applies. The time limit always applies, so the sound can never run forever: for all night, turn on 'at a clock time' and set the limit to 14 hours. A speaker can also be stopped by voice, which leaves it off until the next start."));
  const after = num(s.stop_after), [atL, at] = check("Stop at a clock time", s.stop_at_on === "1"), atF = time(s.stop_at);
  const [chL, ch] = check("Stop when the sock goes back on the charger", s.stop_charger === "1"), [wkL, wk] = check("Stop when he wakes up", s.stop_wake === "1");
  const saveB = make("button", "primary", "Save");
  saveOnChange(saveB, after, at, atF, ch, wk);
  saveB.onclick = save(() => ({ stop_after: +after.value, stop_at_on: at.checked, stop_at: atF.value, stop_charger: ch.checked, stop_wake: wk.checked }), bm);
  const presets = make("div", "chips");
  for (const [label, m] of [["1 hour", 60], ["90 min", 90], ["2 hours", 120], ["4 hours", 240], ["8 hours", 480], ["14 hours", 840]]) {
    const c = make("button", "chip", label); c.onclick = () => { after.value = m; saveB.disabled = false; }; presets.append(c);
  }
  b.append(field("Stop after at most (min, up to 840)", after), presets, atL, field("Clock time", atF), chL, wkL, saveB, bm);
  const limit = s.stop_after < 120 ? `${s.stop_after} min` : `${+(s.stop_after / 60).toFixed(1)} h`;
  const stops = [`${limit} limit`, s.stop_at_on === "1" ? `${fmt(s.stop_at)}` : "", s.stop_charger === "1" ? "charger" : "", s.stop_wake === "1" ? "wakes" : ""].filter(Boolean);
  return [fold(a, startText), fold(b, `stops at ${stops.join(" or ")}`)];
}
