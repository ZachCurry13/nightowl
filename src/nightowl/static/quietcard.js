import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

const time = (v) => { const i = make("input"); i.type = "time"; i.value = v; return i; };
const check = (label, on) => { const i = make("input"); i.type = "checkbox"; i.checked = on; const l = make("label", "check"); l.append(label, i); return [l, i]; };
const pretty = (t) => new Date(`2000-01-01T${t}`).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

// Settings, Alerts: when phone messages are held back, and the once-a-day summary message.
export function quietCards(s, reload) {
  const save = (body, msg) => async () => { try { await api("/api/nudges", body()); toast("Saved"); reload(); } catch (e) { msg.textContent = e.message; } };
  const q = make("div", "card"), qm = make("p", "sub");
  q.append(make("h2", "", "Quiet hours"), make("p", "sub", "Holds back phone messages such as a low battery. Crying, the sock coming off or going quiet, warm skin and a rejected Owlet login still come through. The bell always keeps everything."));
  const [ql, qon] = check("Hold back messages during quiet hours", s.quiet_on), from = time(s.quiet_from), to = time(s.quiet_to), sq = make("button", "primary", "Save");
  saveOnChange(sq, qon, from, to);
  sq.onclick = save(() => ({ quiet_on: qon.checked, quiet_from: from.value, quiet_to: to.value }), qm);
  const two = make("div", "two"); two.append(field("From", from), field("Until", to));
  q.append(ql, two, sq, qm);
  const m = make("div", "card"), mm = make("p", "sub");
  m.append(make("h2", "", "Morning summary"), make("p", "sub", "One short message a day: \"Last night's summary is ready.\" The numbers stay inside the app. It is sent only if the sock reported something in the last day."));
  const [ml, mon] = check("Send the morning message", s.summary_on), at = time(s.summary_time), sm = make("button", "primary", "Save");
  saveOnChange(sm, mon, at);
  sm.onclick = save(() => ({ summary_on: mon.checked, summary_time: at.value }), mm);
  m.append(ml, field("Send at", at), sm, mm);
  return [fold(q, s.quiet_on ? `On · ${pretty(s.quiet_from)} to ${pretty(s.quiet_to)}` : "Off"), fold(m, s.summary_on ? `On · ${pretty(s.summary_time)}` : "Off")];
}
