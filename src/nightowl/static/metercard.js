import { api, make } from "./api.js";
import { faceShown, lights } from "./meterlogic.js";

// The live sound meter (five lights, like a baby monitor) and the crying face. Phones only ask the server for a small number once a second;
// the server holds the connection to the camera, and only while someone is asking.
const WORDS = ["", "quiet", "a little sound", "some noise", "noisy", "loud"];   // for no light up to all five
export function meterBar() {
  const el = make("div", "meter"), cells = [1, 2, 3, 4, 5].map(() => make("i", "")), say = make("small", "");
  cells.forEach((c) => c.setAttribute("aria-hidden", "true"));
  el.append(...cells, say); el.hidden = true;
  return { el, set(l) {
    const n = lights(l.db);
    cells.forEach((c, i) => { c.className = i < n ? `l${i + 1}` : ""; });
    say.textContent = l.error || (l.db == null ? "Starting the sound meter..." : faceShown(l) ? "crying" : WORDS[n]);   // in words: on a phone there is no tooltip, and dark lights alone would look like a quiet room
    el.title = l.db == null ? "" : `${Math.round(l.db)} dB`; el.setAttribute("aria-label", l.db == null ? "" : `Sound level ${n} of 5`);
  } };
}

// An SVG has no .hidden switch the way other elements do (setting it does nothing), so the attribute itself is used.
const showFace = (svg, on) => svg.toggleAttribute("hidden", !on);

export function faceEl(cls) {
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg"), add = (tag, a) => { const e = document.createElementNS(NS, tag); Object.entries(a).forEach(([k, v]) => e.setAttribute(k, v)); svg.append(e); };
  svg.setAttribute("viewBox", "0 0 64 64"); svg.setAttribute("class", cls); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "Crying heard");
  add("circle", { cx: 32, cy: 32, r: 29, fill: "var(--meter-mid)" });
  add("path", { d: "M17 22l12 5M47 22l-12 5", stroke: "var(--page)", "stroke-width": 4, "stroke-linecap": "round" });   // scrunched brows
  add("ellipse", { cx: 32, cy: 45, rx: 10, ry: 9, fill: "var(--page)" });   // open, crying mouth
  showFace(svg, false);
  return svg;
}

export const show = (m, face, l) => { m.el.hidden = !l.on; m.set(l); showFace(face, faceShown(l)); };

// Returns a function that asks for the latest level; cb gets it, or { on: false } when there is no answer. One question at a time, so answers cannot pile up or arrive out of order.
export function levelAsker(cb) {
  let busy = false;
  return () => {
    if (busy) return;
    busy = true;
    api("/api/camera/level", undefined, 5000).catch(() => ({ on: false })).then((l) => { busy = false; cb(l); });
  };
}

// The same every second while active() is true. Returns a function that stops it.
export function watchLevels(cb, active = () => true) {
  const ask = levelAsker(cb), tick = () => { if (active()) ask(); };
  tick();
  const t = setInterval(tick, 1000);
  return () => clearInterval(t);
}
