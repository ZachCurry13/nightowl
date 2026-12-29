import { api, clockTime, make } from "./api.js";
import { field, fold, saveOnChange, toast } from "./fold.js";
import { copyText } from "./report.js";
import { keepWithSignIn } from "./mine.js";

// Settings, Access: who has a sign-in, letting someone in, and whether the look of the screens is saved with a sign-in.
const line = (title, sub, ...end) => { const r = make("div", "test-row"), t = make("div", "grow"); t.append(make("b", "", title), make("div", "sub", sub)); r.append(t, ...end); return r; };
const failed = (e) => toast(e.message || "Something went wrong");

function invite(card, reload) {
  const box = make("div", ""), add = make("button", "primary", "Add a person"), go = make("div", "chips");
  add.onclick = async () => {
    add.disabled = true;
    try {
      const { token, ends } = await api("/api/people/invite", {}), link = `${location.origin}/join#${token}`, out = make("div", "link-box", link), row = make("div", "chips"), copy = make("button", "chip", "Copy"), hold = make("textarea", "report-text");
      hold.hidden = true; hold.readOnly = true;
      copy.onclick = async () => toast((await copyText(link, hold)) ? "Copied" : "Copy it by hand");
      row.append(copy);
      if (navigator.share) { const share = make("button", "chip", "Send it"); share.onclick = () => navigator.share({ title: "NightOwl", url: link }).catch(() => {}); row.append(share); }
      box.replaceChildren(make("p", "sub", `Open this on the other phone. It works once, until tomorrow at ${clockTime(ends)}, and only where this address can be reached: ${location.host}.`), out, row, hold);
    } catch (e) { failed(e); }
    add.disabled = false;
  };
  go.append(add);
  card.append(go, make("p", "sub", "Gives you a link that works once, for 24 hours. They pick their own password."), box);
}

function password(min) {
  const box = make("details", ""), old = make("input"), next = make("input"), save = make("button", "primary", "Change password");
  for (const [i, how] of [[old, "current-password"], [next, "new-password"]]) { i.type = "password"; i.autocomplete = how; i.maxLength = 200; }
  saveOnChange(save, old, next);
  save.onclick = async () => { try { await api("/api/me/password", { old: old.value, new: next.value }); toast("Changed. Your other devices have to sign in again."); old.value = next.value = ""; save.disabled = true; } catch (e) { failed(e); } };
  box.append(make("summary", "", "Change my password"), field("Your password now", old), field(`New password (at least ${min} characters)`, next), save);
  return box;
}

export function peopleCards(d, me, reload) {
  const card = make("div", "card"), saved = make("div", "card"), n = d.people.length;
  card.append(make("h2", "", "People"), make("p", "sub", "Everyone here sees the same baby and the same nights, and can change the settings."));
  for (const p of d.people) {
    const about = p.created ? `Added ${new Date(p.created * 1000).toLocaleDateString([], { month: "long", day: "numeric" })}` : "Set up on the server", end = [];
    if (d.owner && p.created) {
      const out = make("button", "chip", "Remove");
      out.onclick = () => confirm(`Remove ${p.name}? They are signed out on every phone at once, and notifications they turned on there stop.`) && api(`/api/people/${p.id}/remove`, {}).then(reload).catch(failed);
      end.push(out);
    }
    card.append(line(p.name, p.you ? `You · ${about[0].toLowerCase()}${about.slice(1)}` : about, ...end));
  }
  if (d.owner) {
    invite(card, reload);
    if (d.invites.length) {
      const cancel = make("button", "chip", "Cancel");
      cancel.onclick = () => api("/api/people/cancel", {}).then(reload).catch(failed);
      card.append(line(`${d.invites.length} link${d.invites.length === 1 ? "" : "s"} not used yet`, `Until ${new Date(d.invites.at(-1) * 1000).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })}`, cancel));
    }
  } else card.append(make("p", "sub", "Only the account set up on the server adds or removes people."), password(d.min_password));

  saved.append(make("h2", "", "Saved with your sign-in"), make("p", "", "Camera zoom and position, full-screen choices, Bedside look, colors"),
    make("p", "sub", me.keep ? "They are the same on every phone and at every address where you sign in with this name. Each phone keeps its own notifications, offline copy and home address." : "Switched off for this sign-in: every phone keeps its own look, and a separate one for each address."));
  if (d.owner) {
    const l = make("label", "check"), on = make("input"); on.type = "checkbox"; on.checked = me.keep;
    on.onchange = () => keepWithSignIn(on.checked).then(() => { toast(on.checked ? "Saved. This device's look is the start." : "Off"); reload(); }).catch((e) => { on.checked = !on.checked; failed(e); });
    l.append("Save them with my sign-in", on);
    saved.append(l, make("p", "sub", "Switch this on once everyone has a name of their own. While two people share this sign-in, one phone would change the look of the other."));
  }
  return [fold(card, n === 1 ? "Only you" : `${n} people`), fold(saved, me.keep ? "On" : "Off: this device only")];
}
