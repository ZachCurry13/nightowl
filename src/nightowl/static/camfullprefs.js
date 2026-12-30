// The full-screen camera: what shows on top of the picture, and where the picture was moved to (the Night screen shows the same part of it).
import { savedView } from "./camview.js";
import { keep } from "./mine.js";
import { cleanView, coverZoom } from "./pan.js";

export const ITEMS = [["hr", "Heart rate"], ["ox", "Oxygen"], ["sleep", "Sleep state and time"], ["updated", "How long ago the reading was"], ["meter", "Sound meter and crying face"], ["camera", "Camera notes (position, movement)"], ["clock", "Clock"], ["alert", "Alerts"]];
const KEY = "nightowl-fullscreen";

export function loadFull() {
  let v = {};
  try { v = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { v = {}; }
  const items = Object.fromEntries(ITEMS.map(([k]) => [k, v.items ? v.items[k] !== false : true]));
  return { items, size: v.size === "small" ? "small" : "normal", stats: v.stats !== false, fit: v.fit === "fill" ? "fill" : "whole", view: { tall: cleanView(v.view?.tall), wide: cleanView(v.view?.wide) } };
}

export const saveFull = (p) => keep(KEY, JSON.stringify(p));

// Held upright and held sideways are remembered apart: they show very different parts of the picture.
export const held = () => (innerHeight > innerWidth ? "tall" : "wide");

// Where the picture goes on a stage of w by h. Until it has been moved here, that is the zoom and place chosen on Live, or filling the screen for someone who had chosen that in a version before 0.41.
export function viewFor(p, w, h, ratio, how = held()) {
  if (p.view[how]) return p.view[how];
  const live = savedView(), fill = p.fit === "fill", z = fill ? coverZoom(w, h, ratio) * 1.15 : live.z;   // a little more than filling it: the panel moves the middle up
  const middle = (at) => at + (0.5 - at) / z;   // Live zooms in on a point; here the view says what is in the middle
  return { z, x: middle(live.x), y: fill ? 0.5 : middle(live.y) };
}
