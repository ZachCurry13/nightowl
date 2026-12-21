import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

// Settings, Alerts: when to alert, and an optional push address.
export function nudgeCard(s, reload) {
  const card = make("div", "card");
  card.append(make("h2", "", "Alert rules and push address"),
    make("p", "sub", "Never a replacement for the Owlet app's alarms. Turns on the alerts (the bell and Phone notifications) for a low sock battery, no readings, a sock that came off, and a rejected Owlet login. The crying alert has its own switch in Settings, Camera. The push address is optional: a service such as ntfy. It is sent to whatever service you choose, so use a secret topic name. Messages hold no health values."));
  const on = make("input"); on.type = "checkbox"; on.checked = s.on;
  const l = make("label", "check"); l.append("Send alerts", on);
  const url = make("input"); url.placeholder = s.url_set ? "Saved (type a new one to replace it)" : "https://ntfy.sh/your-secret-topic";
  const bat = make("input"), gap = make("input");
  for (const [el, v] of [[bat, s.battery], [gap, s.silent_min]]) { el.type = "number"; el.value = v; el.inputMode = "numeric"; }
  const msg = make("p", "sub"), save = make("button", "primary", "Save"), test = make("button", "chip", "Send a test"), row = make("div", "chips");
  saveOnChange(save, on, url, bat, gap);
  save.onclick = async () => {
    try { await api("/api/nudges", { ...(url.value ? { url: url.value } : {}), battery: +bat.value, silent_min: +gap.value, on: on.checked }); toast("Saved"); reload(); }
    catch (e) { msg.textContent = e.message; }
  };
  test.onclick = async () => { try { await api("/api/nudges/test", {}); toast("Test sent to the push address"); } catch (e) { msg.textContent = e.message; } };
  const two = make("div", "two"); two.append(field("Battery at or below (%)", bat), field("No readings for (min)", gap));
  row.append(save, test);
  card.append(l, two, field("Push address (optional)", url), row, msg);
  return fold(card, `${s.on ? "On" : "Off"} · battery ≤ ${s.battery}% · no readings ${s.silent_min} min`);
}
