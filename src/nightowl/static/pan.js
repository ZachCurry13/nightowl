// Moves and zooms a picture with the fingers or a mouse. A view says which point of the picture (x and y, 0 to 1) is in the middle of the stage and how big the picture is (z; 1 shows
// all of it). The picture's own edge may come into view, so any spot can be brought to the middle. Nothing in here knows about the camera.
const MAX = 8, SLOP = 8, TAP_MS = 400, DOUBLE_MS = 320, NEAR = 40;   // pixels a finger may wobble and still be tapping; how soon and how close a second tap counts as a double tap
const zoom = (z) => Math.min(MAX, Math.max(1, z)), part = (v) => (Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0.5);
export const cleanView = (v) => (v && Number.isFinite(v.z) ? { z: zoom(v.z), x: part(v.x), y: part(v.y) } : null);

// Where the picture goes on a stage of w by h pixels. ratio: the picture's width divided by its height; base: its width at zoom 1.
export function place(w, h, ratio, v) {
  const base = Math.min(w, h * ratio), width = base * v.z, height = width / ratio;
  return { base, width, height, left: w / 2 - v.x * width, top: h / 2 - v.y * height };
}
// The zoom at which the picture just covers the stage, and what lies under a panel of that many pixels as well.
export const coverZoom = (w, h, ratio, under = 0) => { const p = place(w, h, ratio, { z: 1, x: 0.5, y: 0.5 }); return zoom(Math.max(w / p.width, (h + 2 * under) / p.height)); };

// stage gets the fingers, pic is moved. ratio() and inset() are asked each time: inset is what is covered at the bottom of the stage, so "the middle" is the middle of what you can see.
// changed(view) is called when a move is finished, tapped() for a plain tap.
export function panZoom(stage, pic, { view, ratio, inset = () => 0, changed, tapped }) {
  let v = view, start = null, lastTap = null, settle = 0;
  const down = new Map();   // the fingers on the picture
  const box = () => { const r = stage.getBoundingClientRect(), under = inset(); return { l: r.left, t: r.top, w: r.width, h: Math.max(40, r.height - under), under }; };
  const at = (e) => { const b = box(); return { x: e.clientX - b.l, y: e.clientY - b.t }; };
  const middle = () => { const [a, b = a] = [...down.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, gap: Math.hypot(a.x - b.x, a.y - b.y) }; };

  function draw(glide = false) {
    const b = box(), p = place(b.w, b.h, ratio(), v);
    Object.assign(pic.style, { width: `${p.base}px`, height: `${p.base / ratio()}px`, transition: glide ? "transform .25s" : "none", transform: `translate(${p.left}px, ${p.top}px) scale(${v.z})` });
  }
  // The spot of the picture under `from` goes to `to`, at zoom z. This is dragging (same zoom), pinching and the wheel all in one.
  function carry(from, to, z) {
    const b = box(), p = place(b.w, b.h, ratio(), v), q = place(b.w, b.h, ratio(), { ...v, z: zoom(z) });
    v = cleanView({ z: zoom(z), x: (from.x - p.left) / p.width - (to.x - b.w / 2) / q.width, y: (from.y - p.top) / p.height - (to.y - b.h / 2) / q.height });
  }
  const set = (next, save = true) => { v = cleanView(next) || v; draw(save); if (save) changed(v); };   // save: someone asked for it, so it glides there and is remembered

  stage.onpointerdown = (e) => {
    if (e.button) return;   // only a finger or the main mouse button
    stage.setPointerCapture?.(e.pointerId);
    down.set(e.pointerId, at(e));
    start = down.size === 1 ? { ...at(e), t: e.timeStamp, moved: false } : { ...start, moved: true };
  };
  stage.onpointermove = (e) => {
    if (!down.has(e.pointerId)) return;
    const now = at(e), before = middle();
    if (!start.moved && Math.hypot(now.x - start.x, now.y - start.y) < SLOP) return;
    start.moved = true;
    down.set(e.pointerId, now);
    const after = middle();
    carry(before, after, before.gap > 20 ? (v.z * after.gap) / before.gap : v.z);
    draw();
  };
  const lift = (e, off = false) => {
    if (!down.delete(e.pointerId) || down.size) return;   // one of two fingers lifted: the other one goes on dragging
    if (start.moved) return changed(v);
    if (off || e.timeStamp - start.t > TAP_MS) return;
    const p = at(e), twice = lastTap && e.timeStamp - lastTap.t < DOUBLE_MS && Math.hypot(p.x - lastTap.x, p.y - lastTap.y) < NEAR, b = box();
    lastTap = twice ? null : { ...p, t: e.timeStamp };
    if (!twice) return tapped();
    carry(p, { x: b.w / 2, y: b.h / 2 }, Math.max(v.z, 2, coverZoom(b.w, b.h, ratio(), b.under)));   // a double tap brings that spot to the middle, big enough to fill the screen
    draw(true); changed(v);
  };
  stage.onpointerup = (e) => lift(e);
  stage.onpointercancel = (e) => lift(e, true);
  const later = () => { clearTimeout(settle); settle = setTimeout(() => changed(v), 400); };
  stage.onwheel = (e) => { e.preventDefault(); const p = at(e); carry(p, p, v.z * Math.exp(-e.deltaY / 500)); draw(); later(); };
  // The keyboard does the same: arrows move, + and - zoom. Returns whether the key was one of these.
  function key(name) {
    const b = box(), m = { x: b.w / 2, y: b.h / 2 }, step = { ArrowLeft: [40, 0], ArrowRight: [-40, 0], ArrowUp: [0, 40], ArrowDown: [0, -40] }[name], grow = { "+": 1.25, "=": 1.25, "-": 0.8 }[name];
    if (!step && !grow) return false;
    carry(m, step ? { x: m.x + step[0], y: m.y + step[1] } : m, grow ? v.z * grow : v.z);
    draw(); later();
    return true;
  }
  const whole = () => v.z < 1.02 && Math.abs(v.x - 0.5) < 0.02 && Math.abs(v.y - 0.5) < 0.02;
  return { draw, set, key, whole, cover: () => { const b = box(); return { z: coverZoom(b.w, b.h, ratio(), b.under), x: 0.5, y: 0.5 }; } };
}
