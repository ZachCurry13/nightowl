// Bedside mode: big numbers on a dim red theme, screen kept on where the browser allows it.
import { $, api } from "./api.js";

let timer = null, lock = null;
const theme = () => document.querySelector('link[href^="/themes/"]');
let normal = null;

async function tick() {
  try {
    const s = await api("/api/status"), r = s.latest;
    $("#b-time").textContent = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    $("#b-vals").textContent = r && s.latest_age <= 180 && r.hr != null ? `${Math.round(r.hr)} bpm · ${Math.round(r.ox)}%` : "no reading";
    $("#b-note").textContent = r && r.alerts ? "Alert: check the Owlet app" : "";
  } catch { $("#b-vals").textContent = "can't reach NightOwl"; }
}

export async function startBedside() {
  normal = normal || theme().getAttribute("href");
  theme().setAttribute("href", "/themes/redlight.css");
  $("#bedside").hidden = false;
  try { lock = await navigator.wakeLock?.request("screen"); } catch { lock = null; } // needs https on most browsers
  await tick();
  timer = setInterval(tick, 15000);
}

export function stopBedside() {
  clearInterval(timer);
  $("#bedside").hidden = true;
  if (normal) theme().setAttribute("href", normal);
  lock?.release?.().catch(() => {});
}
$("#bedside-off").addEventListener("click", stopBedside);
