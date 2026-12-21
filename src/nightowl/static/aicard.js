import { api, make } from "./api.js";

const FIT = { fits: "fits, runs fast", tight: "tight, part runs on the processor", too_big: "too big for the card", unknown: "" };
const gb = (n) => `${(n / 2 ** 30).toFixed(1)} GB`;

// Settings, Insights: find an AI server on your own network, install a model, test it, and check it on real nights.
export function aiCard(reload) {
  const card = make("div", "card"), body = make("div"), out = make("p", "sub"), found = make("div");
  card.append(make("h2", "", "AI setup (optional, on your own network)"),
    make("p", "sub", "Finds an Ollama server on your network, shows which models fit its graphics card, installs one with a progress bar, and tests it. Nothing goes to the internet except the model download that Ollama itself does."), body, found, out);
  let timer;
  const say = (t) => { out.textContent = t; };
  const call = async (path, data = {}) => { try { return await api(path, data); } catch (e) { say(e.message); throw e; } };

  async function draw() {
    const s = await api("/api/ai/state");
    clearTimeout(timer);
    const rows = [make("p", "", s.url ? `Server: ${s.url}${s.reachable ? "" : " (not answering)"} · Model: ${s.model || "none chosen"}` : "No server chosen yet.")];
    if (s.gpu_gb) rows.push(make("p", "sub", `Graphics memory seen: about ${s.gpu_gb} GB. A model needs its size plus about 1.5 GB spare to run fast.`));
    else if (s.url) rows.push(make("p", "sub", "Graphics memory not measured yet. Run Test to measure it."));
    for (const m of s.catalog) {
      const row = make("div", "test-row"), act = make("button", "chip", m.installed ? (s.model === m.name ? "In use" : "Use") : `Install (${m.size_gb} GB)`);
      act.disabled = !s.url || m.name === s.model || (s.pull.model && !s.pull.done);
      act.onclick = async () => {
        if (m.installed) { await call("/api/ai/choose", { url: s.url, model: m.name }); return reload(); }
        if (!confirm(`Download ${m.label}? It is about ${m.size_gb} GB and is downloaded by your Ollama server.`)) return;
        await call("/api/ai/install", { model: m.name, confirm: true }); draw();
      };
      row.append(make("b", "", m.label), make("span", "sub", `${m.note}${FIT[m.fit] ? " · " + FIT[m.fit] : ""}`), act);
      rows.push(row);
    }
    rows.push(make("p", "sub", `Suggestions are a short hand-written list (last reviewed ${s.catalog_date}); sizes were not rechecked. Models you already have installed can be chosen below.`));
    for (const m of s.installed.filter((i) => !s.catalog.some((c) => c.name === i.name.split(":latest")[0]))) {
      const row = make("div", "test-row"), use = make("button", "chip", "Use");
      use.onclick = async () => { await call("/api/ai/choose", { url: s.url, model: m.name }); reload(); };
      row.append(make("b", "", m.name), make("span", "sub", `${m.size_gb} GB installed`), use);
      rows.push(row);
    }
    const p = s.pull;
    if (p.model) {
      const bar = make("progress"); bar.max = p.total || 1; bar.value = p.completed || 0;
      rows.push(make("p", "sub", p.error ? `Download of ${p.model} failed: ${p.error}` : p.done ? `${p.model} installed.` : `Downloading ${p.model}: ${p.status} ${p.total ? gb(p.completed) + " of " + gb(p.total) : ""}`));
      if (!p.done) { rows.push(bar); timer = setTimeout(() => card.isConnected && draw(), 2000); } else if (!p.error && !s.installed.some((i) => i.name.startsWith(p.model))) timer = setTimeout(() => card.isConnected && draw(), 1500);
    }
    if (s.model && s.reachable) {
      const upd = make("button", "chip", "Check for a newer version"), go = make("button", "chip", "Update (keeps a copy)");
      upd.onclick = async () => {
        const r = await call("/api/ai/update-check", {});
        say(!r.ok ? r.error : r.newer ? `A newer version of ${s.model} exists. Press Update; the current one is kept first.` : `${s.model} is up to date.`);
        go.hidden = !(r.ok && r.newer);
      };
      go.hidden = true;
      go.onclick = async () => {
        if (!confirm(`Download the newer ${s.model}? The current version is kept under another name first, and the answers are checked again afterward.`)) return;
        sessionStorage.setItem("nightowl-ai-updating", "1"); await call("/api/ai/update", { confirm: true }); draw();
      };
      rows.push(make("div", "chips"));
      rows.at(-1).append(upd, go);
      if (s.backup) {
        const back = make("button", "chip", `Go back to ${s.backup}`);
        back.disabled = s.model === s.backup;
        back.onclick = async () => { await call("/api/ai/choose", { url: s.url, model: s.backup }); reload(); };
        rows.at(-1).append(back);
      }
    }
    body.replaceChildren(...rows);
    if (p.done && !p.error && sessionStorage.getItem("nightowl-ai-updating")) { sessionStorage.removeItem("nightowl-ai-updating"); check.onclick(); }
  }

  const find = make("button", "primary", "Find AI on my network"), addr = make("input"), test = make("button", "chip", "Test"), check = make("button", "chip", "Check on my nights");
  addr.placeholder = "Or type an address, like http://192.168.1.20:11434"; addr.setAttribute("aria-label", "AI server address");
  find.onclick = async () => {
    say("Looking…"); const r = await call("/api/ai/find", { url: addr.value.trim() });
    say(r.found.length ? "" : "Nothing answered. Check that Ollama is running and reachable from this server, or type its address.");
    found.replaceChildren(...r.found.map((f) => { const row = make("div", "test-row"), b = make("button", "chip", "Use this server");
      b.onclick = async () => { const first = f.models[0]; await call("/api/ai/choose", { url: f.url, model: first ? first.name : "none" }); reload(); };
      row.append(make("b", "", f.url), make("span", "sub", `${f.models.length} model${f.models.length === 1 ? "" : "s"} installed`), b); return row; }));
  };
  test.onclick = async () => { say("Testing…"); const r = await call("/api/ai/test");
    say(r.ok ? `Answered "${r.answer}" in ${r.seconds} s. ${r.gpu_gb === 0 ? "Running on the processor only (slow)." : r.gpu_gb ? `Using about ${r.gpu_gb} GB of graphics memory.` : ""}` : r.error); draw(); };
  check.onclick = async () => { say("Checking on your last nights…"); const r = await call("/api/ai/check");
    found.replaceChildren(...r.nights.map((n) => make("p", n.problems.length ? "warn-text" : "sub", `${n.date} (${n.seconds} s): ${n.problems.length ? "PROBLEM, " + n.problems.join("; ") : "no problems found"}. ${n.text}`)));
    say(r.nights.length ? "Read each answer yourself: the checks only catch invented numbers, empty or long answers, and a missing doctor mention." : "No recent night had enough sleep recorded."); };
  card.append(find, addr, make("div", "chips"));
  card.lastChild.append(test, check);
  draw().catch(() => {});
  return card;
}
