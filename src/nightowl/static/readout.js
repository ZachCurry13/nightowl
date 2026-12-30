// Read a chart at one moment. Finger: a tap or a sideways drag picks the moment, and it stays put, so scrolling past a chart never draws on it. Mouse: hover, or click to keep it.
// The figures sit in a bar under the chart, never on top of it, with arrows that step from one reading to the next. Text is set with textContent only.
const states = new WeakMap();   // chart -> { t: the picked time or null, bar, ... }
let shown = null;               // only one chart holds a picked moment at a time
const clockStr = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const NS = "http://www.w3.org/2000/svg", css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const make = (tag, cls, text = "") => { const e = document.createElement(tag); e.className = cls; e.textContent = text; return e; };
const SLOP = 8, REST_MS = 120;   // pixels before a drag counts as sideways; how long before the finger lifts the moment is taken (lifting nudges it)

function svgEl(parent, tag, attrs, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text) e.textContent = text;
  parent.append(e);
  return e;
}

// A button that keeps stepping while it is held down.
function stepper(text, name, fn) {
  const b = make("button", "chip", text);
  let wait = 0, rep = 0;
  const stop = () => { clearTimeout(wait); clearInterval(rep); };
  b.setAttribute("aria-label", name);
  b.onclick = fn;
  b.onpointerdown = () => { stop(); wait = setTimeout(() => { rep = setInterval(fn, 90); }, 450); };
  b.onpointerup = b.onpointerleave = b.onpointercancel = stop;
  return b;
}

// A chart that has nothing to show any more lets go of the moment that was picked on it.
export function clearReadout(svg) { const s = states.get(svg); if (s) { s.t = null; s.hide(); } }

// geo: {W, L, R, T, H, B, t0, t1}; points sorted by t; lines(point) returns the texts to show.
export function enableReadout(svg, geo, points, lines) {
  let s = states.get(svg);
  if (!s) {
    const bar = make("div", "moment"), time = make("b", "moment-time"), text = make("div", "moment-text"), row = make("div", "moment-row"), clear = make("button", "chip", "✕");
    s = { t: null, bar, time, text };
    clear.setAttribute("aria-label", "Show the whole chart again");
    clear.onclick = () => { s.t = null; s.hide(); };
    row.append(stepper("◀", "One reading earlier", () => s.step(-1)), time, stepper("▶", "One reading later", () => s.step(1)), clear);
    bar.append(row, text); bar.hidden = true; svg.after(bar); states.set(svg, s);
  }
  svg.classList.add("readable");
  const plot = geo.W - geo.L - geo.R, X = (t) => geo.L + (plot * (t - geo.t0)) / (geo.t1 - geo.t0 || 1);
  const nearest = (t) => { let lo = 0, hi = points.length - 1; while (lo < hi) { const mid = (lo + hi) >> 1; if (points[mid].t < t) lo = mid + 1; else hi = mid; } return lo > 0 && t - points[lo - 1].t < points[lo].t - t ? lo - 1 : lo; };
  const at = (clientX) => { const box = svg.getBoundingClientRect(), px = ((clientX - box.left) * geo.W) / (box.width || geo.W); return px < geo.L - 12 || px > geo.W - geo.R + 12 ? null : geo.t0 + ((px - geo.L) / plot) * (geo.t1 - geo.t0); };
  const show = (t) => {
    if (t == null || !points.length) return s.hide();
    const p = points[nearest(t)], x = X(p.t), label = clockStr(p.t), w = label.length * 7 + 12, left = Math.max(2, Math.min(x - w / 2, geo.W - w - 2));
    svg.querySelector("g.cursor")?.remove();
    const g = svgEl(svg, "g", { class: "cursor", "pointer-events": "none" });
    svgEl(g, "line", { x1: x, x2: x, y1: 18, y2: geo.H - geo.B, stroke: css("--text") });
    svgEl(g, "rect", { x: left, y: 1, width: w, height: 18, rx: 9, fill: css("--text") });
    svgEl(g, "text", { x: left + w / 2, y: 14, "text-anchor": "middle", "font-size": 12, "font-weight": 600, fill: css("--page") }, label);   // the time also shows on the line, because a hand hides the bar below
    s.time.textContent = label;
    s.text.replaceChildren(...lines(p).map((t2) => make("span", "", t2)));
    s.bar.hidden = false;
    return p.t;
  };
  const pick = (clientX) => { const t = at(clientX); if (t == null) return; if (shown && shown !== s) { shown.t = null; shown.hide(); } shown = s; s.t = show(t); };
  s.hide = () => { s.bar.hidden = true; svg.querySelector("g.cursor")?.remove(); };
  s.step = (n) => { if (s.t != null) s.t = show(points[Math.max(0, Math.min(points.length - 1, nearest(s.t) + n))].t); };

  let from = null, dragging = false, trail = [];
  svg.onclick = (e) => pick(e.clientX);   // the browser sends no click for a finger that scrolled, or that stopped a scroll
  svg.onpointerdown = (e) => { if (e.pointerType !== "mouse") { from = e.clientX; dragging = false; trail = []; } };
  svg.onpointermove = (e) => {
    if (e.pointerType === "mouse") return void show(at(e.clientX) ?? s.t);
    if (from == null || (!dragging && Math.abs(e.clientX - from) < SLOP)) return;   // up and down belongs to the page (touch-action: pan-y)
    dragging = true; trail.push([e.timeStamp, e.clientX]); pick(e.clientX);
  };
  svg.onpointerup = (e) => {
    const held = dragging && trail.findLast(([ts]) => e.timeStamp - ts >= REST_MS);
    if (held && Math.abs(held[1] - e.clientX) < 16) pick(held[1]);
    from = null;
  };
  svg.onpointercancel = () => { from = null; };
  svg.onpointerleave = (e) => { if (e.pointerType === "mouse") show(s.t); };
  if (s.t < geo.t0 || s.t > geo.t1) s.t = null;   // another night
  show(s.t);   // the chart was drawn again with newer readings: keep the picked moment
}
