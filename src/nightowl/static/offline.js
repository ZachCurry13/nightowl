// The offline copy of the app (see sw.js). Needs https (or localhost) and one visit while online. Turned off by setting "nightowl-offline" to "off" on this device.
const KEY = "nightowl-offline";
export const offlineOn = () => localStorage.getItem(KEY) !== "off";
export const offlineSupported = () => "serviceWorker" in navigator && window.isSecureContext;

async function worker() {
  const reg = await navigator.serviceWorker.register("/sw.js");
  return reg.active || reg.waiting || reg.installing;
}

// Registers the worker at start. The off switch is remembered by the worker too, so it also holds when this device is offline.
export async function startOffline() {
  if (!offlineSupported()) return;
  try { const w = await worker(); if (w && !offlineOn()) w.postMessage({ type: "offline", on: false }); } catch { /* the page works without it */ }
}

export async function setOffline(on) {
  localStorage.setItem(KEY, on ? "on" : "off");
  const w = await worker();
  if (w) w.postMessage({ type: "offline", on });
}

export async function copyState() {
  if (!offlineSupported()) return "none";
  for (const k of await caches.keys()) if (k.startsWith("nightowl-") && k !== "nightowl-off" && await (await caches.open(k)).match("/")) return "saved";   // the page itself must be in it
  return "empty";
}
