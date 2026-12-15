import { api, make } from "./api.js";
import { fold, toast } from "./fold.js";

let timer = null;

// Settings, Sound: free recordings from Wikimedia Commons. Fetched only when you tap Get; nothing is bundled in NightOwl.
export function packCard(s, reload) {
  clearTimeout(timer);
  const card = make("div", "card"), msg = make("p", "sub");
  card.append(make("h2", "", "Free sounds"),
    make("p", "sub", `Real recordings from Wikimedia Commons, downloaded only when you tap Get. Nothing is bundled in NightOwl. Each one is credited below. The list was checked on ${s.pack_checked}; a file can move, and then the download says so. Each takes about 30 MB once ready, and Remove deletes it. Rain and wind recordings are mixed down to one quiet loop.`));
  let working = false;
  for (const p of s.pack) {
    const row = make("div", "test-row"), who = make("span", "sub");
    const lic = make("a", "", p.license), src = make("a", "", "Source");
    lic.href = p.license_url; src.href = p.page;
    for (const a of [lic, src]) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
    who.append(`${p.author} · `, lic, " · ", src);
    const btn = make("button", "chip");
    if (p.job && p.job.state === "working") { working = true; btn.textContent = p.job.text; btn.disabled = true; }
    else if (p.installed) { btn.textContent = "Remove"; btn.onclick = async () => { try { await api("/api/sound/pack/remove", { id: p.id }); toast("Removed"); reload(); } catch (e) { msg.textContent = e.message; } }; }
    else {
      btn.textContent = p.job ? "Try again" : `Get (${p.size_mb} MB)`;
      btn.onclick = async () => { try { await api("/api/sound/pack", { id: p.id }); reload(); } catch (e) { msg.textContent = e.message; } };
      if (p.job) who.append(` · ${p.job.text}`);
    }
    row.append(make("b", "", p.name), who, btn);
    card.append(row);
  }
  card.append(msg);
  if (working) timer = setTimeout(reload, 2500);   // watch the download until it is ready
  return fold(card, `${s.pack.filter((p) => p.installed).length} of ${s.pack.length} downloaded`);
}
