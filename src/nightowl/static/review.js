import { $, api } from "./api.js";
import { renderDeck } from "./slides.js";
import { openShare, renderShares } from "./sharesheet.js";
import { reviewPicture } from "./picture.js";

let month = null, lastData = null; // "YYYY-MM"
const shiftMonth = (m, d) => { const [y, mo] = m.split("-").map(Number), t = new Date(y, mo - 1 + d, 1); return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}`; };
const titleOf = (m) => new Date(`${m}-01T12:00:00`).toLocaleDateString([], { month: "long", year: "numeric" }) + " in review";

export async function loadReview() {
  const data = await api("/api/review" + (month ? `?month=${month}` : ""));
  month = data.month; lastData = data;
  $("#rv-month").textContent = titleOf(month).replace(" in review", "");
  const now = new Date(), thisMonth = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  $("#rv-next").disabled = month >= thisMonth;
  renderDeck($("#rv-deck"), data, titleOf(month));
  $("#rv-share").disabled = !data.enough;
  $("#rv-picture").disabled = !data.enough;
  $("#rv-sheet").replaceChildren();
  await renderShares($("#rv-links"));
}

$("#rv-picture").addEventListener("click", async () => {
  const blob = await reviewPicture(lastData, titleOf(month)), a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = `nightowl-${month}.png`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
});
$("#rv-prev").addEventListener("click", () => { month = shiftMonth(month, -1); loadReview(); });
$("#rv-next").addEventListener("click", () => { month = shiftMonth(month, 1); loadReview(); });
$("#rv-share").addEventListener("click", () => openShare($("#rv-sheet"), { kind: "review", month }, titleOf(month), () => renderShares($("#rv-links"))));
