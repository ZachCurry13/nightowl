import { api, make } from "./api.js";
import { toast } from "./fold.js";

// Shared bits of the camera screens, and the setup flow: find the camera, sign in (it is added as soon as a picture comes back).
export const row = (...items) => { const r = make("div", "row"); r.style.cssText = "flex-wrap:wrap;gap:8px;margin-top:8px"; r.append(...items); return r; };
export const button = (label, fn, cls = "chip") => { const b = make("button", cls, label); b.onclick = fn; return b; };
export const fail = (e) => toast(e.message || "Something went wrong");
const input = (label, type = "text") => { const i = make("input", ""); i.type = type; i.placeholder = label; i.setAttribute("aria-label", label); i.autocomplete = "off"; i.style.cssText = "width:100%;margin-top:8px"; return i; };

// Fills `box` with the setup steps; `done` runs once the camera is added.
export function setup(box, done) {
  const show = (...nodes) => box.replaceChildren(...nodes);

  function find() {
    const list = make("div", "");
    show(make("p", "sub", "Looking for cameras on your network..."));
    api("/api/camera/find", {}).then((d) => {
      list.append(make("p", "sub", d.found.length ? "Found on your network:" : d.hint));
      for (const c of d.found) list.append(row(make("span", "", `${c.name} (${c.host})`), button("Use", () => signIn(c.host))));
      const host = input("Camera address, for example 192.168.1.30");
      list.append(make("p", "sub", d.found.length ? "Not listed? Type its address:" : ""), host, row(button("Next", () => host.value.trim() && signIn(host.value.trim()))));
      show(list);
    }).catch((e) => { fail(e); show(button("Try again", find)); });
  }

  function signIn(host) {
    const user = input("Camera username"), pass = input("Camera password", "password");
    const msg = make("p", "sub", "Use the camera's own username and password (set when you installed it or in its own app).");
    const go = button("Connect", () => {
      go.disabled = true; msg.textContent = "Connecting and trying the usual stream addresses...";
      api("/api/camera/connect", { host, user: user.value, pass: pass.value }).then((d) => { toast(d.sound ? "Camera added. Picture and sound work." : "Camera added. Sound was not found, so loud-noise notes will not work."); done(); }).catch((e) => { go.disabled = false; msg.textContent = e.message; });
    });
    show(make("p", "sub", `Camera at ${host}`), user, pass, msg, row(go, button("Back", find, "link")));
  }
  return { find, signIn };
}
