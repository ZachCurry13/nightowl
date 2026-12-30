import { api, make } from "./api.js";
import { button } from "./camsetup.js";
import { field, fold, saveOnChange, toast } from "./fold.js";
import { ago } from "./format.js";

// Settings, Alerts: room temperature from a Nest thermostat, through a Google project of the person's own.
const GUIDE = "https://github.com/ZachCurry13/nightowl/blob/main/docs/nest-thermostat.md";
const text = (hint, value = "", type = "text") => Object.assign(make("input"), { type, value, placeholder: hint, autocomplete: "off", autocapitalize: "none", spellcheck: false });
const link = (label, href, cls = "") => Object.assign(make("a", cls, label), { href, target: "_blank", rel: "noopener noreferrer" });

export function nestCard(d, reload) {
  const choose = d.connected && !d.device && d.devices.length > 1, trouble = choose ? "" : d.error;   // two thermostats is a question, not a problem
  const card = make("div", "card"), msg = make("p", "warn-text"), guide = make("p", "");
  const send = (body, said) => api("/api/nest", body).then(() => { toast(said); return reload(); }).catch((e) => { msg.textContent = e.message; });
  guide.append(link("Step-by-step guide", GUIDE), make("span", "sub", " · needs a Google project of your own; Google asks US$5 for that, once"));
  card.append(make("h2", "", "Room temperature from a Nest thermostat"),
    make("p", "sub", "Shows the temperature where your thermostat hangs, which may not be the nursery. It appears next to the skin temperature on Live, and for each night. NightOwl asks Google for it every 5 minutes; nothing about the baby is sent. Setting it up takes a while and is easiest at a computer."), guide);

  // 1. The three codes from Google
  const codes = make("div", ""), project = text("letters and numbers with dashes", d.project), client = text("ends in .apps.googleusercontent.com", d.client), secret = text(d.ready ? "saved, type it again to change" : "", "", "password"), save = make("button", "primary", "Save");
  secret.autocomplete = "new-password";
  saveOnChange(save, project, client, secret);
  save.onclick = () => send({ project: project.value, client: client.value, secret: secret.value }, "Saved");
  codes.append(field("Project ID (from Device Access)", project), field("Client ID", client), field("Client secret", secret), save);

  // 2. The permission, given on Google's own page
  const permit = make("div", ""), address = text("https://www.google.com/?code=…"), go = make("button", "primary", "Connect"), open = make("div", "chips");
  saveOnChange(go, address);
  go.onclick = () => send({ address: address.value }, "Connected");
  open.append(link("Open Google's permission page", d.link, "chip"));
  permit.append(make("p", "", "Give NightOwl the permission on Google's page and tick your thermostat there. You end on the normal Google page: copy its whole address and paste it here within a few minutes."),
    open, field("Address of the page you ended on", address), go);

  // 3. Connected
  if (trouble) msg.textContent = trouble;
  else if (d.f != null) card.append(make("p", "", `Now ${d.f}°F at the thermostat${d.devices.length ? ` (${(d.devices.find((t) => t.name === d.device) || {}).label})` : ""}, measured ${ago(d.age)}.`));
  if (d.devices.length > 1) {
    const pick = make("select");
    for (const t of [...(d.device ? [] : [{ name: "", label: "Pick one" }]), ...d.devices]) pick.append(Object.assign(make("option", "", t.label), { value: t.name }));
    pick.value = d.device;
    pick.onchange = () => pick.value && send({ device: pick.value }, "Saved");
    card.append(field("Thermostat", pick));
  }
  if (!d.ready) card.append(codes);
  else {
    const danger = make("div", "danger"), row = make("div", "chips"), more = make("div", "chips");
    const later = (label, box) => { const b = button(label, () => { b.remove(); more.after(box); }); more.append(b); };   // shown when asked for
    if (!d.connected || d.lost) card.append(permit); else later("Give the permission again", permit);
    later("Change the codes", codes);
    row.append(button("Forget this connection", () => confirm("Forget the codes and Google's permission? Temperatures measured so far stay.") && send({ forget: true }, "Forgotten")));
    danger.append(make("p", "sub", "To take the permission back at Google as well, remove NightOwl's project from the connections in your Google Account."), row);
    card.append(more, danger);
  }
  card.append(msg);
  return fold(card, trouble ? `Problem: ${trouble}` : !d.ready ? "Optional" : !d.connected ? "Waiting for Google's permission" : choose ? "Pick a thermostat" : d.f == null ? "Connected" : `${Math.round(d.f)}°F, ${ago(d.age)}`);
}
