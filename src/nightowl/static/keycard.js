import { api, make } from "./api.js";
import { copyText } from "./report.js";
import { fold } from "./fold.js";

const SCOPES = [["summaries", "Nightly totals (time asleep, average heart rate, bedtime)"], ["clear", "Clear problem reports"]];

export function keysCard(list, reload) {
  const card = make("div", "card");
  card.append(make("h2", "", "Access keys"),
    make("p", "sub", "A key lets Claude (or anyone you give it to) read diagnostics without signing in: status, settings without secrets, counts, signal tests, log lines and open reports. It never opens the dashboard, changes settings, or returns heart-rate readings. Over plain http a key travels unencrypted, so use it on your home network or over https."));
  const name = make("input"); name.placeholder = "Name, for example Claude"; name.maxLength = 40; name.setAttribute("aria-label", "Key name");
  const days = make("select"); days.setAttribute("aria-label", "Expires");
  for (const d of [1, 7, 30, 90]) days.append(new Option(`Expires in ${d} day${d > 1 ? "s" : ""}`, d));
  days.value = 30;
  const boxes = SCOPES.map(([id, label]) => { const l = make("label", "check"), c = make("input"); c.type = "checkbox"; c.value = id; l.append(c, " " + label); return [c, l]; });
  const out = make("textarea", "report-text"); out.hidden = true; out.readOnly = true; out.rows = 3;
  const msg = make("p", "sub"), go = make("button", "primary", "Create key");
  go.onclick = async () => {
    go.disabled = true;
    try {
      const r = await api("/api/keys", { name: name.value, days: +days.value, scopes: boxes.filter(([c]) => c.checked).map(([c]) => c.value) });
      const ok = await copyText(r.key, out);
      msg.textContent = (ok ? "Key copied. " : "Copy the key below. ") + "It is shown only now; only a hash is kept. Send it to Claude along with your server's web address.";
      out.value = r.key; out.hidden = false;
    } catch (e) { msg.textContent = "Could not make a key: " + e.message; }
    go.disabled = false;
  };
  card.append(name, days, ...boxes.map(([, l]) => l), go, msg, out);
  const danger = make("div", "danger");
  if (list.length) danger.append(make("p", "sub", "Danger zone: a revoked key stops working at once."));
  for (const k of list) {
    const row = make("div", "test-row"), revoke = make("button", "chip", "Revoke");
    revoke.onclick = async () => { await api(`/api/keys/${k.id}/revoke`, {}); reload(); };
    const used = k.last_used ? `last used ${new Date(k.last_used * 1000).toLocaleDateString()}` : "never used";
    row.append(make("b", "", k.name), make("span", "sub", `${k.scopes.split(",").join(", ")} · expires ${new Date(k.expires * 1000).toLocaleDateString()} · ${used}`), revoke);
    danger.append(row);
  }
  card.append(danger);
  return fold(card, list.length ? `${list.length} key${list.length === 1 ? "" : "s"}` : "No keys");
}
