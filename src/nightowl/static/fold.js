import { make } from "./api.js";

let openTitle = null;   // which card is open; kept so saving (which redraws the page) does not close it

// A card with a title row (name plus one status line) that opens on tap. A long first paragraph gets a short form with "More"; a warning always shows whole.
export function fold(card, status = "") {
  const h = card.querySelector("h2"), title = h.textContent, rest = [...card.children].filter((c) => c !== h);
  const t = make("span", "t"); t.append(make("b", "", title), make("small", "", status));
  const head = make("button", "fold-head"), body = make("div", "fold-body");
  head.append(t, make("span", "chev", "⌄")); head.setAttribute("aria-expanded", "false");
  const help = rest.find((c) => c.tagName === "P" && c.classList.contains("sub") && !c.classList.contains("warn-text"));
  if (help && help.textContent.length > 130) {
    const full = help.textContent, cut = full.indexOf(". ") + 1, more = make("button", "link", "More");
    if (cut > 0 && cut < 130) {
      help.textContent = full.slice(0, cut) + " "; help.append(more);
      more.onclick = () => { help.textContent = full; };
    }
  }
  body.append(...rest);
  card.replaceChildren(head, body);
  card.classList.add("fold");
  const set = (on) => { card.classList.toggle("open", on); head.setAttribute("aria-expanded", String(on)); };
  head.onclick = () => {
    const on = !card.classList.contains("open");
    card.parentElement?.querySelectorAll(".fold.open").forEach((c) => { if (c !== card) { c.classList.remove("open"); c.querySelector(".fold-head").setAttribute("aria-expanded", "false"); } });
    set(on); openTitle = on ? title : null;
  };
  set(title === openTitle);
  return card;
}

// A label above its input.
export function field(label, input) {
  const box = make("div", "field"), l = make("label", "", label);
  input.id ||= "f" + Math.random().toString(36).slice(2, 8); l.htmlFor = input.id;
  box.append(l, input);
  return box;
}

// Save stays off until something changes.
export function saveOnChange(save, ...inputs) {
  save.disabled = true;
  for (const i of inputs) { i.addEventListener("input", () => { save.disabled = false; }); i.addEventListener("change", () => { save.disabled = false; }); }
}

// Where a message must be added to be seen: while one part of the page is in full screen, only what is inside it shows.
export const onTop = () => { const f = document.fullscreenElement; return f && f !== document.documentElement ? f : document.body; };

export function toast(text) {
  const t = make("div", "toast", text); t.setAttribute("role", "status");
  onTop().append(t);
  setTimeout(() => t.remove(), 2500);
}
