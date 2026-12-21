import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

// Settings, Alerts: events for other apps (Home Assistant, Node-RED) as a web address call. No readings are sent.
export function eventsCard(s, reload) {
  const card = make("div", "card"), msg = make("p", "sub"), boxes = {};
  card.append(make("h2", "", "Events to other apps"),
    make("p", "sub", "NightOwl calls this web address with a short JSON message when the baby falls asleep, wakes up, or an alert fires. It holds no readings. In Home Assistant, use a webhook trigger. The address may hold a secret, so it is never shown again once saved."));
  const url = make("input"); url.placeholder = s.url_set ? "Saved (type a new one to replace it)" : "http://192.168.1.30:8123/api/webhook/your-id"; url.autocomplete = "off";
  card.append(field("Webhook address", url));
  const inputs = [url];
  for (const [k, label] of [["asleep", "Fell asleep"], ["woke", "Woke up"], ["alert", "An alert fired (no readings, battery low, login rejected, crying heard)"], ["light", "Add a dim-red-light hint to the wake-up event (night light)"]]) {
    const i = make("input"); i.type = "checkbox"; i.checked = s[k]; boxes[k] = i; inputs.push(i);
    const l = make("label", "check"); l.append(label, i); card.append(l);
  }
  const save = make("button", "primary", "Save"), test = make("button", "chip", "Send a test event"), row = make("div", "chips");
  saveOnChange(save, ...inputs);
  save.onclick = async () => {
    try { await api("/api/events", { ...(url.value ? { url: url.value } : {}), ...Object.fromEntries(Object.entries(boxes).map(([k, i]) => [k, i.checked])) }); toast("Saved"); reload(); }
    catch (e) { msg.textContent = e.message; }
  };
  test.onclick = async () => { try { await api("/api/events/test", {}); toast("Test event sent"); } catch (e) { msg.textContent = e.message; } };
  row.append(save, test);
  card.append(row, msg);
  const on = ["asleep", "woke", "alert"].filter((k) => s[k]).length;
  return fold(card, s.url_set ? `${on} event${on === 1 ? "" : "s"} on` : "No address yet");
}
