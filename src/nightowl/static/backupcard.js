import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

// Settings, Data: a daily backup file in the data folder.
export function backupCard(s, reload) {
  const card = make("div", "card"), msg = make("p", "sub");
  card.append(make("h2", "", "Automatic backup"),
    make("p", "sub", "Saves the whole database once a day in a backups folder inside the data folder and keeps the newest few. The files are private to the account that runs NightOwl, but they hold everything, so keep that folder private. To restore one, stop the app and replace nightowl.db with it. Before you update NightOwl, press Back up now."));
  const on = make("input"); on.type = "checkbox"; on.checked = s.on;
  const l = make("label", "check"); l.append("Back up every day", on);
  const at = make("input"); at.type = "time"; at.value = s.time;
  const keep = make("input"); keep.type = "number"; keep.value = s.keep; keep.inputMode = "numeric";
  const save = make("button", "primary", "Save"), now = make("button", "chip", "Back up now"), row = make("div", "chips");
  saveOnChange(save, on, at, keep);
  save.onclick = async () => { try { await api("/api/autobackup", { on: on.checked, time: at.value, keep: +keep.value }); toast("Saved"); reload(); } catch (e) { msg.textContent = e.message; } };
  now.onclick = async () => { try { await api("/api/autobackup/now", {}); toast("Backup saved"); reload(); } catch (e) { msg.textContent = e.message; } };
  const two = make("div", "two"); two.append(field("Time", at), field("Keep the last", keep));
  row.append(save, now);
  card.append(l, two, make("p", "sub", s.last ? `Newest: ${s.last.date}, ${(s.last.size / 1048576).toFixed(1)} MB (${s.count} kept).` : "No backup yet."), row, msg);
  return fold(card, s.on ? `On · daily ${s.time} · keeps ${s.keep}` : "Off");
}
