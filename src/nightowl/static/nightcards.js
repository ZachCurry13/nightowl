// One night's figures and extra charts. Public (the share page uses it), so no login-only imports here.
import { clock, lineChart, stripChart } from "./charts.js";
import { hm, num, skinF } from "./format.js";

const POS_COLORS = { back: "--sleep-light", side: "--sleep-deep", "left side": "--sleep-deep", "right side": "--line-skin", tummy: "--warning", off: "--sleep-awake", unsure: "--sleep-awake" };
const make = (tag, cls, text) => { const e = document.createElement(tag); e.className = cls; if (text != null) e.textContent = text; return e; };

// How the baby lay through the night, going by the names given to the sock's position codes (labels). key: gets what each color means.
export function positionStrip(svg, key, series, labels) {
  const name = (p) => labels[String(p.bp)], used = new Set(series.map(name));
  stripChart(svg, Object.keys(labels).length ? series : [], (p) => POS_COLORS[name(p)]);
  key.replaceChildren(...Object.entries(POS_COLORS).filter(([n]) => used.has(n)).map(([n, color]) => { const s = make("span", "", n), i = make("i", ""); i.style.background = `var(${color})`; s.prepend(i); return s; }));
}

function tile(parent, label, value, sub = "", cls = "") {
  const card = make("div", "card");
  card.append(make("div", "label", label), make("div", "big " + cls, value), make("div", "sub", sub));
  parent.append(card);
}

function chartCard(title, note, aria) {
  const card = make("div", "card"), row = make("div", "row"), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  row.append(make("h2", "", title), make("span", "sub", note));
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", aria);
  card.append(row, svg);
  return [card, svg];
}

// The figures of one night, for the Night page and a shared night.
export function nightTiles(tiles, data) {
  const m = data.summary, s = data.series;
  tiles.replaceChildren();
  tile(tiles, "Time asleep", hm(m.asleep_min));
  tile(tiles, "Average heart rate", num(m.avg_hr), "bpm", "heart");
  if (m.stretch) {
    const n = m.stretch.breaks, when = m.stretch.longest;   // both missing in a night saved on the phone by an older version
    tile(tiles, "Sleep between wakings", hm(m.stretch.avg_min), `average of ${m.stretch.count} stretch${m.stretch.count === 1 ? "" : "es"}`);
    tile(tiles, "Longest stretch", hm(m.stretch.longest_min), when ? `${clock(when[0])} to ${clock(when[1])}` : "");
    tile(tiles, "Wakings", String(m.stretch.wakings), `3 min or more${n ? `, plus ${n} gap${n === 1 ? "" : "s"} with no sleep reading` : ""}`);
    tile(tiles, "Awake in the night", hm(m.stretch.awake_min), `between bedtime and wake${n ? ", gaps included" : ""}`);
  }
  if (m.sleep_hr != null) tile(tiles, "Sleeping heart rate", num(m.sleep_hr), "bpm", "heart");
  tile(tiles, "Average oxygen", num(m.avg_ox), "%", "oxygen");
  tile(tiles, "Lowest oxygen", num(m.min_ox), "%", "oxygen");
  const skins = s.map((p) => skinF(p.skin)).filter((v) => v != null);
  if (skins.length) tile(tiles, "Skin temperature", `${num(Math.min(...skins), 1)}–${num(Math.max(...skins), 1)}`, "°F");
  tile(tiles, "Readings", String(m.readings));
}

// Call after `box` is in the page: the charts measure their own width.
export function nightCards(box, data) {
  const s = data.series, tiles = make("div", "tiles");
  nightTiles(tiles, data);
  const [move, moveSvg] = chartCard("Restlessness", "movement reported by the sock", "Movement through the night");
  const [skin, skinSvg] = chartCard("Skin temperature", "°F", "Skin temperature through the night");
  box.append(tiles, move, skin);
  lineChart(moveSvg, s.map((p) => ({ t: p.t, v: p.movement })), "--movement", (v) => v.toFixed(0));
  lineChart(skinSvg, s.map((p) => ({ t: p.t, v: skinF(p.skin) })), "--line-skin", (v) => v.toFixed(1), "°F");
  const labels = data.bp_labels || {};
  if (Object.keys(labels).length) { // hidden until position codes are labeled, as the Night page does
    const [pos, posSvg] = chartCard("Body position", "going by the sock", "Body position through the night"), key = make("div", "legend");
    pos.append(key);
    box.append(pos);
    positionStrip(posSvg, key, s, labels);
  }
}
