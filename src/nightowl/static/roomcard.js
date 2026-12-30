import { api, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";

// Settings, Alerts: the nursery's usual temperature (typed in, not measured), and the optional skin-warmer-than-usual alert.
export function roomCard(room, nudges, reload) {
  const card = make("div", "card"), lo = make("input"), hi = make("input"), two = make("div", "two");
  for (const [el, v] of [[lo, room.usual && room.usual.lo], [hi, room.usual && room.usual.hi]]) { el.type = "number"; el.step = "0.5"; el.inputMode = "decimal"; el.value = v ?? ""; }
  const on = make("input"); on.type = "checkbox"; on.checked = nudges.skin_alert;
  const l = make("label", "check"); l.append("Alert me when the skin is warmer than usual for a while", on);
  card.append(make("h2", "", "Room and skin temperature"),
    make("p", "sub", "Type the nursery's usual temperature once so it shows next to the skin temperature. NightOwl measures the room only with a Nest thermostat connected (the card below). The sock reads skin on the foot, which rises with blankets and a warm room and is not a body temperature or a fever reading. The alert compares with the baby's own last week, needs some nights of data first, and sends no numbers. It is off until you switch it on, and never replaces the Owlet app's alarms or a real thermometer."));
  two.append(field("Usual low (°F)", lo), field("Usual high (°F)", hi));
  const msg = make("p", "sub"), save = make("button", "primary", "Save");
  saveOnChange(save, lo, hi, on);
  save.onclick = async () => {
    try {
      await api("/api/room", { usual: lo.value === "" && hi.value === "" ? null : { lo: lo.value, hi: hi.value } });
      await api("/api/nudges", { skin_alert: on.checked });
      toast("Saved"); reload();
    } catch (e) { msg.textContent = e.message; }
  };
  card.append(two, l, save, msg);
  const u = room.usual;
  return fold(card, `${u ? `Room ${u.lo === u.hi ? u.lo : `${u.lo}–${u.hi}`}°F` : "Room not set"} · skin alert ${nudges.skin_alert ? "on" : "off"}`);
}
