import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";
import { homeOff, isDirect, isOn, tryHome } from "./home.js";

// Settings, Access: at home, straight to the server. The address is kept on the server; whether a phone uses it is set on each phone, because its browser has to agree.
const BAR = "nightowl-local";
const WHY = "This phone did not reach the server there. Check that it is on the home Wi-Fi, that the address is right, and that you allowed the browser's question about devices on your network (to be asked again: the button left of the web address, then Permissions). "
  + "It needs Chrome 142 or newer; other browsers may not allow it.";

export function homeCard(d, reload) {
  const card = make("div", "card"), msg = make("p", "sub"), url = make("input"), row = make("div", "chips"), on = isOn(), bar = localStorage.getItem(BAR);
  const chip = (text, go) => { const b = make("button", "chip", text); b.onclick = go; return b; };
  url.placeholder = "http://192.168.1.20:8099"; url.maxLength = 200; url.value = d.url || bar || d.seen; url.autocapitalize = "none"; url.spellcheck = false;
  card.append(make("h2", "", "At home, straight to the server"),
    make("p", "sub", "At home this phone then gets pictures, sound and numbers directly from the server, without the detour over the internet. It finds out by itself whether you are home, and away from home it goes the usual way. Changes and settings always go the usual way."));
  const save = async () => {   // true when the page has to be loaded again before it may ask that address
    if (url.value.trim() === d.url) return false;
    const saved = (await api("/api/home", { url: url.value })).url, known = [d.url, d.seen].includes(saved);
    d.url = url.value = saved;
    return !!saved && !known;
  };
  const go = make("button", "primary", d.here ? "Save" : on ? "Save and check again" : "Try it on this phone");
  go.onclick = async () => {
    go.disabled = true;
    try {
      if (await save() && !d.here) { sessionStorage.setItem("nightowl-open", "device"); return location.reload(); }
      if (d.here || !d.url) { toast("Saved"); return reload(); }
      msg.textContent = "Looking for the server. If the browser asks about devices on your network, allow it.";
      if (await tryHome()) { toast("It works: straight to the server"); return reload(); }
      msg.textContent = WHY;
      if (!on) row.append(chip("Offer the home address in a bar instead", () => { localStorage.setItem(BAR, d.url); toast("On: from the next time you open NightOwl"); reload(); }));
    } catch (e) { msg.textContent = e.message; }
    go.disabled = false;
  };
  if (d.here && d.url) saveOnChange(go, url);
  row.append(go);
  if (on) row.append(chip("Turn off on this phone", () => { homeOff(); reload(); }));
  if (bar) row.append(chip("Turn off the bar with the home address", () => { localStorage.removeItem(BAR); reload(); }));
  card.append(field("Address of the server at home", url), row, msg);
  if (d.here) msg.textContent = "You opened NightOwl at a home address, so everything goes straight to the server already. To set up a phone for both, open the outside address on it and come back to this card.";
  return fold(card, d.here ? "You are on the home address" : on ? (isDirect() ? "On · straight to the server right now" : "On · away from home, or not found") : d.url ? "Off on this phone" : "Not set up");
}
