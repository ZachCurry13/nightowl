import { make } from "./api.js";
import { fold, toast } from "./fold.js";

// An address you type once on each device (for example your phone), used at home or on the VPN so nothing goes through the outside address.
// A web page cannot test whether that address is reachable from here (the browser blocks it from an https page), so the bar only offers it.
const KEY = "nightowl-local", HIDE = "nightowl-local-hide";
const saved = () => localStorage.getItem(KEY) || "";

export function cleanLocal(text) {
  const t = String(text || "").trim();
  if (!t) return "";
  try { const u = new URL(/^https?:\/\//i.test(t) ? t : `http://${t}`); return u.protocol === "http:" || u.protocol === "https:" ? u.origin : null; } catch { return null; }
}

export function watchLocal() {
  const url = saved();
  if (!url || url === location.origin || sessionStorage.getItem(HIDE)) return;
  const bar = make("div", "update-bar"), go = make("a", "primary", "Use it"), hide = make("button", "chip", "Hide");
  go.href = url + location.pathname; go.style.cssText = "text-decoration:none;padding:6px 14px;border-radius:16px";
  hide.onclick = () => { sessionStorage.setItem(HIDE, "1"); bar.remove(); };
  bar.setAttribute("role", "status");
  bar.append(make("span", "", "At home or on the VPN? Use the local address so nothing goes through the internet."), go, hide);
  document.body.append(bar);
}

export function localCard() {
  const card = make("div", "card"), input = make("input", ""), save = make("button", "primary", "Save");
  input.placeholder = "For example http://192.168.1.20:8099"; input.setAttribute("aria-label", "Local address"); input.value = saved(); input.style.cssText = "width:100%;margin-top:8px";
  card.append(make("h2", "", "Local address (this device only)"),
    make("p", "sub", "Type the address you use at home or on the VPN. While you are on a different address, a bar offers to switch. You will sign in again there, because each address keeps its own sign-in. Empty turns the bar off. Kept only on this device."), input, save);
  save.onclick = () => {
    const u = cleanLocal(input.value);
    if (u === null) return toast("That does not look like an address");
    u ? localStorage.setItem(KEY, u) : localStorage.removeItem(KEY);
    toast("Saved");
  };
  return fold(card, saved() ? "On" : "Off");
}
