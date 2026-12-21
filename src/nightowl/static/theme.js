// Theme choice, saved on this device. "" = the server's theme, "auto" = follow the phone, or "night" / "day".
// A classic script (not a module) so it runs before the page paints and avoids a flash of the wrong colors.
(function () {
  const KEY = "nightowl-theme";
  const get = () => { try { return localStorage.getItem(KEY) || ""; } catch { return ""; } };
  function apply() {
    const choice = get(), link = document.querySelector('link[href^="/themes/"]');
    if (!choice || !link) return;
    const name = choice === "auto" ? (matchMedia("(prefers-color-scheme: light)").matches ? "day" : "night") : choice;
    const now = link.getAttribute("href"), want = now.replace(/[^/]+$/, `${name}.css`);   // the same folder as the page's own theme: its address holds the release number
    if (now !== want) link.setAttribute("href", want);
  }
  window.nightowlTheme = { get, apply, set(c) { try { c ? localStorage.setItem(KEY, c) : localStorage.removeItem(KEY); } catch {} apply(); } };
  apply();
  matchMedia("(prefers-color-scheme: light)").addEventListener?.("change", apply);
})();
