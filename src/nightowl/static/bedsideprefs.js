// Bedside screen choices, saved on this device only (a different phone can look different).
export const ITEMS = [
  { id: "cam", name: "Camera picture" }, { id: "level", name: "Sleep level" }, { id: "since", name: "Time in this level" }, { id: "vals", name: "Heart rate and oxygen" }, { id: "sound", name: "Sound lights" },
  { id: "awake", name: "Last awake" }, { id: "mon", name: "Monitoring and wakings" }, { id: "skin", name: "Skin temperature" }, { id: "clock", name: "Clock" },
];
export const COLORS = { red: "redlight", amber: "amberlight", green: "greenlight", blue: "bluelight" };
export const LOOKS = ["Night", "Nap", "Cover", "Camera"];
export const LOOK_NAMES = { Night: "Night", Nap: "Nap", Cover: "Cover screen", Camera: "With camera" };   // "With camera" is what Night in the full-screen camera opens
export const ROTATIONS = [["0", "Off"], ["90", "Sideways, left"], ["270", "Sideways, right"], ["land", "Long side, always"]];
export const DIMS = [[0, "Never"], [60, "After 1 minute"], [300, "After 5 minutes"]];
const KEY = "nightowl-bedside-v1";

const items = (on, sizes) => ITEMS.map((i) => ({ id: i.id, on: on.includes(i.id), size: sizes[i.id] || 1 }));
const look = (over = {}) => ({ color: "red", bright: 55, dim: 60, drift: true, rot: "0", peek: false, peekClock: false, full: true, scale: 100, h24: false, ampm: true, clockDim: true, stateColor: true,
  items: items(["level", "since", "vals", "awake", "clock"], { level: 3, since: 2, vals: 2 }), ...over });
export const defaults = () => ({ look: "Night", auto_cover: true, looks: {
  Night: look(), Nap: look({ color: "amber", dim: 0 }), Cover: look({ items: items(["level", "since", "vals"], { level: 3, since: 2, vals: 2 }) }),
  Camera: look({ items: items(["cam", "level", "since", "vals", "sound", "clock"], { cam: 2, level: 3, since: 2, vals: 2 }) }) } });

// Keep only values we know; anything missing or odd falls back to the default, so an old or damaged copy can never break the screen.
function cleanLook(got, fallback) {
  const g = got && typeof got === "object" ? got : {}, out = { ...fallback };
  if (g.color in COLORS) out.color = g.color;
  if (Number.isFinite(g.bright)) out.bright = Math.min(100, Math.max(20, g.bright));
  if (DIMS.some(([v]) => v === g.dim)) out.dim = g.dim;
  if (typeof g.drift === "boolean") out.drift = g.drift;
  if (ROTATIONS.some(([v]) => v === g.rot)) out.rot = g.rot;
  if (typeof g.peek === "boolean") out.peek = g.peek;
  for (const k of ["full", "peekClock", "h24", "ampm", "clockDim", "stateColor"]) if (typeof g[k] === "boolean") out[k] = g[k];
  if (Number.isFinite(g.scale)) out.scale = Math.min(140, Math.max(70, g.scale));
  if (Array.isArray(g.items)) {
    const seen = new Set(), list = [];
    for (const i of g.items) if (i && ITEMS.some((x) => x.id === i.id) && !seen.has(i.id)) { seen.add(i.id); list.push({ id: i.id, on: i.on === true, size: [1, 2, 3].includes(i.size) ? i.size : 2 }); }
    for (const f of fallback.items) if (!seen.has(f.id)) list.push({ ...f, on: false });
    out.items = list;
  }
  return out;
}

export function load() {
  const d = defaults();
  try {
    const got = JSON.parse(localStorage.getItem(KEY) || "{}");
    if (LOOKS.includes(got.look)) d.look = got.look;
    if (typeof got.auto_cover === "boolean") d.auto_cover = got.auto_cover;
    for (const n of LOOKS) d.looks[n] = cleanLook(got.looks && got.looks[n], d.looks[n]);
  } catch { /* unreadable copy: use the defaults */ }
  return d;
}
export const save = ({ forced, ...p }) => { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* private mode: not saved */ } };

// A nearly square, small screen is taken to be a flip phone's cover screen (a guess: not checked on a real one).
export const isCover = () => Math.max(innerWidth, innerHeight) <= 520 && Math.min(innerWidth, innerHeight) / Math.max(innerWidth, innerHeight) >= 0.8;
// forced: a look for this time only (Night in the full-screen camera); it is never saved.
export const activeName = (p) => p.forced || (p.auto_cover && isCover() ? "Cover" : p.look);
export const current = (p) => p.looks[activeName(p)];
