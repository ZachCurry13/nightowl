import { nightChart, barChart, lineChart, stripChart } from "./charts.js";
import { $, api, clockOfNight } from "./api.js";
import { loadSignal } from "./signal.js";
import { loadDevice } from "./device.js";
import { startBedside } from "./bedside.js";
import { loadReview } from "./review.js";
import { openShare } from "./sharesheet.js";

const ALERTS = {
  low_heart_rate_alert: "Low heart rate", high_heart_rate_alert: "High heart rate",
  low_oxygen_alert: "Low oxygen", high_oxygen_alert: "High oxygen", critical_oxygen_alert: "Critical oxygen",
  low_battery_alert: "Low battery", critical_battery_alert: "Critical battery",
  lost_power_alert: "Lost power", sock_disconnected: "Sock disconnected", sock_off: "Sock off",
};

function ago(sec) {
  if (sec < 90) return `${sec} s ago`;
  if (sec < 5400) return `${Math.round(sec / 60)} min ago`;
  return `${Math.round(sec / 3600)} h ago`;
}
const hm = (min) => (min == null ? "—" : `${Math.floor(min / 60)} h ${Math.round(min % 60)} m`);
const num = (v, d = 0) => (v == null ? "—" : Number(v).toFixed(d));

function tile(parent, label, value, sub = "", cls = "") {
  const card = document.createElement("div");
  card.className = "card";
  for (const [c, t] of [["label", label], ["big " + cls, value], ["sub", sub]]) {
    const d = document.createElement("div");
    d.className = c;
    d.textContent = t;
    card.appendChild(d);
  }
  parent.appendChild(card);
}

function fillLegend() {
  const items = [["--line-heart", "Heart rate"], ["--line-oxygen", "Oxygen"], ["--sleep-deep", "Deep"], ["--sleep-light", "Light"], ["--sleep-awake", "Awake"]];
  document.querySelectorAll("[data-legend]").forEach((box) => {
    for (const [v, name] of items) {
      const span = document.createElement("span"), i = document.createElement("i");
      i.style.background = `var(${v})`;
      span.append(i, name);
      box.appendChild(span);
    }
  });
}

// ---- Live ----
function setBig(id, value, unit) {
  const e = $(id);
  e.textContent = value;
  if (unit && value !== "—") { const u = document.createElement("small"); u.textContent = unit; e.appendChild(u); }
}

function renderStatus(s) {
  const pill = $("#pill"), banner = $("#banner"), r = s.latest;
  const fresh = r && s.latest_age <= 180;
  pill.className = "pill " + (fresh ? "ok" : "warn");
  pill.replaceChildren();
  if (!r) pill.textContent = "No readings yet";
  else if (fresh) { const b = document.createElement("b"); b.textContent = "● "; pill.append(b, `Updated ${ago(s.latest_age)}`); }
  else pill.textContent = `No recent data (last ${ago(s.latest_age)})`;
  if (s.backfill) pill.append(` · ${s.backfill}`);
  const note = $("#history-note");
  if (note) note.hidden = !s.has_history;
  const msgs = { stale: "Owlet has no recent reading: sock off, base station unplugged, or sock charging.",
    login_rejected: s.detail, error: s.detail, disabled: s.detail };
  banner.hidden = !msgs[s.state];
  banner.textContent = msgs[s.state] || "";

  setBig("#t-hr", r ? num(r.hr) : "—", "bpm");
  setBig("#t-ox", r ? num(r.ox) : "—", "%");
  // The sock reports whole degrees, assumed Celsius (the library accepts 1 to 60); shown in Fahrenheit.
  setBig("#t-skin", r && r.skin != null ? num((r.skin * 9) / 5 + 32, 1) : "—", "°F");
  $("#s-hr").textContent = r && r.hr == null ? "no reading (sock off or charging)" : "";
  $("#s-ox").textContent = r && r.ox10 != null ? `10-min avg ${num(r.ox10)}` : "";
  $("#t-sleep").textContent = r && r.sleep_name && r.sleep_name !== "unknown" ? r.sleep_name[0].toUpperCase() + r.sleep_name.slice(1) : "—";
  $("#s-sleep").textContent = r && r.sleep != null ? `sleep state ${r.sleep}` : "";
  setBig("#t-bat", r ? num(r.battery) : "—", "%");
  // UNVERIFIED: any non-zero charging value is taken to mean "charging".
  $("#s-bat").textContent = r ? (r.charging > 0 ? "charging" : "not charging") : "";

  const box = $("#alerts");
  box.replaceChildren();
  const active = r && r.alerts ? r.alerts.split(",") : [];
  for (const a of active) { const p = document.createElement("span"); p.className = "pill warn"; p.textContent = ALERTS[a] || a; box.appendChild(p); }
  if (!active.length) { const p = document.createElement("span"); p.className = "pill ok"; const b = document.createElement("b"); b.textContent = "✓ "; p.append(b, r ? "No active alerts" : "Waiting for a reading"); box.appendChild(p); }
}

async function refreshLive() {
  try {
    renderStatus(await api("/api/status"));
    nightChart($("#chart-live"), await api("/api/night"));
  } catch {
    const pill = $("#pill");
    pill.className = "pill warn";
    pill.textContent = "Can't reach NightOwl";
  }
}

// ---- Night ----
let nightDate = null;
const shift = (iso, days) => { const d = new Date(iso + "T12:00:00"); d.setDate(d.getDate() + days); return d.toLocaleDateString("en-CA"); };

async function loadNight(date) {
  const data = await api("/api/night" + (date ? `?date=${date}` : ""));
  nightDate = data.date;
  $("#date").value = nightDate;
  $("#next").disabled = nightDate >= new Date().toLocaleDateString("en-CA");
  $("#night-range").textContent = "A night runs from noon to noon.";
  nightChart($("#chart-night"), data);
  nightExtras(data);
  $("#night-sheet").replaceChildren();
  const sum = $("#night-summary"), m = data.summary;
  sum.replaceChildren();
  tile(sum, "Time asleep", hm(m.asleep_min));
  tile(sum, "Average heart rate", num(m.avg_hr), "bpm", "heart");
  tile(sum, "Average oxygen", num(m.avg_ox), "%", "oxygen");
  tile(sum, "Lowest oxygen", num(m.min_ox), "%", "oxygen");
  tile(sum, "Readings", String(m.readings));
}

const POS_COLORS = { back: "--sleep-light", side: "--sleep-deep", tummy: "--warning", off: "--sleep-awake", unsure: "--sleep-awake" };
function nightExtras(data) {
  const s = data.series;
  lineChart($("#chart-move"), s.map((p) => ({ t: p.t, v: p.movement })), "--movement", (v) => v.toFixed(0));
  lineChart($("#chart-skin"), s.map((p) => ({ t: p.t, v: p.skin == null ? null : (p.skin * 9) / 5 + 32 })), "--line-skin", (v) => v.toFixed(1));
  const labeled = Object.keys(data.bp_labels).length > 0;
  $("#pos-note").textContent = labeled ? "from the labels on the Device page" : "label codes on the Device page to see this";
  stripChart($("#chart-pos"), labeled ? s : [], (p) => POS_COLORS[data.bp_labels[String(p.bp)]]);
}

// ---- Trends ----
async function loadTrends() {
  const rows = await api(`/api/trends?days=${$("#days").value}`);
  const labels = rows.map((r) => new Date(r.date + "T12:00:00").toLocaleDateString([], { month: "short", day: "numeric" }));
  // A night with under an hour of observed readings gives unreliable numbers, so it is left out.
  const MIN_COVERED = 60;
  const good = rows.map((r) => r.covered_min >= MIN_COVERED);
  const pick = (key) => rows.map((r, i) => (good[i] ? r[key] : null));
  const avg = (vals) => { const v = vals.filter((x) => x != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  const used = good.filter(Boolean).length;
  const enough = `${used} of ${rows.length} nights had enough data`;
  const sum = $("#trend-summary");
  sum.replaceChildren();
  tile(sum, "Avg time asleep", hm(avg(pick("asleep_min"))), enough);
  tile(sum, "Avg heart rate", num(avg(pick("avg_hr"))), "bpm", "heart");
  tile(sum, "Avg oxygen", num(avg(pick("avg_ox"))), "%", "oxygen");
  const clock = (key) => pick(key);
  const range = (vals) => { const v = vals.filter((x) => x != null); return v.length ? Math.max(0, Math.floor((Math.min(...v) - 30) / 30) * 30) : 0; };
  for (const [id, key] of [["bed", "bed_min"], ["wake", "wake_min"]]) {
    const vals = clock(key);
    barChart($("#chart-" + id), labels, vals, "--sleep-deep", clockOfNight, range(vals));
  }
  barChart($("#chart-asleep"), labels, pick("asleep_min").map((m) => (m == null ? null : m / 60)), "--sleep-light", (v) => `${+v.toFixed(1)}h`);
  const hrs = pick("avg_hr").filter((v) => v != null);
  const lo = hrs.length ? Math.max(0, Math.floor((Math.min(...hrs) - 10) / 10) * 10) : 0;
  barChart($("#chart-avghr"), labels, pick("avg_hr"), "--line-heart", (v) => v.toFixed(0), lo);
}

// ---- Tabs and timers ----
const loaders = { live: refreshLive, night: () => loadNight(nightDate), trends: loadTrends, review: loadReview, signal: loadSignal, device: loadDevice };
let tab = "live";
function show(name) {
  tab = name;
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
  for (const id of Object.keys(loaders)) $("#" + id).hidden = id !== name;
  loaders[name]().catch(() => {});
}
document.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));
$("#prev").addEventListener("click", () => loadNight(shift(nightDate, -1)));
$("#next").addEventListener("click", () => loadNight(shift(nightDate, 1)));
$("#date").addEventListener("change", (e) => e.target.value && loadNight(e.target.value));
$("#days").addEventListener("change", loadTrends);
$("#night-share").addEventListener("click", () => openShare($("#night-sheet"), { kind: "night", date: nightDate }, `the night of ${nightDate}`));

// Charts are drawn at the screen width, so redraw when the window or phone orientation changes.
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => loaders[tab]().catch(() => {}), 250);
});

$("#bedside-on").addEventListener("click", startBedside);
fillLegend();
refreshLive();
setInterval(() => { if (tab === "live" && !document.hidden) refreshLive(); }, 30000);
