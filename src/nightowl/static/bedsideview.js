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
function text(id, s) {
  const r = s.latest, fresh = r && s.latest_age <= 180 && r.hr != null, run = s.run || {}, level = levelOf(s);
  if (id === "clock") return new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  if (id === "level") return fresh ? LEVEL[level] || "Sock is on" : heroState(s)[1];
  if (!fresh) return null;
  if (id === "since") return run.minutes >= 1 ? `${mins(run.minutes)} so far` : null;
  if (id === "vals") return `${num(r.hr)} bpm · ${num(r.ox)}%`;
  if (id === "awake") return level === "awake" ? "Awake now" : s.since_awake_min == null ? "Not awake since the sock went on" : `Last awake ${mins(s.since_awake_min)} ago`;
  if (id === "mon") return s.monitoring_min == null ? null : `On ${mins(s.monitoring_min)} · ${s.wakings} waking${s.wakings === 1 ? "" : "s"}`;
  if (id === "skin") return s.skin && s.skin.now_f != null ? `Skin ${num(s.skin.now_f, 1)}°F${s.skin.note ? ` · ${s.skin.note}` : ""}` : null;
  return null;
}

// Draw the chosen items in the chosen order. peek: when the look is "peek", only the sleep level shows unless someone just tapped.
export function draw(box, lookNow, s, peeking) {
  box.replaceChildren();
  const level = levelOf(s);
  for (const it of lookNow.items) {
    if (!it.on || (lookNow.peek && !peeking && it.id !== "level")) continue;
    const t = text(it.id, s);
    if (t == null) continue;
    const e = make("div", `b-item s${it.size}`, t);
    if (it.id === "level") e.style.setProperty("--shade", SHADE[level] ?? 1);
    box.append(e);
  }
}
