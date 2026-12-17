import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

const MODES = [["normal", "Keep checking as usual"], ["slow", "Check every 5 minutes"], ["pause", "Stop until a set time"]];
const when = (s) => new Date(s * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const length = (a, b) => { const m = Math.round((b - a) / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; };

// Settings, Device: what to do while the sock charges, and when Owlet stopped sending readings.
export function chargerCard(s, reload) {
  const card = make("div", "card"), mode = make("select"), from = make("input"), until = make("input");
  for (const [v, text] of MODES) { const o = make("option", "", text); o.value = v; mode.append(o); }
  mode.value = s.mode;
  from.type = until.type = "time"; from.value = s.from; until.value = s.until;
  const two = make("div", "two"), msg = make("p", "sub"), save = make("button", "primary", "Save"), help = make("p", "sub");
  two.append(field("Stop if charging after", from), field("Check again at", until));
  const show = () => {
    two.hidden = mode.value !== "pause";
    help.textContent = { normal: "NightOwl asks Owlet at its usual rate, charging or not.",
      slow: "While the sock charges, NightOwl asks every 5 minutes. It can take about 5 minutes to notice the sock is back on.",
      pause: "If the sock is on the charger between these times, NightOwl asks nothing until the second time, then every 5 minutes. A sock put back on during the pause is not recorded and gets no alerts." }[mode.value];
  };
  mode.addEventListener("change", show);
  show();
  saveOnChange(save, mode, from, until);
  save.onclick = async () => {
    try { await api("/api/charger", { mode: mode.value, from: from.value, until: until.value }); toast("Saved"); reload(); }
    catch (e) { msg.textContent = e.message; }
  };
  card.append(make("h2", "", "While the sock is charging"), field("Choose", mode), help, two, save, msg, make("h3", "", "Times readings stopped"));
  if (!s.stalls.length) card.append(make("p", "sub", "None recorded yet."));
  for (const x of s.stalls) {
    const row = make("div", "test-row");
    row.append(make("span", "", when(x.start)), make("span", "sub", x.end ? `for ${length(x.start, x.end)}` : "still going"), make("span", "sub", x.charging ? "charging" : "not charging"));
    card.append(row);
  }
  return fold(card, MODES.find(([v]) => v === s.mode)[1]);
}
