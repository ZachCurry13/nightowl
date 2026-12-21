import { api, make } from "./api.js";
import { fold, toast } from "./fold.js";

const toBytes = (b64) => Uint8Array.from(atob(b64.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(b64.length / 4) * 4, "=")), (c) => c.charCodeAt(0));

// Settings, Alerts: Web Push for this phone or computer. Needs https; on iPhone, add the site to the Home Screen first.
export async function phoneCard(reload) {
  const st = await api("/api/push/state"), card = make("div", "card"), msg = make("p", "sub"), row = make("div", "chips");
  card.append(make("h2", "", "Phone notifications"),
    make("p", "sub", "Never a replacement for the Owlet app's alarms. Short messages when the sock battery is low, readings stop, the sock comes off, Owlet rejects the login, or the camera hears crying (if you switched that on), with no health values. Needs the https:// address; on iPhone, add NightOwl to the Home Screen first."));
  const ready = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  if (!ready || !st.key) { card.append(make("p", "sub", !st.key ? "The config folder is not writable, so phone notifications are off." : "This browser cannot receive push messages (on iPhone, open it from the Home Screen icon).")); return fold(card, "Not available here"); }
  let reg, current;
  try { reg = await navigator.serviceWorker.register("/sw.js"); current = await reg.pushManager.getSubscription(); }
  catch { card.append(make("p", "sub", "This browser would not start the notification helper, so phone notifications cannot be turned on here.")); return fold(card, "Not available here"); }
  card.append(make("p", "sub", `${st.phones} phone${st.phones === 1 ? "" : "s"} subscribed. This device: ${current ? "on" : "off"}.`));
  const toggle = make("button", current ? "chip" : "primary", current ? "Turn off for this device" : "Turn on for this device");
  toggle.onclick = async () => {
    try {
      if (current) { await api("/api/push/unsubscribe", { endpoint: current.endpoint }); await current.unsubscribe(); return reload(); }
      if ((await Notification.requestPermission()) !== "granted") { msg.textContent = "Notifications were not allowed in the browser."; return; }
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toBytes(st.key) });
      await api("/api/push/subscribe", sub.toJSON());
      reload();
    } catch (e) { msg.textContent = e.message; }
  };
  const test = make("button", "chip", "Send a test");
  test.onclick = async () => { try { const r = await api("/api/push/test", {}); r.sent ? toast(`Sent to ${r.sent} phone${r.sent === 1 ? "" : "s"}`) : (msg.textContent = "Nothing was delivered. Turn it on for a device first."); } catch (e) { msg.textContent = e.message; } };
  row.append(toggle, test);
  card.append(row, msg);
  return fold(card, `${st.phones ? "On" : "Off"} · ${st.phones} phone${st.phones === 1 ? "" : "s"}`);
}
