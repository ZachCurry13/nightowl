import { make } from "./api.js";
import { activeName, COLORS, DIMS, ITEMS, LOOKS, ROTATIONS, isCover } from "./bedsideprefs.js";

const SIZES = ["", "Small", "Medium", "Large"];

// The settings panel over the bedside screen. Every change applies at once and is saved on this device.
export function openSettings(prefs, changed) {
  const panel = document.getElementById("b-set");
  const draw = () => {
    const look = prefs.looks[prefs.look], box = make("div", "b-panel");
    const row = (label, ...kids) => { const r = make("div", "b-row"); r.append(make("b", "", label), ...kids); return r; };
    const chip = (text, on, fn) => { const b = make("button", "chip" + (on ? " on" : ""), text); b.onclick = () => { fn(); changed(); draw(); }; return b; };
    box.append(row("Look to edit", ...LOOKS.map((n) => chip(n === "Cover" ? "Cover screen" : n, n === prefs.look, () => { prefs.look = n; }))));
    const auto = make("input"); auto.type = "checkbox"; auto.checked = prefs.auto_cover;
    auto.onchange = () => { prefs.auto_cover = auto.checked; changed(); };
    const autoL = make("label", "check"); autoL.append("Use the Cover look on a small, nearly square screen (a guess, not checked on a real flip phone)", auto);
    box.append(autoL, make("p", "sub", `Showing now: ${activeName(prefs) === "Cover" ? "Cover screen" : activeName(prefs)}${isCover() ? " (this screen looks like a cover screen)" : ""}`));
    box.append(row("Color", ...Object.keys(COLORS).map((c) => chip(c[0].toUpperCase() + c.slice(1), look.color === c, () => { look.color = c; }))));
    const br = make("input"), pct = make("span", "sub", `${look.bright}%`);
    br.type = "range"; br.min = 20; br.max = 100; br.step = 5; br.value = look.bright;
    br.oninput = () => { look.bright = +br.value; pct.textContent = `${look.bright}%`; changed(); };
    // While the slider is held, the panel turns see-through so you watch the real screen change behind it (the panel covers it otherwise).
    const see = (on) => { panel.classList.toggle("peek", on); changed(); };
    for (const ev of ["pointerdown", "touchstart"]) br.addEventListener(ev, () => see(true), { passive: true });
    for (const ev of ["pointerup", "pointercancel", "touchend", "change", "blur"]) br.addEventListener(ev, () => see(false));
    const brRow = row("Brightness", br, pct); brRow.classList.add("b-bright");
    box.append(brRow, make("p", "sub", "An alert always shows at full brightness, and a tap brightens the screen for a few seconds."));
    box.append(row("Dim when nothing changes", ...DIMS.map(([v, t]) => chip(t, look.dim === v, () => { look.dim = v; }))));
    box.append(row("Rotate the screen", ...ROTATIONS.map(([v, t]) => chip(t, look.rot === v, () => { look.rot = v; }))));
    const drift = make("input"); drift.type = "checkbox"; drift.checked = look.drift; drift.onchange = () => { look.drift = drift.checked; changed(); };
    const dl = make("label", "check"); dl.append("Drift the picture a few pixels now and then (protects an OLED screen)", drift);
    const peek = make("input"); peek.type = "checkbox"; peek.checked = look.peek; peek.onchange = () => { look.peek = peek.checked; changed(); };
    const pl = make("label", "check"); pl.append("Quiet screen: only the sleep level, until you tap", peek);
    const full = make("input"); full.type = "checkbox"; full.checked = look.full; full.onchange = () => { look.full = full.checked; changed(); };
    const fl = make("label", "check"); fl.append("Full screen: hide the browser's bars (a tap brings it back if a swipe leaves it)", full);
    box.append(dl, pl, fl, make("b", "", "Items"), make("p", "sub", "Switch on, size, and order (top shows first)."));
    look.items.forEach((it, i) => {
      const r = make("div", "b-row"), cb = make("input"); cb.type = "checkbox"; cb.checked = it.on; cb.onchange = () => { it.on = cb.checked; changed(); };
      const l = make("label", "check"); l.append(ITEMS.find((x) => x.id === it.id).name, cb); r.append(l);
      for (const n of [1, 2, 3]) r.append(chip(SIZES[n], it.size === n, () => { it.size = n; }));
      const up = chip("Up", false, () => { [look.items[i - 1], look.items[i]] = [look.items[i], look.items[i - 1]]; }), dn = chip("Down", false, () => { [look.items[i + 1], look.items[i]] = [look.items[i], look.items[i + 1]]; });
      up.disabled = i === 0; dn.disabled = i === look.items.length - 1; r.append(up, dn); box.append(r);
    });
    const done = make("button", "primary", "Done"); done.onclick = () => { panel.hidden = true; changed(true); };
    box.append(done);
    panel.replaceChildren(box);
  };
  draw();
  panel.hidden = false;
}
