// The choices that belong to a person, not to a phone: camera zoom and place, full-screen choices, Bedside looks and colors. This device keeps a copy, so the screens never wait for it;
// the server keeps one per sign-in, so another phone, or the other address of the same NightOwl, looks the same. What was changed last wins.
import { api } from "./api.js";

export const MINE = ["nightowl-cam-view", "nightowl-fullscreen", "nightowl-bedside-v1", "nightowl-theme"];
const KEY = "nightowl-mine", WAIT_MS = 1500, AGAIN_MS = 60000;
let me = null, timer = null, asked = 0;

const stored = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const store = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode: not kept */ } };
// who: the number of the person this device's copy belongs to. changed: what the server does not know yet.
const read = () => { try { const s = JSON.parse(stored(KEY)); return { who: s.who, changed: MINE.filter((k) => s.changed.includes(k)) }; } catch { return { who: null, changed: [] }; } };
const write = (s) => store(KEY, JSON.stringify(s));

// Save a choice here, and on the server a moment later.
export function keep(key, value) {
  if (stored(key) === value) return;
  store(key, value);
  const s = read();
  write({ ...s, changed: [...new Set([...s.changed, key])] });
  clearTimeout(timer); timer = setTimeout(send, WAIT_MS);
}

async function send() {
  if (!me?.keep) return;
  for (const key of read().changed) {
    const value = stored(key);
    if (value !== null) try { await api("/api/me/choices", { key, value }); } catch { return; }   // it is tried again the next time the page is opened
    const s = read();
    if (stored(key) === value) write({ ...s, changed: s.changed.filter((k) => k !== key) });   // unless it was changed again in the meantime
  }
}

// Get what the server has. What was changed here and not sent yet stays; what the server does not have yet is sent.
async function fetchMine() {
  asked = Date.now();
  me = await api("/api/me", undefined, 15000);
  const s = read(), known = s.who === me.id, changed = known ? s.changed : [];
  if (!known) followPhone();
  if (!me.keep) return write({ who: me.id, changed });
  let news = false;
  const todo = MINE.filter((k) => {
    const theirs = me.choices[k], here = stored(k);
    if (theirs === undefined || changed.includes(k)) return here !== null;
    if (theirs !== here) { store(k, theirs); news = true; }
    return false;
  });
  write({ who: me.id, changed: todo });
  if (news) dispatchEvent(new Event("nightowl-mine"));   // the screens that are open take it over
  await send();
}

// Someone else signed in on this phone: its notifications are theirs from now on.
function followPhone() {
  navigator.serviceWorker?.getRegistration?.().then((r) => r?.pushManager?.getSubscription()).then((sub) => sub && api("/api/push/subscribe", sub.toJSON())).catch(() => {});
}

export function watchMine() {
  fetchMine().catch(() => {});
  document.addEventListener("visibilitychange", () => { if (!document.hidden && Date.now() - asked > AGAIN_MS) fetchMine().catch(() => {}); });
}

// For the account from the settings file: start keeping its choices, beginning with how it looks on this device.
export async function keepWithSignIn(on) {
  await api("/api/me/keep", { on });
  write({ ...read(), changed: on ? MINE.filter((k) => stored(k) !== null) : [] });
  await fetchMine();
}
