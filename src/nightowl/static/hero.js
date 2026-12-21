// What is going on right now, in plain words. No page access here, so Live, Bedside, the full-screen camera and the floating window all say the same thing, and it can be tested on its own.
import { ago, hm } from "./format.js";

export const ALERTS = {
  low_heart_rate_alert: "Low heart rate", high_heart_rate_alert: "High heart rate",
  low_oxygen_alert: "Low oxygen", high_oxygen_alert: "High oxygen", critical_oxygen_alert: "Critical oxygen",
  low_battery_alert: "Low battery", critical_battery_alert: "Critical battery",
  lost_power_alert: "Lost power", sock_disconnected: "Sock disconnected", sock_off: "Sock off",
};

// [kind, headline, detail]; kind is "good", "bad", "note" (nothing wrong) or "" (nothing known yet).
export function heroState(s) {
  const r = s.latest, fresh = r && s.latest_age <= 180;
  if (s.state === "disabled") return ["bad", "Setup needed", s.detail];
  if (s.state === "login_rejected") return ["bad", "Owlet refused the sign-in", s.detail];
  if (s.state === "error") return ["bad", "Trouble reaching Owlet", `${s.detail} Trying again soon.`];
  if (s.state === "paused") return ["note", "On the charger", s.detail];
  if (!r) return ["", "Waiting for the first reading", "Nothing has been saved yet."];
  const charging = r.charging > 0; // UNVERIFIED: any non-zero charging value is taken to mean "charging"
  if (!fresh) return charging
    ? ["note", "On the charger", `Last reading ${ago(s.latest_age)}. Readings resume when the sock is worn.`]
    : ["bad", "No recent data", `Last reading ${ago(s.latest_age)}. Sock off, base station unplugged, or out of range.`];
  if (r.hr == null) return charging
    ? ["note", "On the charger", "Readings resume when the sock is worn."]
    : ["note", "Sock not on the foot", "The base station is reporting, but the sock has no reading. It may have come off or lost contact."];
  const name = r.sleep_name, run = s.run || {}, mins = (m) => (m >= 1 ? ` · ${m < 60 ? `${m} min` : hm(m)}` : "");
  const text = name === "awake" ? `Awake${mins(run.minutes)}` : name === "light" || name === "deep" ? `Asleep${mins(run.asleep_minutes)}` : "Sock is on";
  return ["good", text, `Updated ${ago(s.latest_age)}`];
}

// What needs attention right now, or "".
export function alertText(s) {
  const [cls, text] = heroState(s);
  if (cls !== "good") return text;
  const active = s.latest && s.latest.alerts ? s.latest.alerts.split(",").map((a) => ALERTS[a] || a) : [];
  return active.join(", ");
}

// The sock's numbers as they are now. The server says how old the reading was when it answered (at, in ms); the time since then is added here,
// so numbers that stopped arriving never look current.
export const aged = (s, at, now = Date.now()) => (s && s.latest_age != null ? { ...s, latest_age: s.latest_age + Math.max(0, Math.round((now - at) / 1000)) } : s);
