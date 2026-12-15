import { make } from "./api.js";
import { hm, num } from "./format.js";
import { ALERTS, heroState } from "./live.js";

const mins = (m) => (m < 60 ? `${m} min` : hm(m));
const LEVEL = { deep: "Deep sleep", light: "Light sleep", awake: "Awake" };
const SHADE = { deep: 0.7, light: 0.88, awake: 1 };   // the level word is a little dimmer in deeper sleep

// What needs attention right now, in plain words, or "". Shown big and bright; everything else can dim.
export function alertText(s) {
  const [cls, text] = heroState(s);
  if (cls !== "good") return text;
  const active = s.latest && s.latest.alerts ? s.latest.alerts.split(",").map((a) => ALERTS[a] || a) : [];
  return active.join(", ");
}

export const levelOf = (s) => (s.latest && s.latest_age <= 180 && s.latest.hr != null ? s.latest.sleep_name || "" : "");

// The text of one item, or null when there is nothing to say.
function text(id, s, look) {
  const r = s.latest, fresh = r && s.latest_age <= 180 && r.hr != null, run = s.run || {}, level = levelOf(s);
  if (id === "clock") {
    const t = new Date().toLocaleTimeString([], { hour: look.h24 ? "2-digit" : "numeric", minute: "2-digit", hour12: !look.h24 });
    return look.h24 || look.ampm ? t : t.replace(/\s?[AP]M/i, "");
  }
  if (id === "level") return fresh ? LEVEL[level] || "Sock is on" : heroState(s)[1];
  if (!fresh) return null;
  if (id === "since") return run.minutes >= 1 ? `${mins(run.minutes)} so far` : null;
  if (id === "vals") return `${num(r.hr)} bpm · ${num(r.ox)}%`;
  if (id === "awake") return level === "awake" ? "Awake now" : s.since_awake_min == null ? "No waking since the sock went on" : `Last awake ${mins(s.since_awake_min)} ago`;
  if (id === "mon") return s.monitoring_min == null ? null : `On ${mins(s.monitoring_min)} · ${s.wakings} waking${s.wakings === 1 ? "" : "s"}`;
  if (id === "skin") return s.skin && s.skin.now_f != null ? `Skin ${num(s.skin.now_f, 1)}°F${s.skin.note ? ` · ${s.skin.note}` : ""}` : null;
  return null;
}

// Draw the chosen items in the chosen order. Elements are reused, so a change of level fades (CSS transition) instead of flashing.
// peek: in the quiet screen only the sleep level (and the clock, if chosen) show until someone taps.
export function draw(box, look, s, peeking) {
  const level = levelOf(s), old = new Map([...box.children].map((e) => [e.dataset.id, e])), shown = [];
  for (const it of look.items) {
    if (!it.on || (look.peek && !peeking && it.id !== "level" && !(it.id === "clock" && look.peekClock))) continue;
    const t = text(it.id, s, look);
    if (t == null) continue;
    const e = old.get(it.id) || make("div", "", "");
    old.delete(it.id);
    e.dataset.id = it.id; e.textContent = t;
    const colored = look.stateColor && LEVEL[level] && (it.id === "level" || it.id === "since");
    e.className = `b-item s${it.size}` + (colored ? ` st-${level}` : "") + (it.id === "clock" && look.clockDim ? " b-dimclock" : "")
      + (it.id === "skin" && s.skin && s.skin.delta_f >= 3 ? " b-warn" : "");   // 3 °F matches the skin alert limit in liveinfo.py
    e.style.setProperty("--shade", look.stateColor ? 1 : SHADE[level] ?? 1);
    shown.push(e);
  }
  box.replaceChildren(...shown);
}
