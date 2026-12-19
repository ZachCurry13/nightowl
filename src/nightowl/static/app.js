import { barChart, lineChart, stripChart } from "./charts.js";
import { attachEstimate, nightChart } from "./nightchart.js";
import { marksCard } from "./markscard.js";
import { $, api } from "./api.js";
import { hm, num, skinF, setSkinUnit } from "./format.js";
import { scheduleCard } from "./schedulecard.js";
import { camCard } from "./camcard.js";
import { notesCard, trendNotesCard } from "./notescard.js";
import { gapsText } from "./gapscard.js";
import { soundText } from "./soundtext.js";
import { changesCard } from "./changescard.js";
import { rhythmCard } from "./rhythmcard.js";
import { loadSignal } from "./signal.js";
import { loadDevice, openSection } from "./device.js";
import { startOffline } from "./offline.js";
import { loadReview } from "./review.js";
import { startBedside } from "./bedside.js";
import { openShare } from "./sharesheet.js";
import { refreshLive } from "./live.js";
import "./errors.js";
import { setupNav } from "./nav.js";
import { setupBell } from "./bell.js";
import { watchForUpdates } from "./updatebar.js";
import { watchLocal } from "./localbar.js";
import { announce, openNews } from "./whatsnew.js";
import { openReport } from "./report.js";
import { compareNightCard } from "./comparecard.js";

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

// ---- Night ----
let nightDate = null;
const shift = (iso, days) => { const d = new Date(iso + "T12:00:00"); d.setDate(d.getDate() + days); return d.toLocaleDateString("en-CA"); };

async function showNotes(date) {
  try { const card = await notesCard(date); if (date === nightDate) $("#night-notes").replaceChildren(card); } catch { $("#night-notes").replaceChildren(); }
}

async function showCompare(date) {
  try {
    const card = await compareNightCard(date, (await api("/api/compare/settings")).ai);
    if (date === nightDate) $("#night-compare").replaceChildren(...(card ? [card] : []));
  } catch { $("#night-compare").replaceChildren(); }
}

const SOUND_NAMES = { white: "white noise", pink: "pink noise", brown: "brown noise", fan: "fan", ocean: "ocean", rain: "rain", heartbeat: "heartbeat", custom: "your file" };

async function loadNight(date) {
  const data = attachEstimate(await api("/api/night" + (date ? `?date=${date}` : "")));
  nightDate = data.date;
  $("#date").value = nightDate;
  $("#next").disabled = nightDate >= new Date().toLocaleDateString("en-CA");
  $("#night-range").textContent = "A night runs from noon to noon. Tap the chart to read a moment.";
  nightChart($("#chart-night"), data);
  $("#night-gaps").textContent = gapsText(data.gaps);
  $("#night-sound").textContent = soundText(data.sound, data.room, SOUND_NAMES);
  nightExtras(data);
  $("#night-sheet").replaceChildren();
  showCompare(nightDate);
  showNotes(nightDate);
  const sum = $("#night-summary"), m = data.summary;
  sum.replaceChildren();
  tile(sum, "Time asleep", hm(m.asleep_min));
  tile(sum, "Average heart rate", num(m.avg_hr), "bpm", "heart");
  tile(sum, "Average oxygen", num(m.avg_ox), "%", "oxygen");
  tile(sum, "Lowest oxygen", num(m.min_ox), "%", "oxygen");
  const skins = data.series.map((p) => skinF(p.skin)).filter((v) => v != null);
  if (skins.length) tile(sum, "Skin temperature", `${num(Math.min(...skins), 1)}–${num(Math.max(...skins), 1)}`, "°F");
  tile(sum, "Readings", String(m.readings));
}

const POS_COLORS = { back: "--sleep-light", side: "--sleep-deep", tummy: "--warning", off: "--sleep-awake", unsure: "--sleep-awake" };
function nightExtras(data) {
  const s = data.series;
  lineChart($("#chart-move"), s.map((p) => ({ t: p.t, v: p.movement })), "--movement", (v) => v.toFixed(0));
  lineChart($("#chart-skin"), s.map((p) => ({ t: p.t, v: skinF(p.skin) })), "--line-skin", (v) => v.toFixed(1), "°F");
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
  $("#trend-empty").hidden = used > 0;
  const sum = $("#trend-summary");
  sum.replaceChildren();
  rhythmCard().then((c) => $("#trend-rhythm").replaceChildren(c)).catch(() => $("#trend-rhythm").replaceChildren());
  changesCard().then((c) => $("#trend-changes").replaceChildren(c)).catch(() => $("#trend-changes").replaceChildren());
  trendNotesCard(rows).then((c) => $("#trend-notes").replaceChildren(...(c ? [c] : []))).catch(() => $("#trend-notes").replaceChildren());
  if (!used) { $("#trend-schedule").replaceChildren(); return document.querySelectorAll("#trends svg").forEach((s) => s.replaceChildren()); }
  tile(sum, "Avg time asleep", hm(avg(pick("asleep_min"))), `${used} of ${rows.length} nights had enough data`);
  tile(sum, "Avg heart rate", num(avg(pick("avg_hr"))), "bpm", "heart");
  const st = (key) => avg(rows.map((r, i) => (good[i] && r.stretch ? r.stretch[key] : null)));
  tile(sum, "Avg wakings per night", num(st("wakings"), 1), "of 3 min or more");
  tile(sum, "Avg awake in the night", hm(st("awake_min")));
  tile(sum, "Avg sleeping heart rate", num(avg(pick("sleep_hr"))), "bpm", "heart");
  tile(sum, "Avg oxygen", num(avg(pick("avg_ox"))), "%", "oxygen");
  const open = (i) => { nightDate = rows[i].date; show("night"); };   // tap a bar to open that night
  $("#trend-schedule").replaceChildren(scheduleCard(rows, open));
  barChart($("#chart-asleep"), labels, pick("asleep_min").map((m) => (m == null ? null : m / 60)), "--sleep-light", (v) => `${+v.toFixed(1)}h`, 0, open, "Time asleep");
  barChart($("#chart-stretch"), labels, rows.map((r, i) => (good[i] && r.stretch ? r.stretch.avg_min / 60 : null)), "--sleep-deep", (v) => `${+v.toFixed(1)}h`, 0, open, "Average stretch");
  const hrs = pick("avg_hr").filter((v) => v != null);
  const lo = hrs.length ? Math.max(0, Math.floor((Math.min(...hrs) - 10) / 10) * 10) : 0;
  barChart($("#chart-avghr"), labels, pick("avg_hr"), "--line-heart", (v) => v.toFixed(0), lo, open, "Average heart rate (bpm)");
}

// ---- Tabs and timers ----
const loaders = { live: refreshLive, night: () => loadNight(nightDate), trends: loadTrends, review: loadReview, signal: loadSignal, device: loadDevice };
let tab = "live";
setupBell();
watchForUpdates();
watchLocal();
startOffline();
$("#marks-card").append(marksCard());
$("#cam-card").append(camCard(() => { openSection("Camera"); show("device"); }));
announce(document.querySelector('meta[name="nightowl-version"]')?.content);
document.getElementById("version").onclick = openNews;
document.getElementById("version").onkeydown = (e) => { if (e.key === "Enter") openNews(); };
const show = setupNav(loaders, (name) => { tab = name; });
$("#prev").addEventListener("click", () => loadNight(shift(nightDate, -1)));
$("#next").addEventListener("click", () => loadNight(shift(nightDate, 1)));
$("#date").addEventListener("change", (e) => e.target.value && loadNight(e.target.value));
$("#days").addEventListener("change", loadTrends);
$("#night-share").addEventListener("click", () => openShare($("#night-sheet"), { kind: "night", date: nightDate }, `the night of ${nightDate}`));

// Charts are drawn at the screen width, so redraw when the width changes (a window resize or turning the phone).
// Height-only changes (the phone keyboard opening, the address bar hiding) must not redraw: that rebuilt the page and wiped what was typed.
let resizeTimer, lastWidth = innerWidth;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if (innerWidth === lastWidth) return;
    lastWidth = innerWidth;
    loaders[tab]().catch(() => {});
  }, 250);
});

$("#bedside-on").addEventListener("click", startBedside);
for (const id of ["#report-btn", "#report-top"]) $(id).addEventListener("click", () => { document.querySelector("#more").hidden = true; openReport(tab); });
fillLegend();
api("/api/skin").then((s) => setSkinUnit(s.unit)).catch(() => {});
document.querySelectorAll(".skel").forEach((e) => e.classList.add("loading"));
refreshLive();
setInterval(() => { if (tab === "live" && !document.hidden) refreshLive(); }, 30000);
document.addEventListener("visibilitychange", () => { if (!document.hidden && tab === "live") refreshLive(); });   // coming back to the app: do not wait for the next 30 s tick
