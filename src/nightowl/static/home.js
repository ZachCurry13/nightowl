// At home, straight to the server. This page keeps its own (outside) address, but asks the server's address on the home network for numbers, pictures and sound for as long as that one answers.
// It is switched on for each phone in Settings, Access, because the browser asks the person once whether this page may reach devices on their network.
import { api, setShortcut } from "./api.js";

const ON = "nightowl-home", PASS = "nightowl-home-pass", HELLO_MS = 1500, READ_MS = 6000, STREAM_MS = 12000, SOON_MS = 5000, AGAIN_MS = 60000;
let home = null, looked = 0;

const get = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
export const isOn = () => get(ON) === "1";
export const isDirect = () => !!home;
// Browsers let an https page ask a plain http address on the home network only when it says so up front.
const how = () => ({ credentials: "omit", ...(location.protocol === "https:" ? { targetAddressSpace: "local" } : {}) });

// Is this same server also here, on the network this phone is on now? Something else may have its address elsewhere, so it must first give the right answer to a question; only then does it get the pass.
async function look(ms = HELLO_MS) {
  looked = Date.now();
  let p = null;
  try { p = await api("/api/home/pass", {}, 8000); localStorage.setItem(PASS, JSON.stringify(p)); }
  catch { try { p = JSON.parse(get(PASS)); } catch { /* none */ } }   // no internet: the last pass still works at home for some hours
  if (!p?.url || p.url === location.origin || p.ends * 1000 < Date.now()) { home = null; return false; }
  try {
    const r = await fetch(`${p.url}/api/home/hello?n=${p.nonce}`, { ...how(), signal: AbortSignal.timeout(ms) });
    home = (await r.json()).proof === p.proof ? p : null;
  } catch { home = null; }
  return !!home;
}

// The answer from the server at home, or null: then ask the usual way. A stream (sound, video) is handed over as soon as it begins; a camera that is slow to begin says nothing about being at home.
export async function viaHome(path, ms = READ_MS, stream = false) {
  const at = home;
  if (!at?.reads.includes(path.split("?")[0])) return null;
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), stream ? STREAM_MS : Math.min(ms, READ_MS));
  try {
    const r = await fetch(at.url + path, { ...how(), headers: { Authorization: `Bearer ${at.token}` }, signal: ctl.signal });
    if (r.status < 500 && r.status !== 401) return stream ? r : new Response(await r.blob(), { status: r.status, headers: r.headers });
  } catch { /* left the house, or the server restarts */ } finally { clearTimeout(timer); }
  if (home === at && !stream) { home = null; setTimeout(() => again(0), SOON_MS); }
  return null;
}

const again = (wait) => { if (isOn() && !home && !document.hidden && Date.now() - looked > wait) look(); };

export function watchHome() {
  setShortcut(viaHome);
  if (isOn()) look();
  setInterval(() => again(AGAIN_MS), 10000);
  document.addEventListener("visibilitychange", () => again(SOON_MS));
  navigator.connection?.addEventListener?.("change", () => setTimeout(() => again(0), 1500));   // for example back on the Wi-Fi
}

// From a tap in Settings: this is when the browser asks, so there is time to answer.
export async function tryHome() {
  const ok = await look(60000);
  if (ok) { localStorage.setItem(ON, "1"); localStorage.removeItem("nightowl-local"); }   // the bar that offered the home address is not needed any more
  return ok;
}
export function homeOff() { home = null; localStorage.removeItem(ON); localStorage.removeItem(PASS); }
