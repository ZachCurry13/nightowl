// Theme choice (saved by mine.js). "" = the server's theme, "auto" = follow the phone, or "night" / "day".
// A classic script (not a module) so it runs before the page paints and avoids a flash of the wrong colors.
(function () {
  const KEY = "nightowl-theme";
  const get = () => { try { const c = localStorage.getItem(KEY); return ["auto", "night", "day"].includes(c) ? c : ""; } catch { return ""; } };
  let first = "";   // the page's own theme
  function apply() {
    const choice = get(), link = document.querySelector('link[href^="/themes/"]');
    if (!link) return;
    const now = link.getAttribute("href"); first = first || now;
    const name = choice === "auto" ? (matchMedia("(prefers-color-scheme: light)").matches ? "day" : "night") : choice || first.match(/([^/]+)\.css$/)[1];
    const want = now.replace(/[^/]+$/, `${name}.css`);   // the same folder as the page's own theme: its address holds the release number
    if (now !== want) link.setAttribute("href", want);
  }
  window.nightowlTheme = { get, apply };
  apply();
  matchMedia("(prefers-color-scheme: light)").addEventListener?.("change", apply);
})();
