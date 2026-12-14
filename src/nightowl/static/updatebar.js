import { api, make } from "./api.js";

// If the server has been updated since this page loaded, say so at the bottom. Reload fetches the new page (pages are never cached).
const loaded = document.querySelector('meta[name="nightowl-version"]')?.content;

async function check() {
  if (!loaded || document.getElementById("update-bar")) return;
  try {
    const s = await api("/api/status");
    if (!s.version || s.version === loaded) return;
    const bar = make("div", "update-bar"), reload = make("button", "primary", "Reload");
    bar.id = "update-bar"; bar.setAttribute("role", "status");
    reload.onclick = () => location.reload();
    bar.append(make("span", "", `A new version (${s.version}) is available.`), reload);
    document.body.append(bar);
  } catch { /* offline or signed out: try again later */ }
}

export function watchForUpdates() {
  setInterval(check, 5 * 60 * 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) check(); });
}
