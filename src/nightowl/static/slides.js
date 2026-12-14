// The month-in-review cards. Used by the Review tab and by the public share page.
import { hm, clockOfNight, dayLabel } from "./format.js";

function slide(kicker, big, line, small, cls = "") {
  const s = document.createElement("div");
  s.className = "slide";
  for (const [c, t] of [["kicker", kicker], ["huge " + cls, big], ["line", line], ["small", small]]) {
    if (!t) continue;
    const d = document.createElement("div");
    d.className = c.trim();
    d.textContent = t;
    s.appendChild(d);
  }
  return s;
}

export function slidesFor(r, title) {
  const [name, year] = title.split(" ");
  const out = [slide(`NightOwl · ${year}`, name, "in review", `${r.nights_used} nights tracked`, "gold")];
  if (!r.enough) return [slide("NightOwl", "Not enough data", "", `Only ${r.nights_used} night${r.nights_used === 1 ? "" : "s"} with at least an hour of readings this month.`)];
  out.push(slide("Average night", hm(r.avg_asleep_min), "asleep", `Longest: ${dayLabel(r.longest.date)}, ${hm(r.longest.value)} · Shortest: ${dayLabel(r.shortest.date)}, ${hm(r.shortest.value)}`));
  if (r.avg_hr != null) {
    const c = r.hr_change;
    const vs = c == null ? "" : Math.abs(c) < 1 ? "About the same as last month" : `${Math.abs(c).toFixed(0)} bpm ${c < 0 ? "lower" : "higher"} than last month`;
    out.push(slide("Average heart rate", String(Math.round(r.avg_hr)), "bpm", vs, "heart"));
  }
  if (r.lowest_ox) out.push(slide("Lowest oxygen", `${Math.round(r.lowest_ox.value)}%`, `on ${dayLabel(r.lowest_ox.date)}`, "Not a medical reading; the Owlet app has the alerts.", "oxygen"));
  if (r.bed_median != null) {
    const spread = r.bed_spread_min == null ? "" : `Bedtime varied by about ${Math.round(r.bed_spread_min)} minutes`;
    out.push(slide("Bedtime", clockOfNight(r.bed_median), r.wake_median != null ? `asleep by then, up around ${clockOfNight(r.wake_median)}` : "", spread));
  }
  if (r.calmest) out.push(slide("Calmest night", dayLabel(r.calmest.date), "least movement all month", r.toughest ? `Toughest: ${dayLabel(r.toughest.date)}` : "", "gold"));
  return out;
}

export function renderDeck(box, r, title) {
  box.replaceChildren();
  const deck = document.createElement("div"), dots = document.createElement("div"), slides = slidesFor(r, title);
  deck.className = "deck"; dots.className = "dots";
  slides.forEach((s) => { deck.appendChild(s); dots.appendChild(document.createElement("i")); });
  const mark = () => {
    const i = Math.round(deck.scrollLeft / (deck.clientWidth || 1));
    [...dots.children].forEach((d, k) => d.classList.toggle("on", k === i));
  };
  deck.addEventListener("scroll", mark);
  box.append(deck, dots);
  mark();
}
