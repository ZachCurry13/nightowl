import { $, api, make } from "./api.js";
import { recentErrors } from "./errors.js";

const clientInfo = (tab) => ({
  tab, ua: navigator.userAgent, screen: `${innerWidth}x${innerHeight} @${devicePixelRatio}`,
  theme: (window.nightowlTheme && window.nightowlTheme.get()) || "default", online: navigator.onLine, errors: recentErrors(),
});

// The text to paste to Claude: the saved report, with the log trimmed to its last 60 lines.
export async function reportText(id) {
  const r = await api(`/api/reports/${id}`);
  r.bundle.recent_log = r.bundle.recent_log.slice(-60);
  return `NightOwl problem report #${id}\n${JSON.stringify(r, null, 1)}`;
}

export async function copyText(text, fallbackBox) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch { // no clipboard permission (common over plain http): show the text selected so it can be copied by hand
    fallbackBox.value = text; fallbackBox.hidden = false; fallbackBox.select(); return false;
  }
}

export function openReport(tab) {
  const box = $("#report");
  const note = make("textarea"); note.rows = 4; note.maxLength = 1000; note.placeholder = "What looks wrong? (optional)"; note.setAttribute("aria-label", "What looks wrong");
  const out = make("textarea", "report-text"); out.hidden = true; out.readOnly = true; out.rows = 6;
  const msg = make("p", "sub"), copy = make("button", "primary", "Copy report"), save = make("button", "chip", "Save in app"), close = make("button", "chip", "Close");
  const shut = () => { box.hidden = true; box.replaceChildren(); };
  const create = async () => (await api("/api/reports", { note: note.value, client: clientInfo(tab) })).id;
  copy.onclick = async () => {
    copy.disabled = true; msg.textContent = "";
    try {
      const id = await create(), ok = await copyText(await reportText(id), out);
      msg.textContent = ok ? `Copied report #${id}. Paste it to Claude. Once it is fixed, clear it in Settings, Access.` : `Report #${id} is shown below. Copy it by hand.`;
    } catch (e) { msg.textContent = "Could not make the report: " + e.message; }
    copy.disabled = false;
  };
  save.onclick = async () => { try { msg.textContent = `Saved as report #${await create()}. Find it in Settings, Access.`; } catch (e) { msg.textContent = "Could not save: " + e.message; } };
  close.onclick = shut;
  box.onkeydown = (e) => { if (e.key === "Escape") shut(); };
  const panel = make("div", "card report-panel"), buttons = make("div", "chips");
  panel.append(make("h2", "", "Report a problem"),
    make("p", "sub", "Saves a report with the app's status, counts, recent log lines and this page's details. No passwords, email or readings."),
    note, buttons, msg, out);
  buttons.append(copy, save, close);
  box.replaceChildren(panel);
  box.hidden = false;
  note.focus();
}
