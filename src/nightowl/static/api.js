export const $ = (s) => document.querySelector(s);

export async function api(path, body) {
  const opts = body === undefined ? { cache: "no-store" }
    : { method: "POST", headers: { "Content-Type": "application/json", "X-NightOwl": "1" }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error((await r.text()) || String(r.status));
  return r.json();
}

export function make(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export const clockTime = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
export const clockOfNight = (min) => { // minutes after noon -> clock time
  const m = (720 + min) % 1440, h = Math.floor(m / 60);
  return `${((h + 11) % 12) + 1}:${String(Math.round(m % 60)).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};
