import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";
import { button, fail, row, setup } from "./camsetup.js";
import { ITEMS, loadFull, saveFull } from "./camfullprefs.js";
import { movementTuning } from "./camtest.js";
import { pictureCheck } from "./campicturecheck.js";
import { cryCard } from "./camcry.js";

// Settings, Camera tab: every camera switch lives here. Live only shows the picture.
const plain = (title, ...nodes) => { const c = make("div", "card"); c.append(make("h2", "", title), ...nodes); return c; };
const help = (text) => make("p", "sub", text);

function toggle(label, on, note, fn) {
  const t = make("button", "tg" + (on ? " on" : "")), box = make("div", "sw"), text = make("div", "");
  t.setAttribute("role", "switch"); t.setAttribute("aria-checked", String(on)); t.setAttribute("aria-label", label);
  t.onclick = () => fn(!on);
  text.append(make("b", "", label), make("div", "sub", note));
  box.append(text, t);
  return box;
}

// How the camera's word lines up with the sock's position code; counts only, not proof of either.
function compareBox(d) {
  const box = make("div", "");
  if (d.ai) api("/api/camera/positions").then((p) => {
    const lines = Object.entries(p.poses).map(([pose, codes]) => `Camera said ${pose} (${codes.reduce((a, [, n]) => a + n, 0)}): sock code ${codes.map(([c, n]) => `${c}${p.labels[c] ? ` (${p.labels[c]})` : ""} x${n}`).join(", ")}`);
    box.append(help(lines.length ? `Last 14 days. ${lines.join(". ")}.` : "No position checks with a sock reading yet."));
  }).catch(() => {});
  return box;
}

// What shows on top of the full-screen camera.
function fullCard(reload) {
  const p = loadFull(), on = ITEMS.filter(([k]) => p.items[k]).length;
  const change = (fn) => { fn(); saveFull(p); reload(); };
  const small = toggle("Small stats", p.size === "small", "Just one line in a corner (heart rate, oxygen, sleep) so the picture is nearly all you see.", (v) => change(() => { p.size = v ? "small" : "normal"; }));
  return fold(plain("Full screen view", help("Open it with Full screen on the Live camera card. Drag the picture to move it, pinch to zoom, or double-tap a spot to bring it to the middle; it stays where you put it. Tap once for the buttons: Listen, Night, Whole picture, Hide numbers and Exit. The floating window (Float over apps) shows the same things."),
    ...ITEMS.map(([k, label]) => toggle(label, p.items[k], "", (v) => change(() => { p.items[k] = v; }))), small), `${on} of ${ITEMS.length} shown${p.size === "small" ? ", small" : ""}`);
}

// Optional: tell another system (for example a UniFi alarm trigger) when a baby is in the crib or it is empty. Needs the position check.
function webhookCard(d, reload) {
  const url = make("input"), key = make("input");
  url.value = d.hook || ""; url.placeholder = "http://... (on your network)"; key.type = "password"; key.autocomplete = "off"; key.placeholder = d.has_hook_key ? "Key saved. Type a new one to replace it" : "Webhook key (optional)";
  const save = button("Save webhook", () => api("/api/camera/settings", { hook: url.value, ...(key.value ? { hook_key: key.value } : {}) }).then(() => { toast("Saved"); reload(); }).catch(fail));
  saveOnChange(save, url, key);
  return fold(plain("Webhook (UniFi and others)", help("Sends baby_in_crib or crib_empty once two checks in a row agree. Needs the position check turned on. Empty means off."), field("Webhook address", url), field("Webhook key (optional)", key), row(save)), d.hook ? "Set" : "Not set");
}

// Returns the cards for the tab and the color of its status dot (null, "good" or "warn").
export function cameraTab(d, reload, canNotify = true) {
  const set = (o) => api("/api/camera/settings", o).then(() => { toast("Saved"); return reload(); }).catch(fail);
  const status = !d.host ? "Not set up" : !d.on ? "Not finished" : d.paused ? "Paused" : d.reason === "charger" ? "Paused on the charger" : d.error ? `Problem: ${d.error}` : d.trouble.length ? `On. ${d.trouble.join(" ")}` : "On";
  const dot = !d.on ? null : d.error || d.trouble.length ? "warn" : "good";
  const main = plain("Camera");
  if (!d.on) {
    const box = make("div", ""), flow = setup(box, reload);
    main.append(help("Optional. Pictures stay on your network and are not saved."), box);
    d.host ? flow.signIn(d.host) : flow.find();
    const open = fold(main, status);
    open.classList.add("open");   // nothing else to show yet, so the setup steps start visible
    open.querySelector(".fold-head").setAttribute("aria-expanded", "true");
    return { cards: [open], dot };
  }
  main.append(help(`Camera at ${d.host}`), toggle("Pause now", d.paused, "Nothing is fetched or noted until you turn it back on.", (v) => set({ paused: v })),
    row(button("Change camera or sign in again", () => confirm("Forget this camera and its password, then set it up again?") && api("/api/camera/remove", {}).then(reload).catch(fail))));
  const cards = [fold(main, status)];
  if (d.rtsp) cards.push(fold(plain("Picture and stream", toggle("Live video at home", d.live_on, "Real video instead of a picture every few seconds, on phones that reach NightOwl straight over the home network (Access: At home, straight to the server). Away from home you still get pictures. It uses more of the phone's battery and of the camera's Wi-Fi.", (v) => set({ live: v })), ...(d.can_small ? [toggle("Use the smaller stream", d.small, d.small ? "Lighter on the camera and its Wi-Fi, but lower resolution: a zoomed-in picture looks blocky." : "NightOwl pulls the main stream. If the camera struggles, the smaller stream is lighter on it and its Wi-Fi.", (v) => set({ small: v }))] : [])), `${d.small ? "Smaller stream" : "Main stream"}${d.live_on ? " · live video at home" : ""}`));
  const src = !d.motion ? "Off" : d.motion_source === "camera" ? "Camera's own events" : "Comparing pictures";
  cards.push(fold(plain("Movement and sound", toggle("Watch for movement and sound", d.motion, "Needs ffmpeg" + (d.ffmpeg ? "" : ", which is missing from this install."), (v) => set({ motion: v })),
    toggle("Live sound meter and crying face", d.meter, "Five lights that follow the camera's sound, and a face when crying is heard (needs Crying detection). NightOwl listens to the camera only while a page is open on Live, Full screen or the floating window.", (v) => set({ meter: v })),
    toggle("Use the camera's own movement events", d.onvif, "If they do not work, NightOwl compares pictures instead.", (v) => set({ onvif: v })),
    help(d.motion ? (d.motion_source === "camera" ? "Right now: movement comes from the camera's own events." : `Right now: movement is found by comparing pictures${d.onvif ? `, because the camera's events did not work yet${d.motion_error ? ` (${d.motion_error})` : ""}` : ""}.`) : ""), ...movementTuning(d, set)), src));
  cards.push(fold(cryCard(d, toggle, set, plain, canNotify), d.cry ? "On" : "Off"));
  cards.push(fold(plain("Position check (local AI)", toggle("Check the baby's position", d.ai, "Uses your own AI server only. Answers are guesses: compare with what you see.", (v) => set({ ai: v })),
    help(d.ai && !d.ai_server ? "AI is on but no AI server is chosen yet (Insights, AI)." : d.ai ? `Uses the "${d.ai_model}" model, which must be able to read pictures.` : ""), compareBox(d), ...pictureCheck(d, toggle, set)), d.ai ? "On" : "Off"));
  cards.push(fold(plain("Pause rules", toggle("Pause while the sock is on the charger", d.charger_pause, "Nothing is fetched while the sock is charging; it starts again by itself.", (v) => set({ charger_pause: v }))), d.charger_pause ? "Pause on charger: On" : "Pause on charger: Off"));
  cards.push(fullCard(reload), webhookCard(d, reload));
  const danger = plain("Danger zone", help("Forgets the camera and its password. Pictures are never saved, so nothing else is lost."),
    row(button("Remove camera", () => confirm("Remove the camera and forget its password?") && api("/api/camera/remove", {}).then(reload).catch(fail))));
  danger.classList.add("danger");
  return { cards: [...cards, danger], dot };
}
