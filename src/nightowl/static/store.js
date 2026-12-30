// A copy of the last data, kept on this phone so the page can show something at once.
// It holds health data, so it is erased on sign-out and whenever the server says "login required",
// and anything older than a day is dropped. (login.js erases the same keys by name.) The pass for the home address (home.js) goes with it.
const KEY = "nightowl-saved-v1", PASS = "nightowl-home-pass", MAX_AGE = 24 * 3600 * 1000;

const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch { return {}; } };

export const saved = {
  get(name) {
    const e = read()[name];
    if (!e || typeof e.t !== "number") return null;
    if (Date.now() - e.t > MAX_AGE) { this.clear(); return null; }
    return e;
  },
  set(name, value) {
    try { localStorage.setItem(KEY, JSON.stringify({ ...read(), [name]: { t: Date.now(), v: value } })); } catch { /* full or private mode: skip */ }
  },
  clear() { try { localStorage.removeItem(KEY); localStorage.removeItem(PASS); } catch { /* nothing to do */ } },
};
