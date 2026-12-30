// Arriving here means signed out, so erase the saved copy of the data and the pass for the home address (same keys as store.js).
try { localStorage.removeItem("nightowl-saved-v1"); localStorage.removeItem("nightowl-home-pass"); } catch { /* nothing to do */ }
// Already signed in? (Opening NightOwl from a link or a notification can land here even with a valid sign-in.) Then go straight in.
fetch("/api/status", { cache: "no-store" }).then((r) => { if (r.ok) location.replace("/"); }).catch(() => {});
const form = document.getElementById("form"), err = document.getElementById("err"), pw = document.getElementById("p");
const go = document.getElementById("go"), show = document.getElementById("show");

show.addEventListener("click", () => {
  const hidden = pw.type === "password";
  pw.type = hidden ? "text" : "password";
  show.textContent = hidden ? "Hide" : "Show";
  show.setAttribute("aria-pressed", String(hidden));
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  err.textContent = "";
  go.disabled = true;
  try {
    const r = await fetch("/api/login", {
      method: "POST", headers: { "Content-Type": "application/json", "X-NightOwl": "1" },
      body: JSON.stringify({ username: form.username.value, password: pw.value }),
    });
    if (r.ok) { location.replace("/"); return; }
    err.textContent = r.status === 429 ? "Too many tries. Wait a few minutes." : r.status === 401 ? "Wrong username or password." : "Could not sign in. Try again.";
    pw.select();
  } catch {
    err.textContent = "Can't reach NightOwl.";
  }
  go.disabled = false;
});
