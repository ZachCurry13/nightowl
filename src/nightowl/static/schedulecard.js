import { make } from "./api.js";
import { clockOfNight, hm } from "./format.js";

const NS = "http://www.w3.org/2000/svg", MIN_NIGHTS = 3, SHOWN = 14, HALF = 90;   // minutes either side of the usual that the strips cover
const median = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
const spread = (a) => { const m = a.reduce((x, y) => x + y, 0) / a.length; return Math.round(Math.sqrt(a.reduce((x, y) => x + (y - m) ** 2, 0) / a.length)); };

function el(parent, tag, attrs, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  parent.append(e);
  return e;
}

// One dot per night along a line, the middle being the usual time. A dot at the edge means 90 minutes or more away.
function strip(label, nights, key, color, open) {
  const wrap = make("div", ""), W = 340, mid = W / 2, usual = median(nights.map((n) => n[key]));
  wrap.append(make("p", "sub", `${label}, each dot is a night`));
  const svg = el(wrap, "svg", { viewBox: `0 0 ${W} 52`, role: "img", "aria-label": `${label} of the last ${nights.length} nights` });
  el(svg, "line", { x1: 12, x2: W - 12, y1: 22, y2: 22, style: "stroke:var(--card-edge)", "stroke-width": 3, "stroke-linecap": "round" });
  el(svg, "line", { x1: mid, x2: mid, y1: 8, y2: 36, style: "stroke:var(--main-button)", "stroke-width": 3 });
  for (const n of nights) {
    const x = Math.max(12, Math.min(W - 12, mid + ((n[key] - usual) / HALF) * (mid - 12)));
    const dot = el(svg, "circle", { cx: x, cy: 22, r: 7, style: `fill:var(${color});opacity:.8;cursor:pointer` });
    el(dot, "title", {}, `${n.label}: ${clockOfNight(n[key])}`);
    dot.addEventListener("click", () => open(n.i));
  }
  el(svg, "text", { x: 12, y: 49, "font-size": 12, style: "fill:var(--text-muted)" }, "1 h 30 earlier");
  el(svg, "text", { x: W - 12, y: 49, "font-size": 12, "text-anchor": "end", style: "fill:var(--text-muted)" }, "1 h 30 later");
  return wrap;
}

// Trends: when the baby usually sleeps, and how steady that is. rows are the nights from /api/trends; open(i) shows night i.
export function scheduleCard(rows, open) {
  const nights = rows.map((r, i) => ({ i, label: new Date(r.date + "T12:00:00").toLocaleDateString([], { month: "short", day: "numeric" }), bed: r.bed_min, wake: r.wake_min, ok: r.covered_min >= 60 }))
    .filter((n) => n.ok && n.bed != null && n.wake != null).slice(-SHOWN);
  const card = make("div", "card");
  card.append(make("h2", "", "Sleep schedule"));
  if (nights.length < MIN_NIGHTS) {
    card.append(make("p", "sub", "Needs at least 3 nights with enough readings."));
    return card;
  }
  const bed = median(nights.map((n) => n.bed)), wake = median(nights.map((n) => n.wake));
  const chips = make("div", "row"), chip = (t) => make("span", "pill", t);
  chips.style.cssText = "justify-content:flex-start;flex-wrap:wrap;gap:8px;margin:8px 0";
  chips.append(chip(`Bedtime varies by about ${spread(nights.map((n) => n.bed))} min`), chip(`Wake by about ${spread(nights.map((n) => n.wake))} min`));
  const big = make("div", "big", `${clockOfNight(bed)} to ${clockOfNight(wake)}`);
  big.style.fontSize = "26px";
  card.append(make("p", "sub", `Usually asleep, last ${nights.length} nights`), big, make("p", "sub", `about ${hm(wake - bed)} a night`), chips,
    strip("Bedtime", nights, "bed", "--sleep-light", open), strip("Wake time", nights, "wake", "--line-heart", open),
    make("p", "sub", "The line in the middle is the usual time. Dots close together mean a steady schedule. Tap a dot to open that night."));
  return card;
}
