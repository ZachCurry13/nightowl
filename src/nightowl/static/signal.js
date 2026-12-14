import { $, api, make, clockTime } from "./api.js";
import { barChart, lineChart } from "./charts.js";

let timer = null;
const fmtDur = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function resultLines(t) {
  const parts = [`${t.readings} readings`, `${t.coverage_pct}% of the time covered`, `${t.dropouts} dropout${t.dropouts === 1 ? "" : "s"}`];
  if (t.avg != null) parts.push(`signal avg ${t.avg} (min ${t.min}, max ${t.max})`);
  return parts.join(" · ");
}

function runningCard(t, role) {
  const card = make("div", "card");
  card.append(make("h2", "", `Testing: ${t.location}`));
  const left = Math.max(0, t.end - Date.now() / 1000);
  card.append(make("div", "big", fmtDur(left)), make("div", "sub", `${resultLines(t)} · checking every 30 seconds. Leave the sock on and the base station where you want to test it.`));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  card.append(svg);
  if (role === "admin") {
    const b = make("button", "primary", "Stop test");
    b.onclick = async () => { await api("/api/tests/stop", {}); loadSignal(); };
    card.append(b);
  }
  requestAnimationFrame(() => lineChart(svg, t.series.map((p) => ({ t: p.t, v: p.v })), "--line-oxygen", (v) => v.toFixed(0)));
  return card;
}

function startCard(data) {
  const card = make("form", "card");
  card.append(make("h2", "", "Run a signal test"),
    make("p", "sub", "Put the sock on and the base station in the spot to test, name the spot, and start. Run it again in another room to compare."));
  const name = make("input"); name.placeholder = "Spot name, e.g. Nursery"; name.maxLength = 40; name.required = true; name.setAttribute("list", "spots");
  const list = make("datalist"); list.id = "spots";
  for (const n of new Set(["Living room", "Nursery", ...data.tests.map((t) => t.location)])) { const o = make("option"); o.value = n; list.append(o); }
  const quick = make("div", "chips");
  for (const n of ["Living room", "Nursery"]) { const c = make("button", "chip", n); c.type = "button"; c.onclick = () => { name.value = n; }; quick.append(c); }
  const dur = make("select"); dur.setAttribute("aria-label", "Length of test");
  for (const m of data.durations) { const o = make("option", "", `${m} minutes`); o.value = m; if (m === 10) o.selected = true; dur.append(o); }
  const go = make("button", "primary", "Start test"); go.type = "submit";
  const err = make("p", "sub warn-text");
  card.append(quick, name, list, dur, go, err);
  card.onsubmit = async (e) => {
    e.preventDefault();
    try { await api("/api/tests", { location: name.value, minutes: Number(dur.value) }); loadSignal(); }
    catch (x) { err.textContent = x.message; }
  };
  return card;
}

function compareCard(data) {
  const card = make("div", "card");
  card.append(make("h2", "", "Spots compared"));
  if (!data.spots.length) { card.className = "card empty"; card.replaceChildren(make("b", "", "No signal tests yet"), make("span", "", "Put the sock on, place the base station, and run a 10-minute test in each room you might use. A test counts once it covers at least 80% of its time.")); return card; }
  const labels = data.spots.map((s) => s.location);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  card.append(make("p", "sub", data.best ? `Best so far: ${data.best} (fewest dropouts, then stronger signal).` : "Test a second spot to compare."), svg);
  requestAnimationFrame(() => barChart(svg, labels, data.spots.map((s) => s.dropouts_per_hour), "--line-heart", (v) => `${v.toFixed(1)}/h`));
  card.append(make("p", "sub", "Bars: dropouts per hour (lower is better). The signal number's scale is not verified, so dropouts count first."));
  return card;
}

export async function loadSignal() {
  clearTimeout(timer);
  const [data, st] = await Promise.all([api("/api/tests"), api("/api/status")]);
  const root = $("#signal"), cards = [];
  const live = data.tests.find((t) => t.running);
  if (live) { cards.push(runningCard(live, st.role)); timer = setTimeout(() => loadSignal().catch(() => {}), 15000); }
  else if (st.role === "admin") cards.push(startCard(data));
  else cards.push(make("p", "sub", "This login is view-only; tests are started from the main login."));
  cards.push(compareCard(data));
  const hist = make("div", "card");
  hist.append(make("h2", "", "Past tests"));
  for (const t of data.tests.filter((x) => !x.running)) {
    const row = make("div", "test-row");
    row.append(make("b", "", t.location), make("span", "sub", `${new Date(t.start * 1000).toLocaleDateString([], { month: "short", day: "numeric" })} ${clockTime(t.start)} · ${t.valid ? resultLines(t) : "too little data to judge (" + resultLines(t) + ")"}`));
    hist.append(row);
  }
  if (hist.children.length > 1) cards.push(hist);
  root.replaceChildren(...cards);
}
