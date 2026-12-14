import { api, make } from "./api.js";

// Device page: optional push messages for a low sock battery and for missing readings.
export function nudgeCard(s, reload) {
  const card = make("div", "card");
  card.append(make("h2", "", "Alert rules and push address"),
    make("p", "sub", "Turns on the alerts (the bell and Phone notifications above) for a low sock battery, no readings, and a rejected Owlet login. The push address is optional: a service such as ntfy. It is sent to whatever service you choose, so use a secret topic name. Messages hold no health values. This never replaces the Owlet app's alarms."));
  const on = make("input"); on.type = "checkbox"; on.checked = s.on;
  const l = make("label", "check"); l.append("Send nudges", on);
  const url = make("input"); url.placeholder = s.url_set ? "Address saved (type a new one to replace it)" : "https://ntfy.sh/your-secret-topic"; url.setAttribute("aria-label", "Push address");
  const bat = make("input"), gap = make("input");
  for (const [el, v, label] of [[bat, s.battery, "Battery at or below (%)"], [gap, s.silent_min, "No readings for (minutes)"]]) { el.type = "number"; el.value = v; el.setAttribute("aria-label", label); }
  const msg = make("p", "sub"), save = make("button", "primary", "Save"), test = make("button", "chip", "Send a test");
  save.onclick = async () => {
    try { await api("/api/nudges", { ...(url.value ? { url: url.value } : {}), battery: +bat.value, silent_min: +gap.value, on: on.checked }); msg.textContent = "Saved."; reload(); }
    catch (e) { msg.textContent = e.message; }
  };
  test.onclick = async () => { try { await api("/api/nudges/test", {}); msg.textContent = "Test sent."; } catch (e) { msg.textContent = e.message; } };
  card.append(l, url, make("label", "sub", "Battery at or below (%)"), bat, make("label", "sub", "No readings for (minutes)"), gap, make("div", "chips"), msg);
  card.children[card.children.length - 2].append(save, test);
  return card;
}
