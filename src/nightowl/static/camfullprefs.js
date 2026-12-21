// What shows on top of the full-screen camera. Kept on this device only, so each phone can choose its own.
export const ITEMS = [["hr", "Heart rate"], ["ox", "Oxygen"], ["sleep", "Sleep state and time"], ["updated", "How long ago the reading was"], ["meter", "Sound meter and crying face"], ["camera", "Camera notes (position, movement)"], ["clock", "Clock"], ["alert", "Alerts"]];
const KEY = "nightowl-fullscreen";

export function loadFull() {
  let v = {};
  try { v = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { v = {}; }
  const items = Object.fromEntries(ITEMS.map(([k]) => [k, v.items ? v.items[k] !== false : true]));
  return { items, size: v.size === "small" ? "small" : "normal", stats: v.stats !== false, fit: v.fit === "fill" ? "fill" : "whole" };
}

export function saveFull(p) { localStorage.setItem(KEY, JSON.stringify(p)); }
