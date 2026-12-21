import { api, make } from "./api.js";
import { faceShown, lights } from "./meterlogic.js";

// The live sound meter (five lights, like a baby monitor) and the crying face. Phones only ask the server for a small number once a second;
// the server holds the connection to the camera, and only while someone is asking.
export function meterBar() {
  const el = make("div", "meter"), cells = [1, 2, 3, 4, 5].map(() => make("i", ""));
  el.append(...cells); el.setAttribute("role", "img"); el.hidden = true;
  return { el, set(db) {
    const n = lights(db);
    cells.forEach((c, i) => { c.className = i < n ? `l${i + 1}` : ""; });
    el.setAttribute("aria-label", db == null ? "Sound level unknown" : `Sound level ${n} of 5`); el.title = db == null ? "" : `${Math.round(db)} dB`;
  } };
}

export function faceEl(cls) {
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg"), add = (tag, a) => { const e = document.createElementNS(NS, tag); Object.entries(a).forEach(([k, v]) => e.setAttribute(k, v)); svg.append(e); };
  svg.setAttribute("viewBox", "0 0 64 64"); svg.setAttribute("class", cls); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "Crying heard"); svg.hidden = true;
  add("circle", { cx: 32, cy: 32, r: 29, fill: "var(--meter-mid)" });
  add("path", { d: "M17 22l12 5M47 22l-12 5", stroke: "var(--page)", "stroke-width": 4, "stroke-linecap": "round" });   // scrunched brows
  add("ellipse", { cx: 32, cy: 45, rx: 10, ry: 9, fill: "var(--page)" });   // open, crying mouth
  return svg;
}

// Calls cb with the latest level every second while active() is true. Returns a function that stops it.
export function watchLevels(cb, active = () => true) {
  const tick = () => { if (active()) api("/api/camera/level").then(cb).catch(() => cb({ on: false })); };
  tick();
  const t = setInterval(tick, 1000);
  return () => clearInterval(t);
}

export const show = (m, face, l) => { m.el.hidden = !l.on; m.set(l.db); if (l.error) m.el.title = l.error; face.hidden = !faceShown(l); };
