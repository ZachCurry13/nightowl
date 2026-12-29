import { saved } from "./store.js";

export const $ = (s) => document.querySelector(s);

let shortcut = null;   // home.js: the answer from the server's address on the home network, or null when there is none
export const setShortcut = (fn) => { shortcut = fn; };

// ms: give up after this long (for things asked again and again, where a late answer is worse than none).
export async function api(path, body, ms) {
  const opts = body === undefined ? { cache: "no-store" }
    : { method: "POST", headers: { "Content-Type": "application/json", "X-NightOwl": "1" }, body: JSON.stringify(body) };
  if (ms && AbortSignal.timeout) opts.signal = AbortSignal.timeout(ms);
  const r = (body === undefined && (await shortcut?.(path, ms))) || await fetch(path, opts);
  if (r.status === 401) { saved.clear(); location.replace("/login"); throw new Error("signed out"); }
  if (!r.ok) {
    const text = await r.text();   // a proxy error page is HTML: show a plain line instead of the page
    throw new Error(text && !/^\s*<(!doctype|html)/i.test(text) ? text : `The server did not answer properly (error ${r.status}). Try again in a minute.`);
  }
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
