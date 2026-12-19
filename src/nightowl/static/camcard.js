import { api, clockTime, make } from "./api.js";
import { toast } from "./fold.js";
import { zoomable } from "./camview.js";
import { button, fail, row } from "./camsetup.js";

// Camera card on Live: just the picture, zoom, Listen and Pause. Setup and every switch are in Settings, Camera.
const picture = () => { const i = make("img", ""); i.alt = "Camera picture"; i.style.cssText = "width:100%;max-height:60vh;object-fit:contain;border-radius:12px;margin-top:8px"; i.src = `/api/camera/picture?t=${Date.now()}`; i.onerror = () => { i.alt = "No picture right now"; }; return i; };

export function camCard(openSettings) {
  const card = make("div", "card"), body = make("div", ""), head = make("div", "row"), link = button("Camera settings ›", openSettings, "link");
  head.append(make("h2", "", "Camera"), link);
  card.append(head, body);
  let timer = null, onScreen = true;
  new IntersectionObserver(([e]) => { onScreen = e.isIntersecting; }).observe(card);   // pictures are only fetched while the card can be seen: each one costs the camera
  const stop = () => { clearInterval(timer); timer = null; };
  const show = (...nodes) => { stop(); quiet(); body.replaceChildren(...nodes); };
  const setPaused = (paused) => api("/api/camera/settings", { paused }).then(load).catch(fail);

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
    if (d.reason) {
      const why = d.reason === "paused" ? "Paused. Nothing is fetched or noted." : "Paused while the sock is on the charger. It starts again by itself.";
      show(make("p", "sub", why), ...(d.reason === "paused" ? [row(button("Turn camera on", () => setPaused(false), "chip on"))] : []));
      return poll(d, null);
    }
    if (d.error) {   // something is wrong: say so, and point at where it is fixed
      show(make("h2", "", "Camera needs attention"), make("p", "sub", d.error), row(button("Open Camera settings", openSettings, "chip on")));
      return poll(d, null);
    }
    const img = picture(), view = zoomable(img);
    const last = Object.entries(d.last).filter(([, v]) => v).map(([k, v]) => `${{ motion: "movement", sound: "loud sound", pose: "position" }[k]} at ${clockTime(v.ts)}${k === "pose" ? `: ${v.value}` : ""}`);
    show(view, make("p", "sub", last.length ? `Latest: ${last.join("; ")}.` : "Nothing noticed yet."), row(button("Pause", () => setPaused(true)), ...(d.rtsp ? [listenButton()] : [])));
    poll(d, img);
  }

  // Keeps the picture fresh, and redraws when the camera paused, resumed or failed by itself. Cameras with a problem are tried again here:
  // asking for a picture is what makes the server look, so a fixed camera clears its own message.
  function poll(d, img) {
    timer = setInterval(() => {
      if (document.hidden || !card.offsetParent || !onScreen) return;
      const retry = !img && !d.reason ? fetch("/api/camera/picture").catch(() => {}) : Promise.resolve();
      retry.then(() => api("/api/camera")).then((n) => (n.reason !== d.reason || n.error !== d.error ? load() : img && (img.src = `/api/camera/picture?t=${Date.now()}`))).catch(() => {});
    }, 5000);
  }

  function load() {
    api("/api/camera").then((d) => (d.on ? live(d) : show(make("p", "sub", "No camera set up yet. Pictures stay on your network and are not saved."), row(button("Set up a camera", openSettings, "chip on")))))
      .catch(() => show(make("p", "sub", "Camera is not available.")));
  }
  load();
  return card;
}
