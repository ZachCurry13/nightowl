import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

// Settings, Access: stay signed in across updates and restarts.
export function signinCard(s, me, reload) {
  const card = make("div", "card"), msg = make("p", "sub");
  card.append(make("h2", "", "Stay signed in"),
    make("p", "sub", "Keeps you signed in through updates and restarts for the number of days below. Only a hash of each sign-in is stored. Changing the web password in the settings file always signs everyone out. Turning this off signs you out at the next restart."));
  const on = make("input"); on.type = "checkbox"; on.checked = s.on;
  const l = make("label", "check"); l.append("Stay signed in", on);
  const days = make("input"); days.type = "number"; days.value = s.days; days.inputMode = "numeric";
  const save = make("button", "primary", "Save"), out = make("button", "chip", me.owner ? "Sign everyone out" : "Sign out all my devices"), row = make("div", "chips");
  saveOnChange(save, on, days);
  save.onclick = async () => { try { await api("/api/session", { on: on.checked, days: +days.value }); toast("Saved. New sign-ins use this."); reload(); } catch (e) { msg.textContent = e.message; } };
  out.onclick = async () => { try { await api("/api/session/signout-all", {}); location.replace("/login"); } catch (e) { msg.textContent = e.message; } };
  row.append(save, out);
  card.append(l, field("Keep me signed in for (days)", days), row, msg);
  return fold(card, s.on ? `On · ${s.days} days` : "Off");
}
