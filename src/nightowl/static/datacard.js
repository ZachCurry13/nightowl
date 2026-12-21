import { api, make } from "./api.js";
import { setSkinUnit } from "./format.js";

const UNIT_WORDS = { celsius: "whole degrees Celsius", celsius_tenths: "tenths of a degree Celsius", fahrenheit: "whole degrees Fahrenheit", fahrenheit_tenths: "tenths of a degree Fahrenheit" };

// Settings, Data and Device: take your data out, bring a CSV in, and check the skin-temperature unit against a thermometer.
export function dataCard() {
  const card = make("div", "card"), msg = make("p", "sub");
  card.append(make("h2", "", "Your data"),
    make("p", "sub", "The readings file opens in a spreadsheet. The backup is the whole database (readings, notes, settings, and the hashes of share links and keys), so keep it private. To restore a backup, stop the app and replace nightowl.db in the data folder."));
  const csv = make("a", "chip", "Download readings (CSV)"), bak = make("a", "chip", "Download full backup");
  csv.href = "/api/export/readings.csv"; bak.href = "/api/export/backup.db";
  const file = make("input"); file.type = "file"; file.accept = ".csv"; file.setAttribute("aria-label", "Readings file to add");
  const add = make("button", "chip", "Add readings from a CSV");
  add.onclick = async () => {
    if (!file.files[0]) { msg.textContent = "Choose a file first."; return; }
    const r = await fetch("/api/import/readings", { method: "POST", headers: { "X-NightOwl": "1" }, body: file.files[0] });
    msg.textContent = r.ok ? (({ read, added }) => `Read ${read} readings, added ${added} new ones. Existing times were left alone.`)(await r.json()) : await r.text();
  };
  const row = make("div", "chips"); row.append(csv, bak);
  card.append(row, file, add, msg);
  return card;
}

export async function skinCard(reload) {
  const s = await api("/api/skin"), card = make("div", "card"), msg = make("p", "sub"), out = make("div", "chips");
  card.append(make("h2", "", "Skin temperature check"),
    make("p", "sub", `Shown as ${UNIT_WORDS[s.unit]}${s.confirmed ? " (confirmed by you)" : " (assumed, not yet checked)"}. With the sock on, enter what a thermometer reads in °F and the app tells you which unit matches.`));
  const t = make("input"); t.type = "number"; t.step = "0.1"; t.placeholder = "Thermometer, °F"; t.setAttribute("aria-label", "Thermometer reading in Fahrenheit");
  const go = make("button", "chip", "Compare");
  go.onclick = async () => {
    out.replaceChildren(); msg.textContent = "";
    try {
      const r = await api("/api/skin", { fahrenheit: +t.value });
      if (!r.matches.length) { msg.textContent = `The sock's number is ${r.raw}. No unit turns that into ${t.value}°F within 3 degrees, so the number may not be skin temperature. Nothing was changed.`; return; }
      msg.textContent = `The sock's number is ${r.raw}. These units match your thermometer; pick one to use:`;
      for (const u of r.matches) { const b = make("button", "chip", UNIT_WORDS[u]); b.onclick = async () => { const saved = await api("/api/skin", { unit: u }); setSkinUnit(saved.unit); reload(); }; out.append(b); }
    } catch (e) { msg.textContent = e.message; }
  };
  card.append(t, go, msg, out);
  return card;
}
