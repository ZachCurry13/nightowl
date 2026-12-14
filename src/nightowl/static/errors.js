// Remembers the last few script errors on this page (for this browser session) so a problem report can include them.
const KEY = "nightowl-errors";

function push(text) {
  try {
    const list = JSON.parse(sessionStorage.getItem(KEY) || "[]");
    list.push(`${new Date().toISOString()} ${text}`.slice(0, 300));
    sessionStorage.setItem(KEY, JSON.stringify(list.slice(-5)));
  } catch { /* storage unavailable: skip */ }
}

window.addEventListener("error", (e) => push(`${e.message} (${(e.filename || "").split("/").pop()}:${e.lineno})`));
window.addEventListener("unhandledrejection", (e) => push(`promise: ${(e.reason && e.reason.message) || e.reason}`));

export function recentErrors() {
  try { return JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch { return []; }
}
