import { make } from "./api.js";

// For a browser that cannot go to the home address by itself (home.js): a bar that offers it. Switched on per device in Settings, Access.
const KEY = "nightowl-local", HIDE = "nightowl-local-hide";

export function watchLocal() {
  const url = localStorage.getItem(KEY) || "";
  if (!url || url === location.origin || sessionStorage.getItem(HIDE)) return;
  const bar = make("div", "update-bar"), go = make("a", "primary", "Use it"), hide = make("button", "chip", "Hide");
  go.href = url + location.pathname; go.style.cssText = "text-decoration:none;padding:6px 14px;border-radius:16px";
  hide.onclick = () => { sessionStorage.setItem(HIDE, "1"); bar.remove(); };
  bar.setAttribute("role", "status");
  bar.append(make("span", "", "At home or on the VPN? Use the local address so nothing goes through the internet."), go, hide);
  document.body.append(bar);
}
