// Tap or hover a chart to read the value at that moment. Text is set with textContent only.
const tips = new WeakMap();
const clockStr = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

document.addEventListener("pointerdown", (e) => {   // a tap anywhere else hides the readouts
  if (e.target.closest?.("svg.readable")) return;
  document.querySelectorAll(".readout").forEach((t) => { t.hidden = true; });
  document.querySelectorAll("svg.readable g.cursor").forEach((g) => g.remove());
  document.querySelectorAll(".bar-sel").forEach((b) => b.classList.remove("bar-sel"));
});

// geo: {W, L, R, T, H, B, t0, t1}; points sorted by t; lines(point) returns the text lines to show.
export function enableReadout(svg, geo, points, lines) {
  svg.classList.add("readable");
  let tip = tips.get(svg);
  if (!tip) { tip = document.createElement("div"); tip.className = "readout"; tip.hidden = true; svg.parentElement.appendChild(tip); tips.set(svg, tip); }
  const hide = () => { tip.hidden = true; svg.querySelector("g.cursor")?.remove(); };
  const move = (ev) => {
    const box = svg.getBoundingClientRect(), k = geo.W / (box.width || geo.W), px = (ev.clientX - box.left) * k;
    if (px < geo.L || px > geo.W - geo.R || !points.length) return hide();
    const t = geo.t0 + ((px - geo.L) / (geo.W - geo.L - geo.R)) * (geo.t1 - geo.t0);
    let lo = 0, hi = points.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (points[mid].t < t) lo = mid + 1; else hi = mid; }
    const p = points[lo > 0 && Math.abs(points[lo - 1].t - t) < Math.abs(points[lo].t - t) ? lo - 1 : lo];
    const x = geo.L + ((geo.W - geo.L - geo.R) * (p.t - geo.t0)) / (geo.t1 - geo.t0 || 1);
    svg.querySelector("g.cursor")?.remove();
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g"), ln = document.createElementNS("http://www.w3.org/2000/svg", "line");
    g.setAttribute("class", "cursor");
    for (const [k2, v] of Object.entries({ x1: x, x2: x, y1: geo.T, y2: geo.H - geo.B, stroke: getComputedStyle(document.documentElement).getPropertyValue("--text-muted").trim(), "stroke-dasharray": "3 3" })) ln.setAttribute(k2, v);
    g.appendChild(ln); svg.appendChild(g);
    tip.replaceChildren(...[clockStr(p.t), ...lines(p)].map((t2) => { const d = document.createElement("div"); d.textContent = t2; return d; }));
    tip.hidden = false;
    const pr = svg.parentElement.getBoundingClientRect(), left = box.left - pr.left + x / k + 10;   // SVG elements have no offsetLeft
    tip.style.left = `${Math.max(4, Math.min(left, pr.width - tip.offsetWidth - 4))}px`;
    tip.style.top = `${box.top - pr.top + 6}px`;
  };
  svg.onpointermove = move;
  svg.onpointerdown = move;
  svg.onpointerleave = (ev) => { if (ev.pointerType === "mouse") hide(); };
}
