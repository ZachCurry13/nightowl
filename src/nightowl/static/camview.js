import { make } from "./api.js";
import { keep } from "./mine.js";

// Zoom and pan the camera picture on the page only. The camera is not touched, so zooming in just shows fewer pixels.
// The view (zoom 1 to 4, and which part is centered) is remembered, so the zoomed view is the default next time.
const KEY = "nightowl-cam-view", MAX = 4;
const load = () => { try { const v = JSON.parse(localStorage.getItem(KEY)); return { z: Math.min(MAX, Math.max(1, +v.z || 1)), x: Math.min(1, Math.max(0, +v.x)), y: Math.min(1, Math.max(0, +v.y)) }; } catch { return { z: 1, x: 0.5, y: 0.5 }; } };

export const savedView = load;

export function zoomable(img) {
  const box = make("div", ""), frame = make("div", ""), pic = make("div", ""), v = load(), save = () => keep(KEY, JSON.stringify(v));
  frame.style.cssText = "overflow:hidden;border-radius:12px;margin-top:8px;aspect-ratio:16/9;background:#000";
  pic.style.cssText = "position:relative;width:100%;height:100%;transform-origin:var(--ox) var(--oy)";   // around the picture, so live video laid over it moves along
  img.style.cssText = "width:100%;height:100%;object-fit:contain;display:block";
  let mv = null;   // the "Move picture" button (touch screens only)
  const draw = () => {
    pic.style.setProperty("--ox", `${v.x * 100}%`); pic.style.setProperty("--oy", `${v.y * 100}%`); pic.style.transform = `scale(${v.z})`;
    if (mv) { mv.disabled = v.z <= 1; if (mv.disabled && moving) mv.onclick(); }   // nothing to move while the whole picture shows
  };
  const set = (z) => { v.z = Math.min(MAX, Math.max(1, z)); draw(); save(); };
  // On a touch screen the picture fills the width, so a finger on it must scroll the page. Dragging the picture is switched on with the "Move picture" button.
  const touch = matchMedia("(pointer: coarse)").matches;
  let last = null, moving = !touch;
  const grab = () => { frame.style.touchAction = moving ? "none" : "pan-y"; frame.style.cursor = moving ? "grab" : ""; };
  frame.onpointerdown = (e) => { last = e; frame.setPointerCapture(e.pointerId); };
  frame.onpointerup = frame.onpointercancel = () => { last = null; };
  frame.onpointermove = (e) => {
    if (!last || v.z <= 1 || !moving) return;
    const r = frame.getBoundingClientRect();   // dragging moves the picture with the finger: the window moves the other way, by 1/zoom of the drag
    v.x = Math.min(1, Math.max(0, v.x - (e.clientX - last.clientX) / r.width / (v.z - 1)));
    v.y = Math.min(1, Math.max(0, v.y - (e.clientY - last.clientY) / r.height / (v.z - 1)));
    last = e; draw(); save();
  };
  const btn = (label, fn) => { const b = make("button", "chip", label); b.onclick = fn; return b; };
  const row = make("div", "row"); row.style.cssText = "flex-wrap:wrap;gap:8px;margin-top:8px";
  row.append(btn("Zoom in", () => set(v.z + 0.5)), btn("Zoom out", () => set(v.z - 0.5)), btn("Whole picture", () => { v.x = v.y = 0.5; set(1); }));
  if (touch) {
    mv = btn("Move picture", () => { moving = !moving; mv.textContent = moving ? "Done moving" : "Move picture"; mv.classList.toggle("on", moving); mv.setAttribute("aria-pressed", String(moving)); grab(); });
    mv.setAttribute("aria-pressed", "false"); row.append(mv);
  }
  pic.append(img); frame.append(pic); box.append(frame, row, make("p", "sub", touch ? "Zoom in, then press Move picture and drag it to put the baby in view. Otherwise a finger on the picture scrolls the page. This is remembered." : "Zoom in, then drag the picture to put the baby in view. This is remembered."));
  addEventListener("nightowl-mine", () => { Object.assign(v, load()); draw(); });   // chosen on another phone
  grab();
  draw();
  return box;
}
