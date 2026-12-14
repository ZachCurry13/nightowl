// Receives push messages and shows them. It keeps no copies of pages or data (no fetch handler, no cache).
self.addEventListener("push", (event) => {
  let m = { title: "NightOwl", body: "" };
  try { m = { ...m, ...event.data.json() }; } catch { /* show the default */ }
  event.waitUntil(self.registration.showNotification(String(m.title).slice(0, 80), { body: String(m.body).slice(0, 200), icon: "/static/icon-192.png", tag: "nightowl" }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.matchAll({ type: "window" }).then((list) => (list[0] ? list[0].focus() : self.clients.openWindow("/"))));
});
