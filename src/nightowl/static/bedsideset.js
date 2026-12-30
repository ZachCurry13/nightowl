import { make } from "./api.js";
import { activeName, COLORS, DIMS, ITEMS, LOOKS, LOOK_NAMES, ROTATIONS, isCover } from "./bedsideprefs.js";
import { draw as drawItems } from "./bedsideview.js";
import { meterBar } from "./metercard.js";

const SIZES = [["", ""], [1, "S"], [2, "M"], [3, "L"]];
const SAMPLE = { latest: { hr: 112, ox: 98, sleep_name: "deep" }, latest_age: 5, run: { minutes: 42 }, since_awake_min: 95, monitoring_min: 300, wakings: 1, skin: { now_f: 91.2, note: "about usual", delta_f: 0.3 }, state: "ok" };

// Things that make an OLED screen more likely to burn in, in plain words.
const risks = (look) => {
  const out = [], clock = look.items.find((i) => i.id === "clock");
  if (!look.drift) out.push("Drift is off, so the picture never moves.");
  if (look.bright > 80) out.push("Brightness above 80% wears an OLED faster; 30 to 55% is usually enough in a dark room.");
  if (clock && clock.on && clock.size === 3 && !look.clockDim) out.push("A large clock at full brightness never changes, which is the likeliest place to burn in. Try Dim the clock.");
  return out;
};

// The settings panel over the bedside screen. Every change applies at once and is saved, here and with the sign-in if that is on.
export function openSettings(prefs, getStatus, changed) {
  const panel = document.getElementById("b-set"), lights = meterBar(), sample = { cam: make("div", "", "Camera"), sound: make("div", "") };   // stand-ins for the small copy
  lights.set({ db: -40 }); lights.el.hidden = false; sample.sound.append(lights.el);
  const draw = () => {
    const chosen = prefs.forced || prefs.look, look = prefs.looks[chosen], box = make("div", "b-panel");
    const prevIn = make("div", "b-prev-in"), prev = make("div", "b-prev");
    prev.append(prevIn);
    const refresh = () => {   // a small copy of the real screen, with sample numbers if there are no real ones yet
      const s = getStatus(), real = s && s.latest && s.latest_age <= 180 && s.latest.hr != null;
      prevIn.style.setProperty("--k", look.scale / 100); prevIn.style.setProperty("--bright", look.bright / 100);
      drawItems(prevIn, look, real ? s : SAMPLE, true, { element: (id) => sample[id] });
    };
    const ch = (...a) => { changed(...a); refresh(); notes(); };
    const row = (label, ...kids) => { const r = make("div", "b-row"); r.append(make("b", "", label), ...kids); return r; };
    const chip = (text, on, fn) => { const b = make("button", "chip" + (on ? " on" : ""), text); b.onclick = () => { fn(); changed(); draw(); }; return b; };
    const check = (label, key, after) => {
      const cb = make("input"); cb.type = "checkbox"; cb.checked = look[key]; cb.onchange = () => { look[key] = cb.checked; ch(); after && draw(); };
      const l = make("label", "check"); l.append(label, cb); return l;
    };
    const note = make("p", "b-note"), notes = () => { const r = risks(look); note.textContent = r.length ? "Burn-in check: " + r.join(" ") : "Burn-in check: nothing stands out."; };

    box.append(prev, row("Look to edit", ...LOOKS.map((n) => chip(LOOK_NAMES[n], n === chosen, () => { if (prefs.forced) prefs.forced = n; else prefs.look = n; }))),
      make("p", "sub", "With camera is what Night opens in the full-screen camera. It shows the part of the picture you chose there."));
    const auto = make("input"); auto.type = "checkbox"; auto.checked = prefs.auto_cover;
    auto.onchange = () => { prefs.auto_cover = auto.checked; changed(); };
    const autoL = make("label", "check"); autoL.append("Use the Cover look on a small, nearly square screen (a guess, not checked on a real flip phone)", auto);
    box.append(autoL, make("p", "sub", `Showing now: ${LOOK_NAMES[activeName(prefs)]}${isCover() ? " (this screen looks like a cover screen)" : ""}`));
    box.append(row("Color", ...Object.keys(COLORS).map((c) => chip(c[0].toUpperCase() + c.slice(1), look.color === c, () => { look.color = c; }))));
    box.append(check("Color the sleep level by state (deep is dimmest, awake is brightest)", "stateColor"));

    const slider = (label, key, min, max, step, unit, peekable) => {
      const el = make("input"), val = make("span", "sub", `${look[key]}${unit}`);
      el.type = "range"; el.min = min; el.max = max; el.step = step; el.value = look[key];
      el.oninput = () => { look[key] = +el.value; val.textContent = `${look[key]}${unit}`; ch(); };
      if (peekable) {   // while the slider is held the panel turns see-through, so you watch the real screen change behind it
        const see = (on) => { panel.classList.toggle("peek", on); changed(); };
        for (const ev of ["pointerdown", "touchstart"]) el.addEventListener(ev, () => see(true), { passive: true });
        for (const ev of ["pointerup", "pointercancel", "touchend", "change", "blur"]) el.addEventListener(ev, () => see(false));
      }
      const r = row(label, el, val); if (peekable) r.classList.add("b-bright"); return r;
    };
    box.append(slider("Brightness", "bright", 20, 100, 5, "%", true), make("p", "sub", "An alert always shows at full brightness for two minutes, and a tap brightens the screen for a few seconds."));
    box.append(slider("Text size", "scale", 70, 140, 10, "%", false));
    box.append(row("Dim when nothing changes", ...DIMS.map(([v, t]) => chip(t, look.dim === v, () => { look.dim = v; }))));
    box.append(row("Rotate the screen", ...ROTATIONS.map(([v, t]) => chip(t, look.rot === v, () => { look.rot = v; }))));
    box.append(check("Drift the picture a few pixels now and then (protects an OLED screen)", "drift"));
    box.append(check("Quiet screen: only the sleep level until you tap", "peek"));
    box.append(check("In the quiet screen, show the clock too", "peekClock"));
    box.append(check("Full screen: hide the browser's bars (a tap brings it back if a swipe leaves it)", "full"));
    box.append(make("b", "", "Clock"), check("24-hour clock", "h24"), check("Show AM/PM", "ampm"), check("Dim the clock (it never changes, so it is the likeliest to burn in)", "clockDim"));
    box.append(make("b", "", "Items"), make("p", "sub", "Switch each on or off, pick a size, and move it up or down (top shows first)."));
    look.items.forEach((it, i) => {
      const cb = make("input"); cb.type = "checkbox"; cb.checked = it.on; cb.onchange = () => { it.on = cb.checked; ch(); };
      const l = make("label", "check"); l.append(ITEMS.find((x) => x.id === it.id).name, cb);
      const seg = make("div", "b-seg", ""); for (const [n, t] of SIZES.slice(1)) seg.append(chip(t, it.size === n, () => { it.size = n; }));
      const move = make("div", "b-seg", "");
      const up = chip("↑", false, () => { [look.items[i - 1], look.items[i]] = [look.items[i], look.items[i - 1]]; }), dn = chip("↓", false, () => { [look.items[i + 1], look.items[i]] = [look.items[i], look.items[i + 1]]; });
      up.setAttribute("aria-label", "Move up"); dn.setAttribute("aria-label", "Move down"); up.disabled = i === 0; dn.disabled = i === look.items.length - 1; move.append(up, dn);
      const card = make("div", "b-card"), r1 = make("div", "b-row"), r2 = make("div", "b-row"); r1.append(l); r2.append(seg, move); card.append(r1, r2); box.append(card);
    });
    const done = make("button", "primary", "Done"); done.onclick = () => { panel.hidden = true; changed(true); };
    box.append(note, done);
    panel.replaceChildren(box);
    refresh(); notes();
  };
  draw();
  panel.hidden = false;
}
