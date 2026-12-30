import { $, api, make, clockTime } from "./api.js";
import { lineChart } from "./charts.js";
import { copyText, reportText } from "./report.js";
import { keysCard } from "./keycard.js";
import { compareSettingsCard } from "./comparecard.js";
import { aiCard } from "./aicard.js";
import { nudgeCard } from "./nudgecard.js";
import { chargerCard } from "./chargercard.js";
import { phoneCard } from "./phonecard.js";
import { homeCard } from "./homecard.js";
import { fold, toast } from "./fold.js";
import { cameraTab } from "./camsettings.js";
import { offlineCard } from "./offlinecard.js";
import { dataCard, skinCard } from "./datacard.js";
import { soundCards } from "./soundcard.js";
import { packCard } from "./packcard.js";
import { whenCards } from "./soundwhen.js";
import { nestCard } from "./nestcard.js";
import { roomCard } from "./roomcard.js";
import { eventsCard } from "./eventscard.js";
import { quietCards } from "./quietcard.js";
import { backupCard } from "./backupcard.js";
import { signinCard } from "./signincard.js";
import { peopleCards } from "./peoplecard.js";
import { postestCard } from "./postestcard.js";

const LABELS = ["back", "side", "left side", "right side", "tummy", "off", "unsure"];
const ago = (s) => (s == null ? "never" : s < 90 ? `${s} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`);

function chartCard(title, sub, points, color, fmt) {
  const card = make("div", "card"), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const head = make("div", "row"); head.append(make("h2", "", title), make("span", "sub", sub));
  card.append(head, svg);
  requestAnimationFrame(() => lineChart(svg, points, color, fmt));
  return card;
}

function positionCard(pos) {
  const card = make("div", "card");
  card.append(make("h2", "", "Body position codes"),
    make("p", "sub", "The sock reports a code called bp, possibly body position. If the baby is always put down on the back, the code seen most in the first 10 minutes of sleep is the best guess for \"back\". Label codes here once you are sure; Live and the Night page then show the position. A camera with the position check on can work this out for you, for each foot: Settings, Camera."));
  if (pos.suggestion != null) card.append(make("p", "", `Best guess for "back": code ${pos.suggestion} (${Math.round(pos.share * 100)}% of first-10-minute readings over ${pos.nights} night${pos.nights === 1 ? "" : "s"}).`));
  else card.append(make("p", "sub", `Not enough yet to guess by itself which code is "back" (${pos.nights} night${pos.nights === 1 ? "" : "s"}, ${pos.samples} readings). Check again after a couple of nights.`));
  for (const code of Object.keys(pos.totals)) {
    const row = make("div", "test-row"), sel = make("select");
    const feet = ["left", "right"].filter((f) => pos.by_foot[f][code] && pos.by_foot[f][code] !== pos.labels[code]).map((f) => ` · ${f} foot: ${pos.by_foot[f][code]}`).join("");
    sel.append(Object.assign(make("option", "", feet ? "by foot" : "not labeled"), { value: "" }));
    for (const l of LABELS) sel.append(Object.assign(make("option", "", l), { value: l }));
    sel.value = pos.labels[code] || "";
    sel.onchange = () => api("/api/position", { code: Number(code), label: sel.value }).then(() => toast("Saved for both feet")).catch((e) => alert(e.message));
    row.append(make("b", "", `Code ${code}`), make("span", "sub", `${pos.totals[code]} readings in 30 days${feet}`), sel);
    card.append(row);
  }
  return card;
}

function reportsCard(reps) {
  const card = make("div", "card");
  card.append(make("h2", "", "Problem reports"),
    make("p", "sub", "A report holds status, counts and recent log lines. No passwords, email or readings. Send one with a note, copy or download it for Claude to read, fix the cause, then clear it. Quick access: More, then Report a problem."));
  const note = make("textarea"); note.placeholder = "What looks wrong? (optional)"; note.rows = 2; note.maxLength = 1000;
  const send = make("button", "primary", "Send report");
  send.onclick = async () => { await api("/api/reports", { note: note.value }); loadDevice(); };
  card.append(note, send);
  for (const r of reps) {
    const row = make("div", "test-row");
    const dl = make("a", "", "Download"); dl.href = `/api/reports/${r.id}`;
    const cp = make("button", "chip", "Copy"), hold = make("textarea", "report-text"); hold.hidden = true; hold.readOnly = true; hold.rows = 5;
    cp.onclick = async () => { cp.textContent = (await copyText(await reportText(r.id), hold)) ? "Copied" : "Copy by hand below"; };
    const clr = make("button", "chip", "Clear"); clr.onclick = async () => { await api(`/api/reports/${r.id}/clear`, {}); loadDevice(); };
    row.append(make("b", "", `#${r.id} ${r.kind}${r.count > 1 ? ` ×${r.count}` : ""}`),
      make("span", "sub", `${new Date(r.ts * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}${r.note ? " · " + r.note : ""}`), cp, dl, clr);
    card.append(row, hold);
  }
  return card;
}

let section = localStorage.getItem("nightowl-settings-section") || "Device";
export function openSection(name) { section = name; localStorage.setItem("nightowl-settings-section", name); }

export async function loadDevice() {
  const [dev, st] = await Promise.all([api("/api/device"), api("/api/status")]);
  const cards = [];
  const info = make("div", "card"), d = dev.device;
  info.append(make("h2", "", "Sock and base station"),
    make("p", "sub", d ? `Model ${d.model || "?"} · firmware ${d.firmware || "?"} · generation ${d.generation ?? "?"}` : "Not connected yet."),
    make("p", "sub", `Last reading ${ago(dev.latest_age)} · app status: ${st.state}`));
  const logs = await api("/api/logs?n=100"), box = make("details", "card");
  box.append(make("summary", "", `Recent log (${logs.length} lines)`));
  box.append(make("pre", "log", logs.map((l) => `${clockTime(l.ts)} ${l.level} ${l.msg}`).join("\n") || "Nothing logged yet."));
  const [pos, nud, reps, skin, push, snd, evs, bak, ses, ppl, me] = await Promise.all([api("/api/position"), api("/api/nudges"), api("/api/reports"), skinCard(loadDevice), api("/api/push/state").catch(() => ({ phones: 0 })),
    api("/api/sound"), api("/api/events"), api("/api/autobackup"), api("/api/session"), api("/api/people"), api("/api/me")]);
  const cam = cameraTab(await api("/api/camera"), loadDevice, push.phones > 0 || nud.url_set);
  const groups = {
    Device: [info, chargerCard(await api("/api/charger"), loadDevice), chartCard("Battery", "last 48 hours, %", dev.battery.map((p) => ({ t: p.t, v: p.v })), "--good", (v) => v.toFixed(0)),
      chartCard("Signal strength", "last 48 hours; scale unverified", dev.signal.map((p) => ({ t: p.t, v: p.v })), "--line-oxygen", (v) => v.toFixed(0)), fold(positionCard(pos), `${Object.keys(pos.totals).filter((c) => pos.by_foot.left[c] || pos.by_foot.right[c]).length} of ${Object.keys(pos.totals).length} codes labeled`), fold(postestCard(), "Guided moves, fast polling"), fold(skin, "Check the unit with a thermometer"), box],
    Alerts: [await phoneCard(loadDevice), nudgeCard(nud, loadDevice), roomCard(await api("/api/room"), nud, loadDevice), nestCard(await api("/api/nest"), loadDevice), ...quietCards(nud, loadDevice), eventsCard(evs, loadDevice)],
    Sound: ((a, b, c) => [a, ...whenCards(snd, loadDevice), b, c, packCard(snd, loadDevice)])(...soundCards(snd, loadDevice)),
    Camera: cam.cards,
    Insights: [compareSettingsCard(await api("/api/compare/settings"), loadDevice), fold(aiCard(loadDevice), "Optional")],
    Data: [backupCard(bak, loadDevice), fold(dataCard(), "Export, import, backup")],
    Access: [...peopleCards(ppl, me, loadDevice), signinCard(ses, me, loadDevice), fold(reportsCard(reps), reps.length ? `${reps.length} open` : "None open"), keysCard(await api("/api/keys"), loadDevice), homeCard(await api("/api/home"), loadDevice), offlineCard(loadDevice)],
  };
  const dots = { Camera: cam.dot, Device: st.state === "ok" || st.state === "paused" ? "good" : "warn", Sound: snd.on === "1" ? (snd.error ? "warn" : "good") : null, Alerts: nud.on ? (push.phones || nud.url_set ? "good" : "warn") : null, Access: reps.length ? "warn" : null };
  const bar = make("div", "chips tabs-bar");
  for (const name of Object.keys(groups)) {
    const b = make("button", "chip" + (name === section ? " on" : ""), name);
    if (dots[name]) b.append(make("i", "dot" + (dots[name] === "warn" ? " warn" : "")));
    b.onclick = () => { section = name; localStorage.setItem("nightowl-settings-section", name); loadDevice(); }; bar.append(b);
  }
  $("#device").replaceChildren(bar, ...groups[section]);
}
