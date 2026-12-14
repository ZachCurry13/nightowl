import { $, api } from "./api.js";
import { saved } from "./store.js";

// Tabs, the More menu (phone), theme choice and sign-out.
export function setupNav(loaders, onShow) {
  const tabs = [...document.querySelectorAll("[data-tab]")], more = $("#more"), moreBtn = $("#more-btn");
  const extras = ["review", "signal", "device"];
  const closeMore = () => { more.hidden = true; moreBtn.setAttribute("aria-expanded", "false"); };
  let current = "live";
  function show(name) {
    current = name;
    tabs.forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
    moreBtn.classList.toggle("on", extras.includes(name));
    for (const id of Object.keys(loaders)) $("#" + id).hidden = id !== name;
    closeMore();
    onShow(name);
    loaders[name]().catch(() => {});
    scrollTo(0, 0);
  }
  tabs.forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));
  moreBtn.addEventListener("click", () => { more.hidden = !more.hidden; moreBtn.setAttribute("aria-expanded", String(!more.hidden)); });
  document.addEventListener("click", (e) => { if (!more.hidden && !more.contains(e.target) && !moreBtn.contains(e.target)) closeMore(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMore(); });

  const marks = () => document.querySelectorAll("[data-theme]").forEach((c) => c.classList.toggle("on", c.dataset.theme === window.nightowlTheme.get()));
  document.querySelectorAll("[data-theme]").forEach((c) => c.addEventListener("click", () => { window.nightowlTheme.set(c.dataset.theme); marks(); loaders[current]().catch(() => {}); }));   // charts read colors when drawn, so draw again
  marks();

  const signOut = async () => { saved.clear(); try { await api("/api/logout", {}); } catch { /* leave anyway */ } location.replace("/login"); };
  $("#signout").addEventListener("click", signOut);
  $("#signout-top").addEventListener("click", signOut);
  return show;
}
