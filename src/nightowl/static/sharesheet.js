import { api, make } from "./api.js";

const OPTIONS = [[1, "1 day"], [7, "7 days"], [30, "30 days"], [0, "Never"]];
const when = (s) => (s == null ? "never expires" : `expires ${new Date(s * 1000).toLocaleDateString([], { month: "short", day: "numeric" })}`);

// Shows a small "make a link" card in `box`. `body` says what to share, e.g. {kind: "review", month: "2026-12"}.
export function openShare(box, body, title, onChange = () => {}) {
  let days = 7;
  const card = make("div", "card");
  card.append(make("b", "", `Share ${title}`),
    make("p", "sub", "Anyone with the link sees a frozen copy of this page only. It works for people who can reach this server."));
  const chips = make("div", "chips");
  OPTIONS.forEach(([d, label]) => {
    const c = make("button", "chip" + (d === days ? " on" : ""), label);
    c.type = "button";
    c.onclick = () => { days = d; [...chips.children].forEach((x) => x.classList.toggle("on", x === c)); };
    chips.append(c);
  });
  const go = make("button", "primary", "Create link"), out = make("div"), err = make("p", "sub warn-text");
  go.onclick = async () => {
    err.textContent = "";
    try {
      const r = await api("/api/shares", { ...body, days });
      const url = location.origin + r.path, text = make("div", "link-box", url), copy = make("button", "chip", "Copy link");
      copy.onclick = async () => { try { await navigator.clipboard.writeText(url); copy.textContent = "Copied"; } catch { getSelection().selectAllChildren(text); copy.textContent = "Press Ctrl+C"; } };
      out.replaceChildren(text, copy, make("p", "sub", "Copy it now: it is not shown again."));
      go.disabled = true;
      onChange();
    } catch (e) { err.textContent = e.message; }
  };
  const close = make("button", "chip", "Close"); close.onclick = () => box.replaceChildren();
  card.append(chips, go, close, err, out);
  box.replaceChildren(card);
}

export async function renderShares(box) {
  const list = await api("/api/shares"), card = make("div", "card");
  card.append(make("b", "", "Active links"));
  if (!list.length) card.append(make("p", "sub", "None."));
  for (const s of list) {
    const row = make("div", "test-row"), rev = make("button", "chip", "Revoke");
    rev.onclick = async () => { await api(`/api/shares/${s.id}/revoke`, {}); renderShares(box); };
    row.append(make("span", "", s.title), make("span", "sub", when(s.expires)), rev);
    card.append(row);
  }
  box.replaceChildren(card);
}
