import { make } from "./api.js";
import { fold, toast } from "./fold.js";
import { copyState, offlineOn, offlineSupported, setOffline } from "./offline.js";

// Settings, Access: keep a copy of the app on this device so it still opens when the server or Cloudflare cannot be reached.
export function offlineCard(reload) {
  const card = make("div", "card"), on = offlineOn(), ok = offlineSupported();
  card.append(make("h2", "", "Offline copy of the app"),
    make("p", "sub", "Keeps the app's own page and script files on this device. If NightOwl or the outside address cannot be reached, the app still opens and shows the last readings it saved, instead of an error page. It always tries the network first, and it never keeps readings or pictures. It works only over https (not a plain local address), and only after one visit while online."));
  const state = make("p", "sub", ok ? "Checking..." : "Not available here: this needs https (or this computer's own localhost address).");
  card.append(state);
  if (ok) {
    const btn = make("button", on ? "chip" : "primary", on ? "Turn off on this device" : "Turn on for this device");
    btn.onclick = () => setOffline(!on).then(() => { toast(on ? "Offline copy removed" : "Offline copy turned on"); setTimeout(reload, 600); }).catch((e) => toast(e.message || "Did not work"));
    card.append(btn);
    copyState().then((s) => { state.textContent = !on ? "Off on this device." : s === "saved" ? "On. A copy is saved on this device." : "On. No copy saved yet: open the app once while online, then check back."; });
  }
  return fold(card, !ok ? "Not available here" : on ? "On" : "Off");
}
