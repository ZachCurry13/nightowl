import { clock, css, el, emptyNote, label, linePath, MAX_GAP } from "./charts.js";
import { enableReadout } from "./readout.js";
import { camText, markText } from "./format.js";

// The server sends NightOwl's guess as one label per reading; put each on its point so filtering the series keeps them together.
export const attachEstimate = (d) => (d.estimate && d.estimate.length === d.series.length ? { ...d, series: d.series.map((p, i) => ({ ...p, est: d.estimate[i] })) } : d);

// Tonight and Night: stacked panels on one time axis (heart rate with the usual asleep range, oxygen, restlessness, sleep state), so no two lines share a scale.
export function nightChart(svg, data) {
  svg.replaceChildren();
  const W = svg.clientWidth || 1000, narrow = W < 560, L = narrow ? 34 : 44, R = 10, T = 8;
  const mvs = data.series.map((p) => p.movement).filter((v) => v != null), mvOn = mvs.length > 0, extra = mvOn ? 74 : 0;   // the restlessness panel only appears when the sock sent movement
  const hrTop = 26, hrBot = 126, oxTop = 156, oxBot = 200, mvTop = 230, mvBot = 274, slTop = 230 + extra, slBot = 248 + extra, estOn = data.series.some((p) => p.est), H = 272 + extra + (estOn ? 20 : 0);   // each panel: title row, then plot
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const s = data.series;
  if (s.length < 2) return emptyNote(svg, W, H, "No readings for this night");
  const t0 = s[0].t, t1 = s[s.length - 1].t, x = (t) => L + ((W - L - R) * (t - t0)) / (t1 - t0 || 1);
  const hrs = s.map((p) => p.hr).filter((v) => v != null), oxs = s.map((p) => p.ox).filter((v) => v != null);
  const lo = hrs.length ? Math.floor((Math.min(...hrs) - 5) / 10) * 10 : 60, hi = hrs.length ? Math.ceil((Math.max(...hrs) + 5) / 10) * 10 : 180;
  const oxLo = oxs.length && Math.min(...oxs) < 90 ? 80 : 90;
  const yHr = (v) => hrBot - (hrBot - hrTop) * ((v - lo) / (hi - lo)), yOx = (v) => oxBot - (oxBot - oxTop) * ((v - oxLo) / (100 - oxLo));
  const grid = (y) => el(svg, "line", { x1: L, x2: W - R, y1: y, y2: y, stroke: css("--card-edge") });

  label(svg, L, hrTop - 8, "start", "Heart rate (bpm)", 12);
  for (let i = 0; i <= 2; i++) { const y = hrTop + ((hrBot - hrTop) * i) / 2; grid(y); label(svg, L - 6, y + 4, "end", Math.round(hi - ((hi - lo) * i) / 2)); }
  for (const b of data.band || []) { // usual asleep range for this hour, from earlier nights
    const a = Math.max(b.t0, t0), z = Math.min(b.t1, t1), top = yHr(Math.min(b.hi, hi)), bot = yHr(Math.max(b.lo, lo));
    if (z > a && bot > top) el(svg, "rect", { x: x(a), y: top, width: x(z) - x(a), height: bot - top, fill: css("--baseline-band") });
  }
  el(svg, "path", { d: linePath(s.map((p) => ({ t: p.t, v: p.hr })), x, yHr), fill: "none", stroke: css("--line-heart"), "stroke-width": 2, "stroke-linejoin": "round" });

  label(svg, L, oxTop - 8, "start", "Oxygen (%)", 12);
  for (const [y, v] of [[oxTop, 100], [oxBot, oxLo]]) { grid(y); label(svg, L - 6, y + 4, "end", `${v}`); }
  el(svg, "path", { d: linePath(s.map((p) => ({ t: p.t, v: p.ox })), x, yOx), fill: "none", stroke: css("--line-oxygen"), "stroke-width": 2, "stroke-linejoin": "round" });

  if (mvOn) {
    const mvHi = Math.max(10, Math.ceil(Math.max(...mvs) / 10) * 10), yMv = (v) => mvBot - (mvBot - mvTop) * (v / mvHi);
    label(svg, L, mvTop - 8, "start", "Restlessness", 12);
    for (const [y, v] of [[mvTop, mvHi], [mvBot, 0]]) { grid(y); label(svg, L - 6, y + 4, "end", `${v}`); }
    el(svg, "path", { d: linePath(s.map((p) => ({ t: p.t, v: p.movement })), x, yMv), fill: "none", stroke: css("--movement"), "stroke-width": 1.6, "stroke-linejoin": "round" });
  }
  if (!estOn) label(svg, L, slTop - 8, "start", "Sleep", 12);
  const colors = { awake: "--sleep-awake", light: "--sleep-light", deep: "--sleep-deep" };
  for (let i = 0; i < s.length - 1; i++) {
    const name = data.sleep_names[String(s[i].sleep)];
    if (!colors[name] || s[i + 1].t - s[i].t > MAX_GAP) continue;
    el(svg, "rect", { x: x(s[i].t), y: slTop, width: x(s[i + 1].t) - x(s[i].t) + 0.5, height: slBot - slTop, fill: css(colors[name]) });
  }
  if (estOn) {
    const gc = { asleep: "--sleep-light", awake: "--sleep-awake" };
    for (let i = 0; i < s.length - 1; i++) {
      if (!gc[s[i].est] || s[i + 1].t - s[i].t > MAX_GAP) continue;
      el(svg, "rect", { x: x(s[i].t), y: slBot + 4, width: x(s[i + 1].t) - x(s[i].t) + 0.5, height: 10, fill: css(gc[s[i].est]) });
    }
    label(svg, L, slTop - 8, "start", "Sleep: sock above, NightOwl's guess below", 12);
  }
  for (const m of data.marks || []) {   // notes made by hand
    if (m.ts < t0 || m.ts > t1 + 300) continue;   // a note made just now is a little after the newest reading
    const dot = el(svg, "circle", { cx: x(Math.min(m.ts, t1)), cy: slTop - 4, r: 4, fill: css("--main-button") });
    el(dot, "title", {}, `${markText(m)} at ${clock(m.ts)}`);
  }
  const lastX = {};   // notes closer than 2 pixels would draw on top of each other (movement notes can now come every 5 seconds)
  for (const c of data.cam || []) {   // what the camera noticed
    if (c.ts < t0 || c.ts > t1 + 300) continue;
    if (Math.abs(x(Math.min(c.ts, t1)) - (lastX[c.kind] ?? -9)) < 2) continue;
    lastX[c.kind] = x(Math.min(c.ts, t1));
    const dot = el(svg, "circle", { cx: x(Math.min(c.ts, t1)), cy: slTop - 14, r: c.kind === "cry" ? 5 : 3, fill: css(c.kind === "sound" || c.kind === "cry" ? "--warning" : "--line-oxygen") });
    el(dot, "title", {}, `camera: ${camText(c)} at ${clock(c.ts)}`);
  }
  const ticks = narrow ? 2 : 4;
  for (let k = 0; k <= ticks; k++) {
    const t = t0 + ((t1 - t0) * k) / ticks;
    label(svg, x(t), H - 6, k === 0 ? "start" : k === ticks ? "end" : "middle", clock(t));
  }
  const near = (list, t, words) => [...new Set((list || []).filter((e) => Math.abs(e.ts - t) <= 60).map(words))].join(", ");   // a phone has no tooltips, so a tap also reads the dots
  enableReadout(svg, { W, L, R, T: hrTop, H, B: H - slBot, t0, t1 }, s, (p) => {
    const name = (data.sleep_names || {})[String(p.sleep)], noted = near(data.marks, p.t, markText), seen = near(data.cam, p.t, camText);
    return [p.hr == null ? "no heart rate" : `${Math.round(p.hr)} bpm`, p.ox == null ? "no oxygen" : `${Math.round(p.ox)}% oxygen`, p.movement == null ? "" : `restlessness ${Math.round(p.movement)}`,
      p.est ? `NightOwl guess: ${p.est}` : "", name === "unknown" ? "sleep state not reported" : name === "awake" ? "awake" : name ? `${name} sleep` : "", noted && `noted: ${noted}`, seen && `camera: ${seen}`].filter(Boolean);
  });
}
