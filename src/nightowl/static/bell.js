import { $, api, make } from "./api.js";

// The bell: notices NightOwl wrote down, newest first. Opening the list marks them seen.
export async function refreshBell() {
  const { notices, unseen } = await api("/api/notices"), badge = $("#bell-count");
  badge.textContent = unseen; badge.hidden = !unseen;
  return notices;
}

export function setupBell() {
  const btn = $("#bell"), box = $("#bell-list");
  btn.addEventListener("click", async () => {
    box.hidden = !box.hidden;
    if (box.hidden) return;
    const notices = await refreshBell();
    box.replaceChildren(make("b", "", "Notices"), ...(notices.length ? notices.map((n) => make("p", n.seen ? "sub" : "", `${new Date(n.ts * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })} · ${n.text}`)) : [make("p", "sub", "Nothing to report.")]));
    await api("/api/notices/seen", {}); $("#bell-count").hidden = true;
  });
  refreshBell().catch(() => {});
  setInterval(() => refreshBell().catch(() => {}), 60000);
}
