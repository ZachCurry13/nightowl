// Hand-drawn SVG charts. Colors come from the theme through CSS variable names.
import { enableReadout } from "./readout.js";

const NS = "http://www.w3.org/2000/svg";
const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const MAX_GAP = 300; // seconds; a longer hole in the data is drawn as a gap

function el(parent, tag, attrs = {}, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  parent.appendChild(e);
  return e;
}

function label(svg, x, y, anchor, text, size = 12) {
  el(svg, "text", { x, y, "text-anchor": anchor, "font-size": size, fill: css("--text-muted") }, text);
}

function emptyNote(svg, W, H, text) {
  label(svg, W / 2, H / 2, "middle", text, 15);
}

const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

// A line that restarts after a gap or a missing value.
function linePath(points, x, y) {
  let d = "", prev = null;
  for (const p of points) {
    if (p.v == null) { prev = null; continue; }
    const joined = prev && p.t - prev.t <= MAX_GAP;
    d += `${joined ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.v).toFixed(1)}`;
    prev = p;
  }
  return d;
}

export function nightChart(svg, data) {
  svg.replaceChildren();
  // Draw in real pixels so text stays readable on a phone (a fixed viewBox would shrink it).
  const W = svg.clientWidth || 1000, narrow = W < 560, H = narrow ? 260 : 300;
  const L = narrow ? 34 : 44, R = narrow ? 38 : 44, T = 10, B = 70;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const s = data.series;
  if (s.length < 2) return emptyNote(svg, W, H, "No readings for this night");
  const t0 = s[0].t, t1 = s[s.length - 1].t;
  const x = (t) => L + ((W - L - R) * (t - t0)) / (t1 - t0 || 1);
  const hrs = s.map((p) => p.hr).filter((v) => v != null);
  const lo = hrs.length ? Math.floor((Math.min(...hrs) - 5) / 10) * 10 : 60;
  const hi = hrs.length ? Math.ceil((Math.max(...hrs) + 5) / 10) * 10 : 180;
  const plotH = H - B - T;
  const yHr = (v) => T + plotH * (1 - (v - lo) / (hi - lo));
  const yOx = (v) => T + plotH * (1 - (v - 85) / 15);

  for (let i = 0; i <= 3; i++) {
    const y = T + (plotH * i) / 3;
    el(svg, "line", { x1: L, x2: W - R, y1: y, y2: y, stroke: css("--card-edge") });
    label(svg, L - 8, y + 4, "end", Math.round(hi - ((hi - lo) * i) / 3));
    label(svg, W - R + 8, y + 4, "start", Math.round(100 - 5 * i) + "%");
  }
  for (const b of data.band || []) { // usual asleep heart-rate range for this hour, from earlier nights
    const a = Math.max(b.t0, t0), z = Math.min(b.t1, t1), top = yHr(Math.min(b.hi, hi)), bot = yHr(Math.max(b.lo, lo));
    if (z > a && bot > top) el(svg, "rect", { x: x(a), y: top, width: x(z) - x(a), height: bot - top, fill: css("--baseline-band") });
  }
  el(svg, "path", { d: linePath(s.map((p) => ({ t: p.t, v: p.hr })), x, yHr), fill: "none", stroke: css("--line-heart"), "stroke-width": 2.2, "stroke-linejoin": "round" });
  el(svg, "path", { d: linePath(s.map((p) => ({ t: p.t, v: p.ox })), x, yOx), fill: "none", stroke: css("--line-oxygen"), "stroke-width": 2.2, "stroke-linejoin": "round" });

  const colors = { awake: "--sleep-awake", light: "--sleep-light", deep: "--sleep-deep" };
  for (let i = 0; i < s.length - 1; i++) {
    const name = data.sleep_names[String(s[i].sleep)];
    if (!colors[name] || s[i + 1].t - s[i].t > MAX_GAP) continue;
    el(svg, "rect", { x: x(s[i].t), y: H - B + 16, width: x(s[i + 1].t) - x(s[i].t) + 0.5, height: 26, fill: css(colors[name]) });
  }
  const ticks = narrow ? 2 : 4;
  for (let k = 0; k <= ticks; k++) {
    const t = t0 + ((t1 - t0) * k) / ticks;
    label(svg, x(t), H - 6, k === 0 ? "start" : k === ticks ? "end" : "middle", clock(t));
  }
  const names = data.sleep_names || {};
  enableReadout(svg, { W, L, R, T, H, B, t0, t1 }, s, (p) => [
    p.hr == null ? "no heart rate" : `${Math.round(p.hr)} bpm`, p.ox == null ? "no oxygen" : `${Math.round(p.ox)}% oxygen`,
    names[String(p.sleep)] === "unknown" ? "sleep state not reported" : names[String(p.sleep)] === "awake" ? "awake" : names[String(p.sleep)] ? `${names[String(p.sleep)]} sleep` : ""].filter(Boolean));
}

// lo is the value at the bottom of the chart; use a non-zero lo when the values stay in a narrow band.
export function barChart(svg, labels, values, color, fmt, lo = 0, onPick = null) {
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
    el(svg, "rect", { x: L + i * w + Math.min(3, w / 4), y: H - B - h, width: Math.max(w - 2 * Math.min(3, w / 4), 1), height: h, rx: 3, fill: css(color) });
    if (onPick) { // a taller invisible target, so a thin bar is easy to tap
      const hit = el(svg, "rect", { x: L + i * w, y: T, width: w, height: H - B - T, fill: "transparent", cursor: "pointer" });
      hit.addEventListener("click", () => onPick(i));
    }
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
