import { saved } from "./store.js";

export const $ = (s) => document.querySelector(s);

export async function api(path, body) {
  const opts = body === undefined ? { cache: "no-store" }
    : { method: "POST", headers: { "Content-Type": "application/json", "X-NightOwl": "1" }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  if (r.status === 401) { saved.clear(); location.replace("/login"); throw new Error("signed out"); }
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
export { clockOfNight } from "./format.js";
