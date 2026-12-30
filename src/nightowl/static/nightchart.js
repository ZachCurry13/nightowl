import { css, el, emptyNote, label, linePath, MAX_GAP } from "./charts.js";
import { enableReadout } from "./readout.js";
import { camText, markText } from "./format.js";

// The server sends NightOwl's guess as one label per reading; put each on its point so filtering the series keeps them together.
export const attachEstimate = (d) => (d.estimate && d.estimate.length === d.series.length ? { ...d, series: d.series.map((p, i) => ({ ...p, est: d.estimate[i] })) } : d);

const CELL = 5;   // pixels: camera notes closer together than this share one block, which gets stronger with more of them
const HOURS = [1, 2, 3, 4, 6, 12], TICK = 58;   // hours between time labels: the first step that leaves this many pixels for a label

// Tonight and Night: rows on one time axis. Each row has its own title line and nothing is drawn over a title: heart rate with the usual asleep range, oxygen, restlessness, sleep, the camera, notes by hand.
export function nightChart(svg, data) {
  svg.replaceChildren();
  const W = svg.clientWidth || 1000, narrow = W < 560, L = narrow ? 34 : 44, R = 10, s = data.series;
  if (s.length < 2) { svg.setAttribute("viewBox", `0 0 ${W} 200`); return emptyNote(svg, W, 200, "No readings for this night"); }
  const t0 = s[0].t, t1 = s[s.length - 1].t, x = (t) => L + ((W - L - R) * (t - t0)) / (t1 - t0 || 1);
  const back = el(svg, "g"), seen = (list) => (list || []).filter((e) => e.ts >= t0 && e.ts <= t1 + 300).map((e) => ({ ...e, x: x(Math.min(e.ts, t1)) }));   // a note made just now is a little after the newest reading
  const stripes = `no-reading-${svg.id}`;   // a name of its own: Live and Night are in one page, and a pattern inside the hidden one draws nothing
  let y = 2;
  const row = (title, height) => { label(svg, L, y + 12, "start", title, 12); const top = y + 20; y = top + height + 10; return top; };
  const strip = (top, height) => el(svg, "rect", { x: L, y: top, width: W - L - R, height, fill: `url(#${stripes})` });
  const axis = (top, height, hi, lo, ticks = [0, 1]) => { for (const f of ticks) { const yy = top + height * f; el(back, "line", { x1: L, x2: W - R, y1: yy, y2: yy, stroke: css("--card-edge") }); label(svg, L - 6, yy + 4, "end", Math.round(hi - (hi - lo) * f)); } return (v) => top + height * (1 - (v - lo) / (hi - lo)); };
  const line = (key, scale, color, width = 2) => el(svg, "path", { d: linePath(s.map((p) => ({ t: p.t, v: p[key] })), x, scale), fill: "none", stroke: css(color), "stroke-width": width, "stroke-linejoin": "round" });
  const all = (key) => s.map((p) => p[key]).filter((v) => v != null);

  const hatch = el(el(svg, "defs"), "pattern", { id: stripes, width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });   // no sleep reading: striped, so it is not taken for awake
  el(hatch, "line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: css("--text-muted"), "stroke-width": 1.8, opacity: 0.75 });

  const hrs = all("hr"), lo = hrs.length ? Math.floor((Math.min(...hrs) - 5) / 10) * 10 : 60, hi = hrs.length ? Math.ceil((Math.max(...hrs) + 5) / 10) * 10 : 180;
  const hrTop = row("Heart rate (bpm)", 96), yHr = axis(hrTop, 96, hi, lo, [0, 0.5, 1]);
  for (const b of data.band || []) {   // usual asleep range for this hour, from earlier nights
    const a = Math.max(b.t0, t0), z = Math.min(b.t1, t1), top = yHr(Math.min(b.hi, hi)), bot = yHr(Math.max(b.lo, lo));
    if (z > a && bot > top) el(back, "rect", { x: x(a), y: top, width: x(z) - x(a), height: bot - top, fill: css("--baseline-band") });
  }
  line("hr", yHr, "--line-heart");

  const oxs = all("ox"), oxLo = oxs.length && Math.min(...oxs) < 90 ? 80 : 90;
  line("ox", axis(row("Oxygen (%)", 36), 36, 100, oxLo), "--line-oxygen");

  const mvs = all("movement");
  if (mvs.length) { const top = Math.max(10, Math.ceil(Math.max(...mvs) / 10) * 10); line("movement", axis(row("Restlessness", 36), 36, top, 0), "--movement", 1.6); }   // only when the sock sent movement

  const blocks = (top, height, colorOf) => { strip(top, height); for (let i = 0; i < s.length - 1; i++) { const c = colorOf(s[i]); if (c && s[i + 1].t - s[i].t <= MAX_GAP) { const a = x(s[i].t); el(svg, "rect", { x: a, y: top, width: x(s[i + 1].t) - a + 0.5, height, fill: css(c) }); } } };
  const colors = { awake: "--sleep-awake", light: "--sleep-light", deep: "--sleep-deep" }, guess = { asleep: "--sleep-light", awake: "--sleep-awake" }, estOn = s.some((p) => p.est);
  const slTop = row(estOn ? "Sleep: the sock above, NightOwl's guess below" : "Sleep", estOn ? 30 : 18);
  blocks(slTop, 18, (p) => colors[data.sleep_names[String(p.sleep)]]);
  if (estOn) blocks(slTop + 21, 9, (p) => guess[p.est]);
  let bottom = y - 10;

  const cam = seen(data.cam).filter((e) => ["motion", "sound", "cry"].includes(e.kind)),   // a position is only said in words, after a tap
    cells = (kinds) => { const n = new Map(); for (const c of cam) if (kinds.includes(c.kind)) { const k = Math.floor((c.x - L) / CELL); n.set(k, (n.get(k) || 0) + 1); } return n; };
  if (cam.length) {
    const top = row("Camera: movement above, sound below (red: crying)", 21), most = Math.max(1, ...cells(["motion"]).values());
    for (const [k, n] of cells(["motion"])) el(svg, "rect", { x: L + k * CELL, y: top, width: CELL - 0.8, height: 9, rx: 1, fill: css("--line-oxygen"), opacity: 0.35 + (0.65 * n) / most });
    for (const k of cells(["sound"]).keys()) el(svg, "rect", { x: L + k * CELL, y: top + 12, width: CELL - 0.8, height: 9, rx: 1, fill: css("--meter-mid") });
    for (const c of cam.filter((e) => e.kind === "cry")) el(svg, "rect", { x: c.x - 3.5, y: top + 10, width: 7, height: 13, rx: 3.5, fill: css("--warning") });
    bottom = y - 10;
  }
  const notes = seen(data.marks);
  if (notes.length) {   // notes take turns on two lines; a word shows only where it reaches neither the next dot nor the edge, and a tap reads the others
    const top = row("Your notes", 27);
    notes.forEach((m, i) => {
      const text = markText(m), wide = text.length * 6 + 12, yy = top + 6 + (i % 2) * 15, next = notes[i + 2], last = notes[i - 2], flip = m.x + wide > W - 2;
      el(svg, "circle", { cx: m.x, cy: yy, r: 4, fill: css("--main-button") });
      if (flip ? !last || m.x - wide > last.x + 6 : !next || m.x + wide < next.x - 4) label(svg, flip ? m.x - 8 : m.x + 8, yy + 4, flip ? "end" : "start", text, 11);
    });
    bottom = y - 10;
  }

  const hour = new Date(t0 * 1000), px = (3600 * (W - L - R)) / (t1 - t0), step = HOURS.find((h) => h * px >= TICK) || 24;
  hour.setMinutes(0, 0, 0);
  for (hour.setHours(hour.getHours() + 1); hour / 1000 <= t1; hour.setHours(hour.getHours() + 1)) {   // whole hours, so a moment is easy to find
    if (hour.getHours() % step) continue;
    const xx = x(hour / 1000);
    el(back, "line", { x1: xx, x2: xx, y1: hrTop, y2: bottom, stroke: css("--card-edge") });
    const edge = xx < L + 14 ? "start" : xx > W - R - 14 ? "end" : "middle";
    label(svg, edge === "start" ? L : edge === "end" ? W - R + 4 : xx, bottom + 18, edge, hour.toLocaleTimeString([], { hour: "numeric" }));
  }
  const H = bottom + 26;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const near = (list, t, words) => [...new Set((list || []).filter((e) => Math.abs(e.ts - t) <= 60).map(words))].join(", ");
  enableReadout(svg, { W, L, R, H, B: H - bottom, t0, t1 }, s, (p) => {
    const name = (data.sleep_names || {})[String(p.sleep)], noted = near(data.marks, p.t, markText), saw = near(data.cam, p.t, camText);
    return [p.hr == null ? "no heart rate" : `${Math.round(p.hr)} bpm`, p.ox == null ? "no oxygen" : `${Math.round(p.ox)}% oxygen`, p.movement == null ? "" : `restlessness ${Math.round(p.movement)}`,
      name === "unknown" ? "no sleep reading" : name === "awake" ? "awake" : name ? `${name} sleep` : "", p.est ? `NightOwl's guess: ${p.est}` : "", noted && `noted: ${noted}`, saw && `camera: ${saw}`].filter(Boolean);
  });
}
