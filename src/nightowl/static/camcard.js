import { api, clockTime, make } from "./api.js";
import { toast } from "./fold.js";
import { zoomable } from "./camview.js";

// Camera card: find it, sign in (it is added as soon as a picture comes back), then it shows a live picture and switches. Everything stays on your network.
const row = (...items) => { const r = make("div", "row"); r.style.cssText = "flex-wrap:wrap;gap:8px;margin-top:8px"; r.append(...items); return r; };
const button = (label, fn, cls = "chip") => { const b = make("button", cls, label); b.onclick = fn; return b; };
const field = (label, type = "text") => { const i = make("input", ""); i.type = type; i.placeholder = label; i.setAttribute("aria-label", label); i.autocomplete = "off"; i.style.cssText = "width:100%;margin-top:8px"; return i; };
const fail = (e) => toast(e.message || "Something went wrong");
const picture = () => { const i = make("img", ""); i.alt = "Camera picture"; i.style.cssText = "width:100%;max-height:60vh;object-fit:contain;border-radius:12px;margin-top:8px"; i.src = `/api/camera/picture?t=${Date.now()}`; i.onerror = () => { i.alt = "No picture right now"; }; return i; };

export function camCard() {
  const card = make("div", "card"), body = make("div", ""), title = make("h2", "", "Camera");
  card.append(title, make("p", "sub", "Optional. Pictures stay on your network and are not saved."), body);
  let timer = null, onScreen = true;
  new IntersectionObserver(([e]) => { onScreen = e.isIntersecting; }).observe(card);   // pictures are only fetched while the card can be seen: each one costs the camera
  const stop = () => { clearInterval(timer); timer = null; };
  const show = (...nodes) => { stop(); quiet(); body.replaceChildren(...nodes); };

  function find() {
    const list = make("div", "");
    show(make("p", "sub", "Looking for cameras on your network..."));
    api("/api/camera/find", {}).then((d) => {
      list.append(make("p", "sub", d.found.length ? "Found on your network:" : d.hint));
      for (const c of d.found) list.append(row(make("span", "", `${c.name} (${c.host})`), button("Use", () => signIn(c.host), "chip")));
      const host = field("Camera address, for example 192.168.1.30");
      list.append(make("p", "sub", d.found.length ? "Not listed? Type its address:" : ""), host, row(button("Next", () => host.value.trim() && signIn(host.value.trim()))));
      show(list);
    }).catch((e) => { fail(e); show(button("Try again", find)); });
  }

  function signIn(host) {
    const user = field("Camera username"), pass = field("Camera password", "password");
    const msg = make("p", "sub", "Use the camera's own username and password (set when you installed it or in its own app).");
    const go = button("Connect", () => {
      go.disabled = true; msg.textContent = "Connecting and trying the usual stream addresses...";
      api("/api/camera/connect", { host, user: user.value, pass: pass.value }).then((d) => { toast(d.sound ? "Camera added. Picture and sound work." : "Camera added. Sound was not found, so loud-noise notes will not work."); load(); }).catch((e) => { go.disabled = false; msg.textContent = e.message; });
    });
    show(make("p", "sub", `Camera at ${host}`), user, pass, msg, row(go, button("Back", find, "link")));
  }

  // Live sound: a few seconds behind, up to 30 minutes at a time. It stops when the card redraws or this page closes.
  let audio = null, listenBtn = null;
  function quiet() { if (audio) { audio.onerror = audio.onended = null; audio.pause(); audio.removeAttribute("src"); audio.load(); audio = null; } if (listenBtn) listenBtn.textContent = "Listen"; }
  addEventListener("pagehide", quiet);
  function listenButton() {
    listenBtn = button("Listen", () => {
      if (audio) return quiet();
      audio = new Audio(`/api/camera/sound?t=${Date.now()}`);
      audio.onerror = audio.onended = () => { toast("No sound from the camera right now"); quiet(); };
      audio.play().catch(() => { toast("The browser would not play the sound"); quiet(); });
      listenBtn.textContent = "Stop listening";
    });
    return listenBtn;
  }

  function live(d) {
    const img = d.reason ? null : picture(), view = img && zoomable(img), note = make("p", "sub", d.reason === "paused" ? "Camera is paused. Nothing is fetched or noted." : d.reason === "charger" ? "Paused while the sock is on the charger. It starts again by itself when the sock is off the charger." : d.error || "");
    const flip = (key, label, on) => button(`${label}: ${on ? "On" : "Off"}`, () => api("/api/camera/settings", { [key]: !on }).then(load).catch(fail));
    const last = Object.entries(d.last).filter(([, v]) => v).map(([k, v]) => `${{ motion: "movement", sound: "loud sound", pose: "position" }[k]} at ${clockTime(v.ts)}${k === "pose" ? `: ${v.value}` : ""}`);
    const help = [];
    if (d.motion) help.push(d.motion_source === "camera" ? "Movement comes from the camera's own events." : `Movement is found by comparing pictures${d.onvif ? `, because the camera's events did not work yet${d.motion_error ? ` (${d.motion_error})` : ""}` : ""}.`);
    if (d.can_small) help.push(d.small ? "NightOwl pulls the camera's smaller stream: lighter on the camera and its Wi-Fi, but lower resolution, so a zoomed-in picture looks blocky." : "NightOwl pulls the main stream. If the camera struggles, the smaller stream is lighter on it (lower resolution).");
    if (!d.ffmpeg) help.push("Movement and sound need ffmpeg, which is missing from this install.");
    if (d.ai && !d.ai_server) help.push("AI is on but no AI server is chosen yet (Insights, AI).");
    if (d.ai) help.push(`The position check uses the "${d.ai_model}" model on your own AI server and needs a model that can read pictures. Its answers are guesses: compare them with what you see.`);
    show(...(view ? [view] : []), note, make("p", "sub", last.length ? `Latest: ${last.join("; ")}.` : "Nothing noticed yet."),
      row(button(d.paused ? "Turn camera on" : "Pause camera", () => api("/api/camera/settings", { paused: !d.paused }).then(load).catch(fail)), ...(d.rtsp && !d.reason ? [listenButton()] : [])),
      row(flip("charger_pause", "Pause while the sock is on the charger", d.charger_pause), flip("motion", "Watch for movement and sound", d.motion), flip("onvif", "Use the camera's own movement events", d.onvif),
      ...(d.can_small ? [button(`Use the smaller stream: ${d.small ? "On" : "Off"}`, () => api("/api/camera/settings", { small: !d.small }).then(load).catch(fail))] : []), flip("ai", "Check his position (local AI)", d.ai)),
      make("p", "sub", help.join(" ")), hookRow(d), compareBox(d),
      row(button("Remove camera", () => confirm("Remove the camera and forget its password?") && api("/api/camera/remove", {}).then(load).catch(fail), "link")));
    timer = setInterval(() => {   // keep the picture fresh, and re-draw if the camera paused or resumed by itself
      if (document.hidden || !card.offsetParent || !onScreen) return;
      api("/api/camera").then((n) => (n.reason !== d.reason ? load() : img && (img.src = `/api/camera/picture?t=${Date.now()}`))).catch(() => {});
    }, 5000);
  }

  // Optional: tell another system (for example a UniFi alarm trigger) when a baby is in the crib or it is empty. Needs the position check.
  function hookRow(d) {
    const url = field("Webhook address (optional, on your network)"), key = field("Webhook key (optional)", "password");
    url.value = d.hook || ""; key.placeholder = d.has_hook_key ? "Key saved. Type a new one to replace it" : "Webhook key (optional)";
    const save = button("Save webhook", () => api("/api/camera/settings", { hook: url.value, ...(key.value ? { hook_key: key.value } : {}) }).then(() => { toast("Saved"); load(); }).catch(fail));
    const box = make("div", "");
    box.append(make("p", "sub", "Webhook: sends baby_in_crib or crib_empty once two checks in a row agree. Needs the position check turned on. Empty means off."), url, key, row(save));
    return box;
  }

  // How the camera's word lines up with the sock's position code; counts only, not proof of either.
  function compareBox(d) {
    const box = make("div", "");
    if (d.ai) api("/api/camera/positions").then((p) => {
      const lines = Object.entries(p.poses).map(([pose, codes]) => `Camera said ${pose} (${codes.reduce((a, [, n]) => a + n, 0)}): sock code ${codes.map(([c, n]) => `${c}${p.labels[c] ? ` (${p.labels[c]})` : ""} x${n}`).join(", ")}`);
      box.append(make("p", "sub", lines.length ? `Last 14 days. ${lines.join(". ")}.` : "No position checks with a sock reading yet."));
    }).catch(() => {});
    return box;
  }

  function load() {
    api("/api/camera").then((d) => (d.on ? live(d) : d.host ? signIn(d.host) : find())).catch(() => show(make("p", "sub", "Camera is not available.")));
  }
  load();
  return card;
}
