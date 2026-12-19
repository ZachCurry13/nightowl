import { $, api, make } from "./api.js";
import { ago, hm, num, skinF } from "./format.js";
import { lineChart } from "./charts.js";
import { attachEstimate, nightChart } from "./nightchart.js";
import { cyclesText } from "./cycles.js";
import { saved } from "./store.js";

export const ALERTS = {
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
  if (s.state === "paused") return ["note", "On the charger", s.detail];
  if (!r) return ["", "Waiting for the first reading", "Nothing has been saved yet."];
  const charging = r.charging > 0; // UNVERIFIED: any non-zero charging value is taken to mean "charging"
  if (!fresh) return charging
    ? ["note", "On the charger", `Last reading ${ago(s.latest_age)}. Readings resume when the sock is worn.`]
    : ["bad", "No recent data", `Last reading ${ago(s.latest_age)}. Sock off, base station unplugged, or out of range.`];
  if (r.hr == null) return charging
    ? ["note", "On the charger", "Readings resume when the sock is worn."]
    : ["note", "Sock not on his foot", "The base station is reporting, but the sock is not reading him. It may have come off or lost contact."];
  const name = r.sleep_name, run = s.run || {}, mins = (m) => (m >= 1 ? ` · ${m < 60 ? `${m} min` : hm(m)}` : "");
  const text = name === "awake" ? `Awake${mins(run.minutes)}` : name === "light" || name === "deep" ? `Asleep${mins(run.asleep_minutes)}` : "Sock is on";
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
  $("#live").classList.toggle("stale", !!r && !(s.latest_age <= 180));   // old numbers are dimmed so they are not mistaken for now
  $("#h-state").parentElement.className = "card hero " + cls;
  $("#h-text").textContent = text;
  $("#h-detail").textContent = detail + (s.backfill ? ` · ${s.backfill}` : "") + (extra ? ` · ${extra}` : "");
  const note = $("#history-note");
  if (note) note.hidden = !s.has_history;
  setBig("#t-hr", r ? num(r.hr) : "—", "bpm");
  setBig("#t-ox", r ? num(r.ox) : "—", "%");
  $("#t-skin").textContent = r && r.skin != null ? `${num(skinF(r.skin), 1)}°F` : "—";
  $("#s-skin").textContent = (s.skin && s.skin.note) || s.room || "";
  $("#s-hr").textContent = r && r.hr == null ? "no reading" : hrNote(s, band);
  rangeBar(r, band);
  $("#s-ox").textContent = r && r.ox10 != null ? `10-min avg ${num(r.ox10)}` : "";
  const sn = r && r.sleep_name && r.sleep_name !== "unknown" ? r.sleep_name : null;
  $("#t-sleep").textContent = sn ? (sn === "awake" ? "Awake" : `${sn[0].toUpperCase()}${sn.slice(1)} sleep`) : "—";
  const e = s.estimate, sockAsleep = sn && sn !== "awake", differs = e && e.state && sn && (e.state === "asleep") !== sockAsleep;
  $("#s-sleep").textContent = [sn && s.run && s.run.minutes >= 1 ? `${s.run.minutes} min so far` : "", differs ? `NightOwl thinks ${e.state}${e.minutes >= 1 ? ` ${e.minutes} min` : ""}` : ""].filter(Boolean).join(" · ");
  $("#t-bat").textContent = r && r.battery != null ? `${num(r.battery)}%` : "—";
  $("#s-bat").textContent = r ? (r.charging > 0 ? "on the charger" : "off the charger") : "";
  extras(s);

  const box = $("#alerts");
  box.replaceChildren();
  const active = r && r.alerts ? r.alerts.split(",") : [];
  for (const a of active) box.appendChild(make("span", "pill warn", ALERTS[a] || a));
  $("#alerts-card").hidden = !active.length;   // nothing wrong: just one quiet line
  $("#alert-line").textContent = active.length ? "" : r ? "✓ No active alerts. NightOwl does not replace the Owlet app's alarms." : "Waiting for a reading.";
}

// Where the heart rate sits against his usual asleep range for this hour. Information only, not an alarm; hidden while awake, when that range says nothing.
function rangeBar(r, band) {
  const bar = $("#hr-range"), show = !!(band && r && r.hr != null && r.sleep_name !== "awake");
  bar.hidden = !show;
  if (!show) return;
  const pad = (band.hi - band.lo) * 0.8 || 10, lo = band.lo - pad, span = band.hi - band.lo + 2 * pad, at = (v) => `${Math.max(0, Math.min(100, ((v - lo) / span) * 100)).toFixed(1)}%`;
  Object.assign(bar.firstElementChild.style, { left: at(band.lo), width: `${(((band.hi - band.lo) / span) * 100).toFixed(1)}%` });
  bar.lastElementChild.style.left = at(r.hr);
}

// "in his usual range" and the like, from the usual asleep range for this hour; the 10-minute average goes first.
function hrNote(s, band) {
  const r = s.latest, avg = s.hr10 != null ? `10-min avg ${s.hr10}` : "";
  if (!band || r.hr == null) return avg;
  const range = `${Math.round(band.lo)}–${Math.round(band.hi)}`;
  if (r.sleep_name === "awake") return [avg, `his usual asleep range is ${range}`].filter(Boolean).join(" · ");   // an asleep range says nothing about an awake heart rate
  const where = r.hr > band.hi ? "above his usual" : r.hr < band.lo ? "below his usual" : "in his usual range";
  return [avg, `${where} (${range} asleep)`].filter(Boolean).join(" · ");
}

const minText = (m) => (m == null ? "—" : m < 60 ? `${m} min` : hm(m));
function extras(s) {
  $("#t-mon").textContent = minText(s.monitoring_min);
  $("#t-wake").textContent = s.wakings == null ? "—" : String(s.wakings);
  $("#s-wake").textContent = s.wakings == null ? "" : `waking${s.wakings === 1 ? "" : "s"} of 3 min or more`;
}

// A small line of the last half hour of heart rate on the tile.
function spark(series) {
  const svg = $("#hr-spark"), last = series.at(-1);
  svg.replaceChildren();
  const pts = last ? series.filter((p) => p.t >= last.t - 1800 && p.hr != null) : [];
  if (pts.length < 3) return;
  const lo = Math.min(...pts.map((p) => p.hr)), span = Math.max(...pts.map((p) => p.hr)) - lo || 1, W = 100, H = 28;
  const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  line.setAttribute("points", pts.map((p, i) => `${(W * i / (pts.length - 1)).toFixed(1)},${(H - 2 - ((H - 4) * (p.hr - lo)) / span).toFixed(1)}`).join(" "));
  for (const [k, v] of Object.entries({ fill: "none", stroke: "var(--line-heart)", "stroke-width": 2, "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke" })) line.setAttribute(k, v);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("preserveAspectRatio", "none"); svg.append(line);
}

// Draw Tonight from when the sock went on, not the whole noon-to-noon night, so the chart is not squeezed into one corner.
function drawTonight(s, night) {
  const from = s.monitor_start ? s.monitor_start - 300 : null, series = from ? night.series.filter((p) => p.t >= from) : night.series;
  nightChart($("#chart-live"), { ...night, series });
  spark(night.series);
  $("#cycles").textContent = cyclesText(series, night.sleep_names);
  const r = s.latest, now = r && r.skin != null ? `${num(skinF(r.skin), 1)}°F` : "";
  $("#s-room").textContent = [now, s.room].filter(Boolean).join(" · ") || "°F";
  skinPoints = series.map((p) => ({ t: p.t, v: skinF(p.skin) }));
  if ($("#skin-card").open) drawSkin();   // a chart drawn while folded has no width, so it is drawn when opened
  compare(s, night);
}

let skinPoints = [];
const drawSkin = () => lineChart($("#chart-skin-live"), skinPoints, "--line-skin", (v) => v.toFixed(1), "°F");
$("#skin-card").addEventListener("toggle", () => { if ($("#skin-card").open) drawSkin(); });

// Tonight beside last night, so "is this a good night?" needs no maths.
function compare(s, night) {
  const l = s.last_night, sum = night.summary || {}, longest = sum.stretch && sum.stretch.longest_min, lastLong = l && l.stretch && l.stretch.longest_min;
  const set = (id, v, last) => { $(`#c-${id}`).textContent = v; $(`#c-${id}2`).textContent = last ? `last night ${last}` : ""; };
  set("asleep", sum.asleep_min ? hm(sum.asleep_min) : "—", l && hm(l.asleep_min));
  set("wake", s.wakings == null ? "—" : String(s.wakings), l && String(l.wakings));
  set("long", longest ? hm(longest) : "—", lastLong && hm(lastLong));
}

const bandNow = (night) => (night.band || []).find((b) => b.t0 <= Date.now() / 1000 && Date.now() / 1000 < b.t1);

// Show the copy saved on this phone, with its age, while fresh data loads (or when the server cannot be reached).
function paintSaved(entry, offline) {
  const age = Math.round((Date.now() - entry.t) / 1000), { status, night } = entry.v;
  const aged = { ...status, latest_age: status.latest_age == null ? null : status.latest_age + age };
  paint(aged, bandNow(night), `saved copy from ${ago(age)}${offline ? ", can't reach NightOwl" : ", refreshing"}`);
  drawTonight(status, night);
}

// The "updated X ago" text keeps counting between refreshes, so a number that stopped updating is not mistaken for a current one.
let current = null;
function paint(s, band, extra = "") {
  renderStatus(s, band, extra);
  current = s.latest_age == null ? null : { s, band, extra, at: Date.now() };
}
setInterval(() => {
  if (!current || document.hidden) return;
  const { s, band, extra, at } = current;
  renderStatus({ ...s, latest_age: s.latest_age + Math.round((Date.now() - at) / 1000) }, band, extra);
}, 10000);

$("#refresh").addEventListener("click", async (e) => {
  const b = e.currentTarget; b.disabled = true; b.textContent = "Refreshing…";
  await refreshLive();
  b.disabled = false; b.textContent = "↻ Refresh";
});

let first = true;
export async function refreshLive() {
  if (first) { first = false; const e = saved.get("live"); if (e) paintSaved(e, false); }
  try {
    const [s, rawNight] = await Promise.all([api("/api/status"), api("/api/night")]), night = attachEstimate(rawNight);
    document.getElementById("version").textContent = s.version ? `NightOwl ${s.version} · What's new` : "";
    paint(s, bandNow(night));
    drawTonight(s, night);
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
