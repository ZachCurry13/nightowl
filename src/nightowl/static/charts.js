// Hand-drawn SVG charts. Colors come from the theme through CSS variable names.
import { clearReadout, enableReadout } from "./readout.js";

const NS = "http://www.w3.org/2000/svg";
export const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
export const MAX_GAP = 300; // seconds; a longer hole in the data is drawn as a gap

export function el(parent, tag, attrs = {}, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  parent.appendChild(e);
  return e;
}

export function label(svg, x, y, anchor, text, size = 12) {
  el(svg, "text", { x, y, "text-anchor": anchor, "font-size": size, fill: css("--text-muted") }, text);
}

export function emptyNote(svg, W, H, text) {
  clearReadout(svg);
  label(svg, W / 2, H / 2, "middle", text, 15);
}

export const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

// A line that restarts after a gap or a missing value.
export function linePath(points, x, y) {
  let d = "", prev = null;
  for (const p of points) {
    if (p.v == null) { prev = null; continue; }
    const joined = prev && p.t - prev.t <= MAX_GAP;
    d += `${joined ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.v).toFixed(1)}`;
    prev = p;
  }
  return d;
}

document.addEventListener("pointerdown", (e) => {   // a tap anywhere else puts a bar's figure away
  if (e.target.closest?.("svg")?.querySelector(".bar-sel")) return;
  document.querySelectorAll(".readout").forEach((t) => { t.hidden = true; });
  document.querySelectorAll(".bar-sel").forEach((b) => b.classList.remove("bar-sel"));
});

// Tapping a bar shows its figure (and, if onPick is given, a link to open that night). It does not leave the page by itself.
function barTip(svg, text, onPick, bar) {
  let tip = svg.parentElement.querySelector(":scope > .readout.bar-tip");
  if (!tip) { tip = document.createElement("div"); tip.className = "readout bar-tip"; tip.onpointerdown = (e) => e.stopPropagation(); svg.parentElement.appendChild(tip); }
  tip.replaceChildren(...text.map((t) => { const d = document.createElement("div"); d.textContent = t; return d; }));
  if (onPick) { const b = document.createElement("button"); b.className = "link"; b.textContent = "Open this night ›"; b.onclick = onPick; tip.appendChild(b); }
  tip.hidden = false;
  svg.parentElement.querySelectorAll("svg .bar-sel").forEach((r) => r.classList.remove("bar-sel"));
  bar.classList.add("bar-sel");
  const pr = svg.parentElement.getBoundingClientRect(), br = bar.getBoundingClientRect();
  tip.style.left = `${Math.max(4, Math.min(br.left - pr.left, pr.width - tip.offsetWidth - 4))}px`;
  tip.style.top = `${Math.max(4, br.top - pr.top - tip.offsetHeight - 6)}px`;
}

// lo is the value at the bottom of the chart; use a non-zero lo when the values stay in a narrow band.
export function barChart(svg, labels, values, color, fmt, lo = 0, onPick = null, name = "") {
  svg.replaceChildren();
  const W = svg.clientWidth || 500, H = W < 560 ? 180 : 200, B = 24, T = 8;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const real = values.filter((v) => v != null);
  if (!real.length) return emptyNote(svg, W, H, "No data yet");
  const top = Math.max(...real);
  const hi = top + (top - lo) * 0.1 || lo + 1;
  const L = Math.max(36, 12 + 6.3 * Math.max(...[0, 0.5, 1].map((f) => String(fmt(lo + (hi - lo) * f)).length)));
  const w = (W - L) / values.length;
  for (const f of [0, 0.5, 1]) {
    const y = T + (H - B - T) * (1 - f);
    el(svg, "line", { x1: L, x2: W, y1: y, y2: y, stroke: css("--card-edge") });
    label(svg, L - 6, y + 4, "end", fmt(lo + (hi - lo) * f), 11);
  }
  values.forEach((v, i) => {
    if (v == null) return;
    const h = ((H - B - T) * (v - lo)) / (hi - lo);
    const bar = el(svg, "rect", { x: L + i * w + Math.min(3, w / 4), y: H - B - h, width: Math.max(w - 2 * Math.min(3, w / 4), 1), height: h, rx: 3, fill: css(color) });
    const hit = el(svg, "rect", { x: L + i * w, y: T, width: w, height: H - B - T, fill: "transparent", cursor: "pointer" });   // a taller invisible target, so a thin bar is easy to tap
    hit.addEventListener("click", () => barTip(svg, [labels[i], `${name ? name + ": " : ""}${fmt(v)}`], onPick && (() => onPick(i)), bar));
  });
  const step = Math.ceil(labels.length / Math.max(2, Math.floor(W / 70)));
  labels.forEach((t, i) => { if (i % step === 0) label(svg, L + i * w + w / 2, H - 6, "middle", t, 11); });
}

// One line over time, scaled to its own values. points: [{t, v}].
export function lineChart(svg, points, color, fmt, unit = "") {
  svg.replaceChildren();
  const W = svg.clientWidth || 500, H = 170, R = 10, T = 8, B = 24;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const real = points.filter((p) => p.v != null);
  if (real.length < 2) return emptyNote(svg, W, H, "Not enough data yet");
  const t0 = real[0].t, t1 = real[real.length - 1].t, vs = real.map((p) => p.v);
  let lo = Math.min(...vs), hi = Math.max(...vs);
  if (hi === lo) { lo -= 1; hi += 1; }
  const floor0 = lo >= 0, pad = (hi - lo) * 0.1; lo -= pad; hi += pad;
  if (floor0 && lo < 0) lo = 0;
  const L = Math.max(40, 12 + 6.3 * Math.max(...[0, 0.5, 1].map((f) => String(fmt(lo + (hi - lo) * f)).length)));
  const x = (t) => L + ((W - L - R) * (t - t0)) / (t1 - t0 || 1), y = (v) => T + (H - B - T) * (1 - (v - lo) / (hi - lo));
  for (const f of [0, 0.5, 1]) {
    const yy = T + (H - B - T) * (1 - f);
    el(svg, "line", { x1: L, x2: W - R, y1: yy, y2: yy, stroke: css("--card-edge") });
    label(svg, L - 6, yy + 4, "end", fmt(lo + (hi - lo) * f), 11);
  }
  el(svg, "path", { d: linePath(points, x, y), fill: "none", stroke: css(color), "stroke-width": 2, "stroke-linejoin": "round" });
  for (let k = 0; k <= 2; k++) { const t = t0 + ((t1 - t0) * k) / 2; label(svg, x(t), H - 6, k === 0 ? "start" : k === 2 ? "end" : "middle", clock(t), 11); }
  enableReadout(svg, { W, L, R, T, H, B, t0, t1 }, real, (p) => [`${fmt(p.v)}${unit}`]);
}

// A colored band over time. colorOf(point) returns a theme variable name, or null for no color.
export function stripChart(svg, series, colorOf) {
  svg.replaceChildren();
  const W = svg.clientWidth || 500, H = 44;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  if (series.length < 2) return emptyNote(svg, W, H, "No readings");
  const t0 = series[0].t, t1 = series[series.length - 1].t, x = (t) => 4 + ((W - 8) * (t - t0)) / (t1 - t0 || 1);
  for (let i = 0; i < series.length - 1; i++) {
    const c = colorOf(series[i]);
    if (c && series[i + 1].t - series[i].t <= MAX_GAP) el(svg, "rect", { x: x(series[i].t), y: 4, width: x(series[i + 1].t) - x(series[i].t) + 0.5, height: 20, fill: css(c) });
  }
  label(svg, 4, H - 4, "start", clock(t0), 11);
  label(svg, W - 4, H - 4, "end", clock(t1), 11);
}
