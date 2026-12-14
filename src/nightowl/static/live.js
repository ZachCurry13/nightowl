import { $, api, make } from "./api.js";
import { ago, num } from "./format.js";
import { nightChart } from "./charts.js";
import { saved } from "./store.js";

const ALERTS = {
  low_heart_rate_alert: "Low heart rate", high_heart_rate_alert: "High heart rate",
  low_oxygen_alert: "Low oxygen", high_oxygen_alert: "High oxygen", critical_oxygen_alert: "Critical oxygen",
  low_battery_alert: "Low battery", critical_battery_alert: "Critical battery",
  lost_power_alert: "Lost power", sock_disconnected: "Sock disconnected", sock_off: "Sock off",
};

// The one plain-English line at the top: what is going on right now.
export function heroState(s) {
  const r = s.latest, fresh = r && s.latest_age <= 180;
  if (s.state === "disabled") return ["bad", "Setup needed", s.detail];
  if (s.state === "login_rejected") return ["bad", "Owlet refused the sign-in", s.detail];
  if (s.state === "error") return ["bad", "Trouble reaching Owlet", `${s.detail} Trying again soon.`];
  if (!r) return ["", "Waiting for the first reading", "Nothing has been saved yet."];
  const charging = r.charging > 0; // UNVERIFIED: any non-zero charging value is taken to mean "charging"
  if (!fresh) return charging
    ? ["note", "On the charger", `Last reading ${ago(s.latest_age)}. Readings resume when the sock is worn.`]
    : ["bad", "No recent data", `Last reading ${ago(s.latest_age)}. Sock off, base station unplugged, or out of range.`];
  if (r.hr == null) return charging
    ? ["note", "On the charger", "Readings resume when the sock is worn."]
    : ["note", "Sock not reading", "The sock may be off, or out of range of the base station."];
  const name = r.sleep_name;
  const text = name === "awake" ? "Awake" : name === "light" || name === "deep" ? "Asleep" : "Sock is on";
  return ["good", text, `Updated ${ago(s.latest_age)}`];
}

function setBig(id, value, unit) {
  const e = $(id);
  e.classList.remove("loading");
  e.textContent = value;
  if (unit && value !== "—") { const u = make("small", "", unit); e.appendChild(u); }
}

export function renderStatus(s, band, extra = "") {
  const r = s.latest, [cls, text, detail] = heroState(s);
  $("#h-state").parentElement.className = "card hero " + cls;
  $("#h-text").textContent = text;
  $("#h-detail").textContent = detail + (s.backfill ? ` · ${s.backfill}` : "") + (extra ? ` · ${extra}` : "");
  const note = $("#history-note");
  if (note) note.hidden = !s.has_history;
  setBig("#t-hr", r ? num(r.hr) : "—", "bpm");
  setBig("#t-ox", r ? num(r.ox) : "—", "%");
  // The sock reports whole degrees, assumed Celsius (the library accepts 1 to 60); shown in Fahrenheit.
  $("#t-skin").textContent = r && r.skin != null ? `${num((r.skin * 9) / 5 + 32, 1)}°F` : "—";
  $("#s-hr").textContent = r && r.hr == null ? "no reading" : band ? `usual ${Math.round(band.lo)}–${Math.round(band.hi)}` : "";
  $("#s-ox").textContent = r && r.ox10 != null ? `10-min avg ${num(r.ox10)}` : "";
  const sn = r && r.sleep_name && r.sleep_name !== "unknown" ? r.sleep_name : null;
  $("#t-sleep").textContent = sn ? sn[0].toUpperCase() + sn.slice(1) : "—";
  $("#s-sleep").textContent = r && r.sleep != null ? `state ${r.sleep}` : "";
  $("#t-bat").textContent = r && r.battery != null ? `${num(r.battery)}%` : "—";
  $("#s-bat").textContent = r ? (r.charging > 0 ? "charging" : "not charging") : "";

  const box = $("#alerts");
  box.replaceChildren();
  const active = r && r.alerts ? r.alerts.split(",") : [];
  for (const a of active) box.appendChild(make("span", "pill warn", ALERTS[a] || a));
  if (!active.length) { const p = make("span", "pill ok"); p.append(make("b", "", "✓ "), r ? "No active alerts" : "Waiting for a reading"); box.appendChild(p); }
}

const bandNow = (night) => (night.band || []).find((b) => b.t0 <= Date.now() / 1000 && Date.now() / 1000 < b.t1);

// Show the copy saved on this phone, with its age, while fresh data loads (or when the server cannot be reached).
function paintSaved(entry, offline) {
  const age = Math.round((Date.now() - entry.t) / 1000), { status, night } = entry.v;
  renderStatus({ ...status, latest_age: status.latest_age == null ? null : status.latest_age + age }, bandNow(night),
    `saved copy from ${ago(age)}${offline ? ", can't reach NightOwl" : ", refreshing"}`);
  nightChart($("#chart-live"), night);
}

let first = true;
export async function refreshLive() {
  if (first) { first = false; const e = saved.get("live"); if (e) paintSaved(e, false); }
  try {
    const [s, night] = await Promise.all([api("/api/status"), api("/api/night")]);
    document.getElementById("version").textContent = s.version ? `NightOwl ${s.version}` : "";
    renderStatus(s, bandNow(night));
    nightChart($("#chart-live"), night);
    saved.set("live", { status: s, night });
  } catch (e) {
    if (e.message === "signed out") return;
    const entry = saved.get("live");
    if (entry) return paintSaved(entry, true);
    $("#h-state").parentElement.className = "card hero bad";
    $("#h-text").textContent = "Can't reach NightOwl";
    $("#h-detail").textContent = "Check that the server is running. Trying again soon.";
  }
}
