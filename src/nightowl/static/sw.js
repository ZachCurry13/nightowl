// 1. Receives push messages and shows them.
// 2. Keeps an offline copy of the app itself (the page and its versioned script and style files), so that when the server or Cloudflare cannot be reached
//    the app opens and shows its saved readings instead of an error page. The network is always tried first. Readings, pictures and every /api answer are never stored here.
const V = "{{VERSION}}", CACHE = `nightowl-${V}`, FLAG = "nightowl-off", WAIT_MS = 6000, MAX_FILES = 200;
const kept = (u) => u.origin === location.origin && (u.pathname.startsWith(`/static/v/${V}/`) || u.pathname.startsWith(`/themes/v/${V}/`));

self.addEventListener("push", (event) => {
  let m = { title: "NightOwl", body: "" };
  try { m = { ...m, ...event.data.json() }; } catch { /* show the default */ }
  // One notification per kind of message. renotify: without it a second one takes the first one's place without a sound or a buzz.
  event.waitUntil(self.registration.showNotification(String(m.title).slice(0, 80), { body: String(m.body).slice(0, 200), icon: "/static/icon-192.png", tag: `nightowl-${String(m.tag || "note").slice(0, 20)}`, renotify: true }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.matchAll({ type: "window" }).then((list) => (list[0] ? list[0].focus() : self.clients.openWindow("/"))));
});

const off = async () => !!(await (await caches.open(FLAG)).match("/off"));

// Fetch the page, then every file it names (and the files those import), so the first visit is enough. Failures are ignored: this is a convenience.
async function precache() {
  const cache = await caches.open(CACHE), page = await fetch("/", { cache: "no-store" });
  if (!page.ok || page.redirected) return;   // not signed in (it went to the login page): nothing to keep
  const html = await page.clone().text();
  await cache.put("/", page);
  const todo = [...html.matchAll(/(?:href|src)="(\/(?:static|themes)\/v\/[^"]+)"/g)].map((m) => m[1]), seen = new Set();
  while (todo.length && seen.size < MAX_FILES) {
    const path = todo.shift();
    if (seen.has(path) || !kept(new URL(path, location.origin))) continue;
    seen.add(path);
    try {
      const r = await fetch(path);
      if (!r.ok) continue;
      await cache.put(path, r.clone());
      if (path.endsWith(".js")) for (const m of (await r.text()).matchAll(/(?:from\s+|import\()\s*"(\.\/[^"]+\.js)"/g)) todo.push(new URL(m[1], location.origin + path).pathname);
    } catch { /* skip this file */ }
  }
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil((async () => {
  await self.clients.claim();
  if (await off()) return;
  await precache().catch(() => {});
  if (await (await caches.open(CACHE)).match("/")) for (const k of await caches.keys()) if (k !== CACHE && k !== FLAG && k.startsWith("nightowl-")) await caches.delete(k);   // old copies go only once this one has a page
})()));

self.addEventListener("message", (event) => {
  const d = event.data || {};
  if (d.type === "offline") event.waitUntil((async () => {
    const flag = await caches.open(FLAG);
    if (d.on) { await flag.delete("/off"); await precache().catch(() => {}); } else { await flag.put("/off", new Response("1")); for (const k of await caches.keys()) if (k.startsWith("nightowl-") && k !== FLAG) await caches.delete(k); }
  })());
});

async function page(req) {
  const cache = await caches.open(CACHE);
  let bad = null;
  try {
    const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), WAIT_MS);
    const r = await fetch(req, { signal: ctl.signal }).finally(() => clearTimeout(timer));
    if (r.status < 500) {
      if (r.ok && !r.redirected && (r.headers.get("content-type") || "").includes("text/html")) {   // keep it only if it belongs to this worker's version, so its files are the ones kept here
        const copy = r.clone();
        r.clone().text().then((t) => t.includes(`/static/v/${V}/`) && cache.put("/", copy)).catch(() => {});
      }
      return r;
    }
    bad = r;   // a server or Cloudflare error page: prefer the saved copy
  } catch { /* offline, or too slow */ }
  return (await cache.match("/")) || bad || Response.error();
}

self.addEventListener("fetch", (event) => {
  const req = event.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin || url.searchParams.has("nosw")) return;   // ?nosw is the way round this worker if it ever misbehaves
  const isPage = req.mode === "navigate" && url.pathname === "/", isFile = kept(url);
  if (!isPage && !isFile) return;   // everything else, including every /api call, goes straight to the network
  event.respondWith((async () => {
    if (await off()) return fetch(req);
    if (isPage) return page(req);
    const cache = await caches.open(CACHE), hit = await cache.match(req);
    if (hit) return hit;
    const r = await fetch(req);
    if (r.ok) cache.put(req, r.clone());
    return r;
  })());
});
