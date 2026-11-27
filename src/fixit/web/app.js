import { runWelcome, flowChart, SPRINT_NODES } from "/welcome.js";
import { TERMS, CONCEPTS } from "/guide.js";
TERMS.morale = ["Team morale", "How the team feels, from 0 to 100. Kind, honest messages and coaching lift it. Insults, mistakes and silence lower it. Low morale makes their work fail more, and if it falls too low the team gives up and the game is over. The chat has each teammate's morale and sanity."];
// Front end: draws server state, sends commands. No game rules live here (scores, costs, results all come from the server).
const root = document.getElementById("root");
const nav = document.getElementById("nav");
let csrf = "";
let me = null;
let seqCounter = 0;

const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) if (kid != null) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));  // text nodes only
  return el;
};
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
let lastPt = null;   // where the player last pressed, so confetti pops from the button they hit
document.addEventListener("pointerdown", (e) => { lastPt = { x: e.clientX, y: e.clientY }; }, true);
const fx = h("div", { id: "fx", "aria-hidden": "true" });
const toasts = h("div", { id: "toasts", role: "status", "aria-live": "polite" });
document.body.append(fx, toasts);

function playEnter() { if (REDUCED) return; root.classList.add("enter"); setTimeout(() => root.classList.remove("enter"), 1200); }
// a screen change animates in; refreshes of the game screen do not (no replaying on every poll)
const mount = (...nodes) => {
  document.getElementById("conflictwin")?.remove();   // a floating argument belongs to the game screen only
  const wasGame = !!document.getElementById("browser");
  root.replaceChildren(...nodes.filter(Boolean));
  document.body.classList.toggle("in-game", !!document.getElementById("browser"));
  if (!(wasGame && document.getElementById("browser"))) playEnter();
};

// Messages are small, sit in the bottom corner and never block clicks. Only results are shown (good, bad, warning):
// "info" messages are dropped, because the guide and the screen already say where you are.
function toast(kind, msg) {
  if (kind === "info") return;
  if ([...toasts.children].some((c) => c.dataset.msg === msg)) return;
  const t = h("div", { class: "toast " + kind, "data-msg": msg }, h("span", { class: "ti" }, ic({ good: "check", bad: "cross", warn: "warn" }[kind])), h("span", {}, msg));
  toasts.append(t);
  while (toasts.children.length > 2) toasts.firstChild.remove();
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 300); }, 3000);
}

function burst(n = 22) {
  if (REDUCED) return;
  const o = lastPt || { x: innerWidth / 2, y: innerHeight / 3 };
  for (let i = 0; i < n; i++) {
    const p = h("i", { class: "conf c" + (i % 5) });
    const a = Math.random() * Math.PI * 2, d = 60 + Math.random() * 120;
    p.style.left = o.x + "px"; p.style.top = o.y + "px";
    p.style.setProperty("--dx", Math.cos(a) * d + "px"); p.style.setProperty("--dy", Math.sin(a) * d - 60 + "px"); p.style.setProperty("--r", Math.random() * 720 - 360 + "deg");
    p.addEventListener("animationend", () => p.remove());
    fx.append(p);
  }
}

function shakeScreen() {
  if (REDUCED) return;
  root.classList.remove("shake"); void root.offsetWidth; root.classList.add("shake");
  setTimeout(() => root.classList.remove("shake"), 500);
}

function tween(el, from, to, fmt) {
  el.textContent = fmt(from);
  const t0 = performance.now();
  const step = (t) => { const p = Math.min(1, (t - t0) / 450); el.textContent = fmt(from + (to - from) * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
const SVG = "http://www.w3.org/2000/svg";
// Game art lives in /icons.svg: custom icons (i-*) and the cast (c-*). Never emoji.
function ic(name, cls = "") {
  const svg = document.createElementNS(SVG, "svg"), use = document.createElementNS(SVG, "use");
  svg.setAttribute("class", "ic" + (cls ? " " + cls : "")); svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "/icons.svg#" + (name.startsWith("c-") ? name : "i-" + name));
  svg.append(use); return svg;
}
// Each teammate has their own look; the face changes with the tone of the message (calm, pushy, panicked).
const CAST = { po: "marlo", dev1: "ines", dev2: "tobi", you: "you" };
function avatar(who, tone) {
  const name = CAST[who] || "heron", svg = ic("c-" + name + (name === "heron" || name === "you" ? "" : tone === "panicked" ? "-panic" : tone === "pushy" ? "-mad" : ""));
  svg.setAttribute("class", "av av-" + name);
  return svg;
}

// The session cookie is HttpOnly and lasts 8 hours; the CSRF token lives in memory and is re-issued after a refresh.
const saveCsrf = (v) => { csrf = v || ""; };   // kept in memory only: a refresh asks the server for a new token
async function api(path, method = "GET", body, retried = false) {
  const opt = { method, headers: { "Content-Type": "application/json" }, credentials: "same-origin" };
  if (csrf) opt.headers["X-CSRF-Token"] = csrf;
  if (body !== undefined) opt.body = JSON.stringify(body);
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (r.status === 403 && data.code === "CSRF_FAILED" && !retried && path !== "/api/v1/auth/csrf") {   // another tab rotated it
    saveCsrf((await api("/api/v1/auth/csrf")).csrf);
    return api(path, method, body, true);
  }
  if (r.status === 403 && data.code === "ACCOUNT_LOCKED" && path !== "/api/v1/auth/login") { saveCsrf(""); me = null; authScreen(); toast("bad", data.detail); }   // locked by the head admin while logged in
  if (r.status === 429 && (data.code === "RATE_LIMITED" || data.code === "AI_RATE_LIMITED")) rateLimited(data.detail, data.code);
  if (r.status === 429 && data.code === "LOCKED_OUT") lockAuth(60);   // too many sign-in, sign-up or reset tries: say so and freeze the form
  if (!r.ok) throw Object.assign(new Error(data.detail || data.code || r.statusText), { code: data.code, status: r.status });
  return data;
}
// Freezes the buttons and fields of the card on screen while the wait lasts, under the same countdown banner the other rate limits use.
function lockAuth(seconds) {
  showRateLimit({ tier: "normal", reason: null, auth: true, until: Date.now() + seconds * 1000, total: seconds });
  const dead = [...document.querySelectorAll(".card button:not(:disabled), .card input:not(:disabled), .card select:not(:disabled)")];
  dead.forEach((e) => { e.disabled = true; });
  setTimeout(() => dead.forEach((e) => { e.disabled = false; }), seconds * 1000);
}

// ------------------------------------------------------------ auth
// Strength hint under a new-password field, and a "Show" box so people can check what they typed (ASVS 2.1.8, 2.1.12).
function pwEye(input) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = (...d) => { const e = document.createElementNS(NS, "svg"); e.setAttribute("viewBox", "0 0 24 24"); e.setAttribute("width", "22"); e.setAttribute("height", "22"); e.setAttribute("fill", "none"); e.setAttribute("stroke", "currentColor"); e.setAttribute("stroke-width", "2"); e.setAttribute("stroke-linecap", "round"); e.setAttribute("stroke-linejoin", "round"); e.setAttribute("aria-hidden", "true");
    d.forEach(([t, attrs]) => { const n = document.createElementNS(NS, t); for (const k in attrs) n.setAttribute(k, attrs[k]); e.append(n); }); return e; };
  const eye = () => svg(["path", { d: "M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z" }], ["circle", { cx: 12, cy: 12, r: 3 }]);
  const eyeOff = () => svg(["path", { d: "M17.9 17.9A10.9 10.9 0 0 1 12 19C5 19 1 12 1 12a18 18 0 0 1 5.1-5.9M9.9 4.2A10.7 10.7 0 0 1 12 4c7 0 11 8 11 8a18 18 0 0 1-2.2 3.2M1 1l22 22" }]);
  const btn = h("button", { type: "button", class: "pweye", "aria-label": "Show password", "aria-pressed": "false" });
  btn.append(eye());
  btn.addEventListener("click", () => { const show = input.type === "password"; input.type = show ? "text" : "password"; btn.replaceChildren(show ? eyeOff() : eye()); btn.setAttribute("aria-label", show ? "Hide password" : "Show password"); btn.setAttribute("aria-pressed", String(show)); });
  setTimeout(() => { if (input.parentNode && !input.parentNode.classList.contains("pwwrap")) { const w = h("div", { class: "pwwrap" }); input.replaceWith(w); w.append(input, btn); } }, 0);
}
function pwHelpers(input) {
  const RULES = [["12 or more characters", (v) => v.length >= 12], ["A lowercase letter (a-z)", (v) => /[a-z]/.test(v)], ["A capital letter (A-Z)", (v) => /[A-Z]/.test(v)],
    ["A number (0-9)", (v) => /\d/.test(v)], ["A special character (! @ # $ ...)", (v) => /[^A-Za-z0-9]/.test(v)]];
  const items = RULES.map(([label]) => h("li", { class: "pwrule" }, h("span", { class: "pwmark", "aria-hidden": "true" }, "○"), label));
  const update = () => RULES.forEach(([, ok], i) => { const done = ok(input.value); items[i].classList.toggle("done", done); items[i].firstChild.textContent = done ? "✓" : "○"; });
  input.addEventListener("input", update);
  pwEye(input);
  return [h("ul", { class: "pwrules", "aria-live": "polite" }, items)];
}
// Registration is finished by the 6-digit code emailed to the new player: the account only works after the right code is entered.
function otpScreen(email, password, askNew, mailOk = true) {
  const code = h("input", { type: "text", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "6", placeholder: "000000", "aria-label": "6-digit code from your email" });
  const msg = h("div", { class: "err", role: "alert" }), info = h("p", { class: "muted" }, "We sent a 6-digit code to ", h("b", {}, email), ". It is valid for 10 minutes and works once.");
  const warn = h("div", { class: "err", role: "alert", hidden: mailOk }, "Email is not set up on this server, so no code was sent. Ask the person who runs the game to set up mail.");
  const resend = h("button", { type: "button", class: "link" }, "Send a new code");
  let wait = 0, tick = null;
  const cool = (s) => { wait = s; clearInterval(tick); const paint = () => { resend.disabled = wait > 0; resend.textContent = wait > 0 ? `Send a new code (${wait}s)` : "Send a new code"; }; paint(); tick = setInterval(() => { wait -= 1; if (!resend.isConnected || wait <= 0) clearInterval(tick); paint(); }, 1000); };
  const ask = async () => { msg.textContent = ""; try { const r = await api("/api/v1/auth/resend-verification", "POST", { email }); info.textContent = r.mail_configured === false ? "No email can be sent from this server right now." : "A new code is on its way."; warn.hidden = r.mail_configured !== false; cool(30); } catch (e) { msg.textContent = e.message; } };
  resend.addEventListener("click", ask);
  const verify = async (ev) => {
    ev.preventDefault(); msg.textContent = "";
    if (!/^\d{6}$/.test(code.value.trim())) { msg.textContent = "Type the 6 digits from the email."; return; }
    try {
      await api("/api/v1/auth/verify-otp", "POST", { email, code: code.value.trim() });
      toast("good", "Email confirmed. Log in to start."); authScreen(email);   // the login needs its own picture test, so the person types the password once more
    } catch (e) { msg.textContent = e.message; code.select(); }
  };
  mount(h("section", { class: "card narrow" }, h("h2", {}, "Check your email"), info, warn,
    h("form", { onsubmit: verify }, h("label", { for: "otp6" }, "6-digit code"), (code.id = "otp6", code), msg,
      h("div", { class: "row" }, h("button", { class: "primary", type: "submit" }, "Verify and continue"), resend, h("button", { type: "button", class: "link", onclick: authScreen }, "Back")))));
  code.focus();
  if (askNew) ask(); else cool(30);
}

// The picture test is a popup that opens when the person presses a button (Log in, Register, Forgot password); the letters typed there go with the request.
// A server without the picture test answers 404 to the picture request, and then no popup opens. One picture works once, so every press fetches a new one.
function captchaGate(err) {
  const cap = { token: null, answer: "" };
  const img = h("img", { class: "captcha-img", alt: "Picture test: letters to type", width: "180", height: "60" });
  const input = h("input", { id: "captcha", autocomplete: "off", maxlength: "8", "aria-label": "Type the letters from the picture" });
  const note = h("div", { class: "err", role: "alert" });
  const load = async () => { const r = await api("/api/v1/auth/captcha"); cap.token = r.token; img.src = r.image; input.value = ""; note.textContent = ""; };
  const ready = async () => {
    try { await load(); } catch (e) { if (e.code === "LOCKED_OUT") return false; cap.token = null; return true; }   // the server does not ask for a picture test
    return new Promise((done) => {
      const dlg = h("dialog", { class: "captcha-dlg", "aria-labelledby": "captcha-h" },
        h("form", { method: "dialog", onsubmit: (e) => {
          e.preventDefault();
          if (!input.value.trim()) { note.textContent = "Type the letters you see."; input.focus(); return; }
          cap.answer = input.value; finish(true);
        } },
          h("h3", { id: "captcha-h" }, "Prove you are a person"), h("p", { class: "muted" }, "Type the letters you see."), img, input, note,
          h("button", { class: "primary cap-go", type: "submit" }, "Continue"),
          h("div", { class: "cap-sub" }, h("button", { type: "button", onclick: () => load().catch(() => {}) }, "New picture"), h("button", { type: "button", onclick: () => finish(false) }, "Cancel"))));
      const finish = (ok) => { dlg.close(); dlg.remove(); done(ok); };
      dlg.addEventListener("cancel", (e) => { e.preventDefault(); finish(false); });   // Esc
      document.body.append(dlg); dlg.showModal(); input.focus();
    });
  };
  return { ready, load: () => {}, withCap: (body) => (cap.token ? { ...body, captcha: cap.token, captcha_answer: cap.answer } : body) };
}

const authField = (f, id, label, type = "text") => { f[id] = h("input", { id, type, autocomplete: type === "password" ? "current-password" : "off" }); return [h("label", { for: id }, label), f[id]]; };

function authScreen(email = "") {
  if (typeof email !== "string") email = "";   // used as a click handler too
  if (/^#invite=\d{6}$/.test(location.hash) || location.hash.includes("staff")) return registerScreen();   // the emailed instructor link opens sign-up
  nav.replaceChildren();
  const err = h("div", { class: "err", role: "alert" }), f = {}, gate = captchaGate(err);
  if (location.hash === "#forgot") { err.className = "good-msg"; err.textContent = "Type your email, then press Forgot password? and we will send you a reset link."; }   // from the "your account changed" email
  const otpBox = h("div", { hidden: true }, ...authField(f, "otp", "Authenticator code (6 digits)"));
  const forgot = h("button", { type: "button", class: "link", onclick: async () => {
    err.className = "err"; err.textContent = "";
    if (!f.email.value) { err.textContent = "Type your email first."; return; }
    if (!(await gate.ready())) return;
    try {
      await api("/api/v1/auth/password-reset/request", "POST", gate.withCap({ email: f.email.value }));
      err.className = "good-msg"; err.textContent = "Success: a reset link was sent to " + f.email.value.trim() + ". Check your inbox.";
    } catch (e) { err.className = "err"; err.textContent = e.code === "NOT_REGISTERED" ? "This email is not registered." : e.message; }
    gate.load();
  } }, "Forgot password?");
  const login = async () => {
    err.className = "err"; err.textContent = "";
    if (!f.email.value.trim() || !f.password.value) { err.textContent = "Type your email and password first."; return; }   // no picture test for an empty form
    if (!(await gate.ready())) return;
    try {
      const l = await api("/api/v1/auth/login", "POST", gate.withCap({ email: f.email.value, password: f.password.value, otp: f.otp.value.trim() || undefined }));
      saveCsrf(l.csrf);
      await start();
    } catch (e) {
      err.textContent = e.message; gate.load();
      if (e.code === "MFA_REQUIRED") otpBox.hidden = false;
      if (e.code === "EMAIL_NOT_VERIFIED") err.append(" ", h("button", { class: "link", onclick: () => otpScreen(f.email.value, f.password.value, true) }, "Enter the code (or get a new one)"));
    }
  };
  mount(h("section", { class: "card narrow" }, h("h2", {}, "Log in"),
    h("form", { onsubmit: (e) => { e.preventDefault(); login(); } },
      ...authField(f, "email", "Email", "email"), ...authField(f, "password", "Password", "password"), (pwEye(f.password), null), otpBox, err,
      h("button", { class: "primary auth-go", type: "submit" }, "Log in"),
      h("div", { class: "auth-links" }, forgot, h("button", { type: "button", class: "link", onclick: () => registerScreen() }, "Create an account")))));
  if (email) { f.email.value = email; f.password.focus(); }
}

function registerScreen() {
  nav.replaceChildren();
  const err = h("div", { class: "err", role: "alert" }), f = {}, gate = captchaGate(err);
  const invite = /^#invite=(\d{6})$/.exec(location.hash);   // the emailed instructor link opens sign-up with the code filled in
  const staff = location.hash.includes("staff") || !!invite;   // the staff sign-up is hidden: open the page as /play/#staff to see it
  const role = h("select", { id: "role", onchange: () => { codeBox.hidden = role.value !== "instructor"; classBox.hidden = role.value !== "student"; } }, h("option", { value: "student" }, "Student"), h("option", { value: "instructor" }, "Instructor"));
  const codeBox = h("div", { hidden: true }, ...authField(f, "code", "Instructor code (6 digits, from the head admin)"));
  const classBox = h("div", {}, ...authField(f, "cls", "Class code (optional: from your instructor)"));
  if (invite) { role.value = "instructor"; codeBox.hidden = false; classBox.hidden = true; f.code.value = invite[1]; }
  const register = async () => {
    err.className = "err"; err.textContent = "";
    if (!f.email.value.trim() || !f.password.value) { err.textContent = "Type your email and password first."; return; }   // no picture test for an empty form
    if (!(await gate.ready())) return;
    try {
      const body = { email: f.email.value, password: f.password.value, display_name: f.name.value.trim() || "Player", role: role.value };
      if (role.value === "instructor" && f.code.value) body.instructor_code = f.code.value;
      if (role.value === "student" && f.cls.value.trim()) body.cohort_code = f.cls.value.trim();
      const r = await api("/api/v1/auth/register", "POST", gate.withCap(body));
      if (r.join_code) alert("Your cohort join code: " + r.join_code);
      if (r.otp_required) return otpScreen(f.email.value, f.password.value, false, r.mail_configured !== false);   // the account is created but inactive until the emailed code is entered
      saveCsrf((await api("/api/v1/auth/login", "POST", { email: f.email.value, password: f.password.value })).csrf);
      await start();
    } catch (e) { err.textContent = e.message; gate.load(); }
  };
  mount(h("section", { class: "card narrow" }, h("h2", {}, "Create an account"),
    h("form", { onsubmit: (e) => { e.preventDefault(); register(); } },
      ...authField(f, "email", "Email", "email"), ...authField(f, "password", "Password", "password"), ...pwHelpers(f.password),
      ...authField(f, "name", "Display name (optional)"), ...(staff ? [h("label", { for: "role" }, "Role"), role] : []),
      codeBox, classBox, err,
      h("button", { class: "primary auth-go", type: "submit" }, "Register"),
      h("div", { class: "auth-links" }, h("button", { type: "button", class: "link", onclick: () => { history.replaceState(null, "", location.pathname); authScreen(); } }, "Already have an account? Log in")))));
}

// Links from the emails open /play/#verify=TOKEN or /play/#reset=TOKEN.
function linkScreen(kind, token) {
  history.replaceState(null, "", location.pathname);   // the token must not stay in the address bar
  const err = h("div", { class: "err", role: "alert" }), pw = h("input", { type: "password", autocomplete: "new-password" });
  const done = (msg) => mount(h("section", { class: "card narrow" }, h("p", {}, msg), h("button", { class: "primary", onclick: authScreen }, "Go to log in")));
  if (kind === "verify") return api("/api/v1/auth/verify-email", "POST", { token }).then(() => done("Email confirmed. You can log in now."), (e) => done(e.message));
  mount(h("section", { class: "card narrow" }, h("h2", {}, "Choose a new password"), h("label", {}, "New password"), pw, ...pwHelpers(pw), err,
    h("button", { class: "primary", onclick: () => api("/api/v1/auth/password-reset/confirm", "POST", { token, password: pw.value }).then(() => done("Password changed. Log in with the new one."), (e) => { err.textContent = e.message; }) }, "Change password")));
}

// Security: change password, and turn the authenticator app on or off.
async function securityScreen() {
  me = await api("/api/v1/me");
  const msg = h("div", { class: "err", role: "alert" }), box = h("div", {}), inp = (label, type = "password") => { const i = h("input", { type, autocomplete: "off" }); pwEye(i); return [h("label", {}, label), i, i]; };
  const delPw = h("input", { type: "password", autocomplete: "off" }), _e = pwEye(delPw), [l1, cur, c1] = inp("Current password"), [l2, nw, n1] = inp("New password");
  const say = (p, ok) => p.then(() => { msg.textContent = ok; }, (e) => { msg.textContent = e.message; });
  const draw = async () => {
    if (me.mfa) {
      const [l3, otp, o1] = inp("Code from your app", "text"), [l4, pw, p1] = inp("Your password");
      box.replaceChildren(h("p", { class: "acct-status on" }, "Authenticator app is ON"), h("p", { class: "muted" }, "To turn it off, enter a current code and your password."), h("div", { class: "acct-field" }, l3, o1), h("div", { class: "acct-field" }, l4, p1),
        h("button", { onclick: async () => { try { await api("/api/v1/auth/mfa/disable", "POST", { otp: otp.value, password: pw.value }); me.mfa = false; msg.textContent = ""; draw(); } catch (e) { msg.textContent = e.message; } } }, "Turn off"));
    } else {
      const [l3, otp, o1] = inp("Code from your app", "text");
      box.replaceChildren(h("p", { class: "acct-status off" }, "Authenticator app is OFF"), h("p", { class: "muted" }, "Adds a 6-digit code from your phone to every login."), h("button", { class: "primary", onclick: async () => {
        const s = await api("/api/v1/auth/mfa/setup", "POST", {});
        box.replaceChildren(h("p", {}, "In an authenticator app (Google Authenticator, Authy, 1Password) add a key by typing this setup key, time-based:"), h("pre", { class: "code" }, s.secret),
          h("div", { class: "acct-field" }, l3, o1), h("button", { class: "primary", onclick: async () => { try { const r = await api("/api/v1/auth/mfa/enable", "POST", { otp: otp.value }); me.mfa = true; msg.textContent = ""; await draw(); box.prepend(h("p", {}, "Save these recovery codes now. Each works once if you lose your phone, and they are not shown again:"), h("pre", { class: "code" }, r.recovery_codes.join("\n"))); } catch (e) { msg.textContent = e.message; } } }, "Turn on"));
      } }, "Set up"));
    }
  };
  await draw();
  const field = (label, input) => h("div", { class: "acct-field" }, label, input);
  const panel = (title, sub, ...kids) => h("section", { class: "acct-panel" }, h("h3", {}, title), sub ? h("p", { class: "muted" }, sub) : "", ...kids);
  mount(h("div", { class: "acct" },
    h("div", { class: "acct-head" }, h("button", { class: "a-back", onclick: start }, "Back"), h("h2", {}, "Account security")),
    me.mfa_required && !me.mfa ? h("div", { class: "acct-warn" }, "Instructors must turn on the authenticator app before opening student data.") : "",
    panel("Password", "Use at least 12 characters. A short phrase of several words works well.", field(l1, c1), field(l2, n1), ...pwHelpers(nw),
      h("button", { class: "primary", onclick: () => say(api("/api/v1/auth/password", "POST", { current: cur.value, new: nw.value }), "Password changed.") }, "Change password")),
    panel("Two-step login", "", box),
    panel("Your data", "Download everything we hold about you. Anonymous game moves stay for the study even if you delete your account.",
      h("button", { onclick: async () => { try { const d = await api("/api/v1/me/export"); const a = h("a", { href: URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })), download: "my-fixit-data.json" }); a.click(); } catch (e) { msg.textContent = e.message; } } }, "Download my data")),
    h("section", { class: "acct-panel danger" }, h("h3", {}, "Delete account"), h("p", { class: "muted" }, "Removes your name, email, chat text and login records. This cannot be undone."),
      field(h("label", {}, "Your password"), delPw),
      h("button", { class: "a-danger", onclick: async () => { if (!confirm("Delete your account? This cannot be undone.")) return; try { await api("/api/v1/me/erase", "POST", { password: delPw.value }); saveCsrf(""); me = null; authScreen(); } catch (e) { msg.textContent = e.message; } } }, "Delete my account")),
    msg));
}

async function start() {
  me = await api("/api/v1/me");
  nav.replaceChildren(...[h("span", { class: "muted" }, me.display_name + " · " + me.role + (me.class_name ? " · " + me.class_name : "") + " "), me.role === "student" ? h("button", { onclick: classScreen_student }, "Class") : null, h("button", { onclick: securityScreen }, "Security"), h("button", { onclick: logout }, "Log out")].filter(Boolean));
  if (me.role === "instructor") return me.mfa_required && !me.mfa ? securityScreen() : instructorScreen();
  if (!welcomed()) return runWelcome({ h, ic, mount, onDone: () => { markWelcomed(); afterWelcome(); } });   // right after sign-up, once per player
  return afterWelcome();
}
const afterWelcome = () => (me.consented ? (mainSprintSeen() ? setupRun() : mainSprintScreen()) : consentScreen());
const mainSprintKey = () => "mainSprintSeen:" + me.id;
const mainSprintSeen = () => { try { return localStorage.getItem(mainSprintKey()) === "1"; } catch (_) { return false; } };
const welcomeKey = () => "welcomed:" + me.id;
const welcomed = () => { try { return localStorage.getItem(welcomeKey()) === "1"; } catch (_) { return false; } };   // storage can be blocked: then the intro just shows again
const markWelcomed = () => { try { localStorage.setItem(welcomeKey(), "1"); } catch (_) { /* storage can be blocked */ } };

async function logout() { try { await api("/api/v1/auth/logout", "POST", {}); } catch (_) {} saveCsrf(""); me = null; authScreen(); }

function consentScreen() {
  mount(h("section", { class: "card narrow" }, h("h2", {}, "Before you play"),
    h("p", {}, "This pilot logs your game actions and the dialogue you see so your instructor and the research team can study learning. Transcripts are kept only for the pilot period."),
    h("p", { class: "muted" }, "We keep your email, display name, game moves, chat text and login times, on the host computer. The only message that leaves it is the email we send you to confirm your address or reset your password, through the mail server the host sets up. Under the Data Privacy Act of 2012 (RA 10173) you can download your data or delete your account at any time from Security."),
    h("button", { class: "primary", onclick: async () => { await api("/api/v1/consent", "POST", {}); start(); } }, "I agree")));
}

// What is the main Sprint? A flowchart of the five events with one line each on what you do. Shown once, before the first run.
function mainSprintScreen() {
  const nodes = [
    { icon: "clipboard", label: "Sprint Planning", sub: "Pick the work" }, { icon: "chat", label: "Daily Scrum", sub: "Say how it's going" },
    { icon: "hammer", label: "Work", sub: "Fix it, help the team" }, { icon: "flag", label: "Sprint Review", sub: "See what users think" },
    { icon: "bulb", label: "Retrospective", sub: "Choose one improvement" },
  ];
  mount(h("section", { class: "card wide mainsprint" }, h("h2", {}, ic("calendar"), " What is the main Sprint?"),
    flowChart({ h, ic }, nodes, "Next Sprint", 0),
    h("div", { class: "row" }, h("button", { class: "primary", onclick: () => { try { localStorage.setItem(mainSprintKey(), "1"); } catch (_) { /* storage can be blocked */ } setupRun(); } }, "Continue"))));
}

// Experimental: after a first win a run can take Heat modifiers.
const HEAT_TEXT = { no_assistant: "No AI Assistant", one_warning: "One warning ends the run", short_days: "Shorter working days",
  po_pressure: "Marlo wants extra status updates", harsh_reviews: "Reviewers go viral more often" };
// One card per project. Project 1 is authored; Projects 2 and 3 are written by the local AI while you play, and open after the one before is finished.
// The page's security policy blocks style="..." attributes, so the width is set through the element's style object instead.
const fillBar = (pct) => { const i = h("i"); i.style.width = pct + "%"; return i; };

function projectCard(p, start) {
  const state = p.n === 1 || p.status === "open" ? "open" : p.status === "locked" ? "locked" : "busy";
  const made = p.ai && p.ai.target ? Math.round(100 * p.ai.made / p.ai.target) : 0;
  const note = p.status === "locked" ? `Finish Project ${p.n - 1} to unlock it.`
    : state === "busy" ? (!p.ai ? "It is written for you by the local AI while you play Project 1." : p.ai.status === "failed" ? "The AI could not finish this one yet. It will try again." : `The AI is writing it for you… ${made}%`) : null;
  return h("div", { class: "pcard " + state }, h("small", {}, `Project ${p.n} · ${p.level}`),
    h("b", {}, p.title || (p.status === "locked" ? "A new project, written for you" : "Your new project")),
    p.themes && p.themes.length ? h("ol", { class: "pthemes" }, p.themes.map((t, i) => h("li", {}, h("i", {}, String(i + 1)), t))) : null,
    p.n > 1 && p.title ? h("span", { class: "pchip ai" }, "Written by the local AI") : null,
    state === "busy" && p.ai ? h("div", { class: "pbar", role: "progressbar", "aria-valuenow": String(made), "aria-valuemin": "0", "aria-valuemax": "100" }, fillBar(made)) : null,
    note ? h("p", { class: "muted" }, note) : null,
    state === "open" ? h("button", { class: "primary", onclick: () => start(p) }, p.n === 1 ? "Start the run" : `Start Project ${p.n}`) : null);
}

// Developer shortcut (server started with FIXIT_DEBUG=1): throw away Projects 2 and 3 and watch the AI write new ones.
async function resetProjects() {
  try { await api("/api/v1/debug/projects/reset", "POST", {}); if (run) run.projAt = 0; } catch (e) { toast("warn", e.message); }
}

function projectPicker(start) {
  const box = h("div", { class: "pgrid", "aria-live": "polite" });
  let seen = false;
  const refresh = async () => {
    try { box.replaceChildren(...(await api("/api/v1/me/projects")).projects.map((p) => projectCard(p, start))); } catch (e) { if (!box.children.length) box.replaceChildren(h("p", { class: "err", role: "alert" }, "Could not load the projects: " + e.message)); }   // otherwise it just keeps what it shows
  };
  refresh();
  const t = setInterval(() => { if (box.isConnected) { seen = true; refresh(); } else if (seen) clearInterval(t); }, 4000);
  return box;
}

async function setupRun() {
  let un = { unlocks: [], heat: [] };
  try { un = await api("/api/v1/me/unlocks"); } catch (_) { return newRun(); }
  const err = h("div", { class: "err", role: "alert" });
  const start = (p) => {
    const opts = { heat: [], project: p.n };
    ((p.n === 1 && !tutorialDone()) ? startTutorial(opts, false) : newRun(opts)).catch((e) => { err.textContent = e.message; });   // first time: the tutorial comes first
  };
  mount(h("section", { class: "card wide newrun" }, h("h2", {}, ic("flag"), " New run"),
    h("div", { class: "nr-team" }, [["po", "Marlo", "Product Owner"], ["dev1", "Ines", "Developer"], ["dev2", "Tobi", "Developer"]].map(([id, n, r]) =>
      h("div", { class: "nr-mate" }, avatar(id, "calm"), h("b", {}, n), h("small", {}, r)))),
    projectPicker(start),
    me && me.debug ? h("div", { class: "rdebug" }, h("small", {}, "Debug"), h("div", {}, h("button", { class: "dbg", onclick: resetProjects }, "Reset Projects 2 and 3 and write new ones"))) : null,
    un.unlocks.length ? h("p", { class: "muted" }, "Unlocked from earlier runs: " + un.unlocks.filter((u) => u !== "heat").map(practiceName).join(", ")) : null,
    err, tutorialDone() ? h("div", { class: "row" }, h("button", { onclick: () => startTutorial({ heat: [] }, true).catch((e) => { err.textContent = e.message; }) }, "Replay the tutorial")) : null));
}

// ------------------------------------------------------------ game
const NAMES = { po: "Marlo (Product Owner)", dev1: "Ines (Developer)", dev2: "Tobi (Developer)" };
const FEATURE_NAMES = { delegate: "asking the team for help", practices: "practices", intents: "seeing what's coming", lanes: "seeing what's coming",
  style: "style ranks", hand: "action cards", release: "releases", multiplier: "teamwork bonuses", momentum: "special moves" };

// ---- Tap a word to see what it means in everyday language (the word list lives in guide.js)
const tipEl = h("div", { id: "tip", role: "tooltip", hidden: true });
document.body.append(tipEl);
document.addEventListener("click", () => { tipEl.hidden = true; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") tipEl.hidden = true; });
function showTip(anchor, t) {
  tipEl.replaceChildren(h("b", {}, t[0]), h("span", {}, t[1]));
  tipEl.hidden = false;
  const r = anchor.getBoundingClientRect(), tw = Math.min(300, innerWidth - 16);
  tipEl.style.width = tw + "px";
  tipEl.style.left = Math.max(8, Math.min(innerWidth - tw - 8, r.left)) + "px";
  const below = r.bottom + 8, th = tipEl.offsetHeight;
  tipEl.style.top = (below + th > innerHeight - 8 ? Math.max(8, r.top - th - 8) : below) + "px";
}
// A small "?" opens the explanation. The words themselves are plain text, so they never get in the way of a click (a "?" can sit in a corner of a button).
function help(key, label, corner = false) {
  const t = TERMS[key];
  if (!t) return null;
  const open = (e) => { e.stopPropagation(); e.preventDefault(); showTip(e.currentTarget, t); };
  return h("span", { class: "term-q" + (corner ? " corner" : ""), tabindex: "0", role: "button", "aria-label": `What does "${label || t[0]}" mean?`, title: "What does this mean?", onclick: open,
    onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") open(e); } }, "?");
}
function term(key, label) {
  const t = TERMS[key];
  if (!t) return label || key;
  const open = (e) => { e.stopPropagation(); showTip(e.currentTarget, t); };
  return h("span", { class: "term", tabindex: "0", role: "button", "aria-label": `${label || t[0]}. What does this mean?`, onclick: open,
    onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(e); } } }, label || t[0]);
}

// ---- "New idea" cards: teach one concept the first time it matters, then never again
let seen = new Set();
const seenKey = () => "seen:" + (me ? me.id : "x");
function loadSeen() { try { seen = new Set(JSON.parse(localStorage.getItem(seenKey()) || "[]")); } catch (_) { seen = new Set(); } }
function markSeen(id) { seen.add(id); try { localStorage.setItem(seenKey(), JSON.stringify([...seen])); } catch (_) { /* storage can be blocked */ } }
function conceptFor(s) {
  const x = s.x || {}, f = new Set(x.features || []), build = s.stage === "BUILD";
  // Only the ideas a beginner really needs, in the order they come up. Everything else is learned by doing.
  const checks = [
    ["welcome", s.stage === "PLANNING" && s.sprint === 1],
    ["standup", s.stage === "STANDUP" && !!s.standup],
    ["bug", build && !s.open_card && s.pile.some((c) => c.type === "fix" && c.state === "pile")],
    ["team", !!x.team && build && !s.work],
    ["test", !!(s.work && s.work.last_run)],
    ["dod", !!(s.work && s.work.last_run && s.work.last_run.all_pass)],
    ["review_changes", s.pile.some((c) => c.review)],
    ["stuck", !!x.team && Object.values(x.team).some((m) => m.stuck)],
    ["outage", s.pile.some((c) => c.outage && c.state !== "done")],
    ["wave", !!(x.wave && !x.wave.failed)],
    ["practices", !!(x.shop && f.has("practices"))],
    ["hand", f.has("hand") && !!x.hand && build],
    ["release", f.has("release") && build],
    ["boss", !!x.boss_live],
  ];
  const hit = checks.find(([id, ok]) => ok && !seen.has(id) && CONCEPTS[id]);
  return hit ? hit[0] : null;
}
const conceptLayer = h("div", { id: "concept", hidden: true });
document.body.append(conceptLayer);
function showConcept(id) {
  const c = CONCEPTS[id];
  run.modal = id;
  const ok = h("button", { class: "primary", onclick: () => { markSeen(id); run.modal = null; conceptLayer.hidden = true; conceptLayer.replaceChildren(); run.sig = null; render(); } }, "Got it");
  conceptLayer.replaceChildren(h("div", { class: "concept-card", role: "dialog", "aria-modal": "true", "aria-labelledby": "concept-title" },
    h("span", { class: "heron", "aria-hidden": "true" }, ic("c-heron-cheer")),
    h("div", { class: "concept-body" }, h("small", { class: "newidea" }, "New idea"), h("h2", { id: "concept-title" }, c.title), h("p", {}, c.text),
      c.terms.length ? h("div", { class: "row terms" }, h("span", { class: "muted small" }, "Words to know:"), c.terms.map((k) => term(k))) : null,
      h("div", { class: "row" }, ok))));
  conceptLayer.hidden = false;
  ok.focus();
}
let run = null;      // {id, lastSeq, lastLine, state, lines[], wall[]}
let timers = [];

async function newRun(opts = {}) {
  const r = await api("/api/v1/runs", "POST", opts);
  run = { id: r.id, lastSeq: 0, lastLine: 0, state: r.state, lines: [], wall: [], lastTick: performance.now(), busy: false, notes: [] };
  loadSeen();
  timers.forEach(clearInterval);
  timers = [setInterval(poll, 1000), setInterval(tick, 1000)];
  await poll();
}

// The tutorial is a practice Sprint (its own throwaway run on the server) that runs BEFORE the real Sprint 1, so no Scrum scene can interrupt it.
async function startTutorial(after = {}, replay = false) {
  const r = await api("/api/v1/runs", "POST", { tutorial: true });
  run = { id: r.id, lastSeq: 0, lastLine: 0, state: r.state, lines: [], wall: [], lastTick: performance.now(), busy: false, notes: [], railOpen: true,
    tut: { step: 0, bubble: 0, phase: "talk", clicks: 0, key: null, view: null, cache: {}, after, replay, finished: false }, unread: {} };
  loadSeen();
  timers.forEach(clearInterval);
  timers = [setInterval(poll, 1000)];
  await poll();
}

// Teammates' messages are not dumped on the screen together: they are queued and shown one at a time, with a pause that depends on the length,
// so a conversation reads as it would in real time. Your own lines show at once.
function revealDelay(l) { return Math.min(2200, (l.tone === "heated" ? 650 : 900) + String(l.text || "").length * 22); }
function revealLine(l) {
  run.lines.push(l);
  if (run.chatBusy && l.speaker !== "you" && --run.chatBusy.left <= 0) run.chatBusy = null;   // every addressed teammate has answered
}
function drainQueue(mine) {
  if (mine.draining) return;
  mine.draining = true;
  const step = () => {
    if (run !== mine || !mine.queue.length) { mine.draining = false; if (run === mine) render(); return; }
    revealLine(mine.queue.shift());
    render();
    setTimeout(step, mine.queue.length ? revealDelay(mine.queue[0]) : 0);
  };
  setTimeout(step, revealDelay(mine.queue[0]));
}
function flushQueue() { if (run && run.queue) while (run.queue.length) revealLine(run.queue.shift()); }

async function poll() {
  if (!run || run.busy || run.polling) return;   // one request at a time: on a slow connection a second poll would bring the same lines twice
  const mine = run;
  mine.polling = true;
  try {
    const r = await api(`/api/v1/runs/${mine.id}/state?since=${mine.lastSeq}&since_line=${mine.lastLine}`);
    if (run !== mine) return;   // the player moved on to another run while this answer was on its way
    run.lastSeq = r.seq; run.state = r.state;
    if (run.chatSprint != null && r.state.sprint !== run.chatSprint) { run.lines = []; run.queue = []; run.chatSprint = r.state.sprint; }   // a new Sprint starts with an empty chat, and its first lines still arrive
    run.queue = run.queue || [];
    for (const l of r.lines) {
      if (l.id <= run.lastLine) continue;   // already seen: never show a line twice
      run.lastLine = l.id;
      if (l.speaker === "you") revealLine(l); else run.queue.push(l);
    }
    if (run.queue.length) drainQueue(run);
    if (run.chatBusy && Date.now() >= run.chatBusy.until) run.chatBusy = null;
    collect(r.events);
    if (r.state.status === "ended") { flushQueue(); finishRun(); return; }
    if (Date.now() - (run.projAt || 0) > ((me && me.debug) ? 4000 : 10000)) { run.projAt = Date.now(); api("/api/v1/me/projects").then((pr) => { run.projects = pr.projects; }).catch(() => {}); }
    render();
    if (run.offline) { run.offline = false; toast("good", "Back online."); }
  } catch (e) {
    if (e.status === 401) authScreen();
    else if (!e.status) { if (run && !run.offline) { run.offline = true; toast("warn", "Lost the connection to the game. Retrying..."); } }   // a server restart is not an error to spam the console with
    else console.error("poll/render failed:", e);
  } finally { mine.polling = false; }
}

async function tick() {
  const st = run && run.state;
  const feeding = !!(st && st.x && st.x.calm && !st.x.tutorial && st.x.feed && st.x.feed.left_today > 0);   // learning mode: the only thing on a clock is the live feed of new items
  if (!st || st.status !== "active" || st.stage !== "BUILD" || run.modal || (st.x && st.x.calm && !feeding)) { run && (run.lastTick = performance.now()); return; }
  const now = performance.now(), ms = Math.round(now - run.lastTick);
  run.lastTick = now;
  try { await api(`/api/v1/runs/${run.id}/tick`, "POST", { real_ms: ms }); } catch (_) {}
}

const MOOD_WHY = { mistake: "A mistake rattled the team", put_down: "Dropping an item hurt the team", skipped_checks: "Skipped checks worry the team", hidden_problem: "A hidden problem surfaced at the Review",
  offload_failed: "Letting you down hurts", assigned: "A new task wears on them", rested: "A quieter day helped them recover", conflict: "The fighting wears them down", finished: "Finishing it felt good", idle: "Being left out hurts", peer_support: "A teammate checked in", peer_drag: "A teammate's gloom rubbed off", board_pressure: "The board is leaning on Marlo", coached: "Being coached helped", honest_checks: "Honest work steadies the team" };
// experimental mechanics: what each new event says when it happens
const XTOAST = {
  penalty: (e) => ["bad", `Mistake: Grade −${e.grade}, trust −${e.trust} for the whole team`],
  item_put_down: (e) => ["bad", `Put down "${e.title}": Grade −${e.grade}, trust −${e.trust} for both teammates` + (e.rating > 0 ? `, rating −${e.rating.toFixed(1)} stars` : "")],
  help_answered: (e) => [e.delta >= 0 ? "good" : "bad", `${e.feedback} (trust ${e.delta >= 0 ? "+" : "−"}${Math.abs(e.delta)})`],
  help_solved: () => ["good", "Solved! They trust their own work more."],
  help_challenge: () => ["bad", "That did not work. They lose some trust."],
  practice_gained: (e) => ["good", (e.duo ? "Combo unlocked: " : "New practice: ") + practiceName(e.practice)],
  practice_evolved: (e) => ["good", practiceName(e.practice) + " levelled up"],
  practice_unlocked: (e) => ["info", practiceName(e.practice) + " can now appear in the shop"],
  spot_check: () => ["warn", "Spot check! Marlo is checking your work"],
  last_stand: () => ["bad", "Last stand: one more slip and you're found out. A clean, honest push pulls you back."],
  clutch: (e) => ["good", "Clutch save! Suspicion " + e.cover],
  director: (e) => e.action === "relief" ? ["info", "Marlo gives everyone " + e.minutes + " more minutes"] : ["warn", "Things are quiet. New work arrives"],
  bounty_paid: (e) => ["good", "Bounty paid: +" + e.points + " pts"],
  interest_paid: (e) => ["good", "Interest on saved points: +" + e.points],
  comeback_offered: () => ["info", "Comeback: extra Focus and a bounty ticket this sprint"],
  ultimate_used: (e) => ["good", ULTIMATES[e.kind] ? ULTIMATES[e.kind].name + "!" : "Ultimate used"],
  style_ranked: (e) => ["info", "Sprint style rank: " + e.rank],
  achievement: () => ["good", "Achievement: a whole sprint with no bluffing"],
  card_reset: () => ["good", "Retrospective: card calmed down"],
  sprint_goal: (e) => e.met ? ["good", `Sprint goal met: ${e.shipped} of ${e.target} sent (+${e.points} pts)`]
    : ["bad", `Sprint goal missed: ${e.shipped} of ${e.target} sent. A strike and Suspicion +${e.cover}`],
  release_shipped: (e) => e.failed ? ["bad", `Release shipped with a bug inside: bonus lost (${e.points} pts)`] : ["good", `Release shipped: ${e.base} × ${e.mult} = ${e.points} pts`],
  mood_changed: (e) => MOOD_WHY[e.why] ? [e.d_morale < 0 || e.d_sanity < 0 ? "bad" : "good", `${MOOD_WHY[e.why]}: ${who(e.dev)}'s morale ${e.d_morale > 0 ? "+" : ""}${e.d_morale}${e.d_sanity < 0 ? `, sanity ${e.d_sanity}` : ""}`] : e.why === "unheard" ? ["warn", `${who(e.dev)} feels unheard: nobody talked to them since the last Daily Scrum (morale ${e.d_morale})`]
    : e.d_morale < 0 || e.d_sanity < 0 ? ["bad", `${who(e.dev)}: ${[e.d_morale < 0 ? `morale ${e.d_morale}` : "", e.d_sanity < 0 ? `sanity ${e.d_sanity}` : ""].filter(Boolean).join(", ")}`]
    : e.d_morale > 0 ? ["good", `${who(e.dev)}'s morale +${e.d_morale}`] : null,
  conflict_started: (e) => ["bad", `${who(e.a)} and ${who(e.b)} are arguing in Slackish. Settle it before it spreads.`],
  conflict_break: (e) => ["bad", `${who(e.dev)} stormed off: their work is blocked until you settle the argument`],
  conflict_resolved: (e) => ["good", `${who(e.a)} and ${who(e.b)} settled it ${HOW[e.how] || ""}`],
  conflict_hearing: () => ["good", "They are explaining their sides in #teammates. Answer both of them there."],
  conflict_hearing_meh: () => ["warn", "Not enough yet: say what you heard from each of them."],
  conflict_hearing_failed: (e) => ["bad", e.why === "rude" ? "That answer made it worse. The hearing is over." : "You took too long: they lost patience and the argument is back."],
  conflict_unmoved: () => ["warn", "They are too upset to listen. Lift their morale in the chat first."],
  conflict_dismissed: () => ["bad", "Telling them to stop made it worse"],
  conflict_cost: () => ["bad", "Users can feel a team at war with itself: rating −0.2"],
  mood_low: (e) => ["warn", `${who(e.dev)}'s ${e.what} is getting low. Talk to them in Slackish.`],
  tolerance_changed: (e) => [e.delta > 0 ? "good" : "warn", `${who(e.dev)}'s tolerance ${e.delta > 0 ? "+" : "−"}${Math.abs(e.delta)}`],
  trust_changed: (e) => e.delta ? [e.delta > 0 ? "good" : "warn", `${who(e.dev)}'s trust ${e.delta > 0 ? "+" : "−"}${Math.abs(e.delta)}%`] : null,   // only when something you did changed it
  offload_result: (e) => [e.ok ? "good" : "bad", e.ok ? `${who(e.dev)} finished “${e.title}”` : `${who(e.dev)} couldn't finish “${e.title}”. It's back with you`],
  hidden_problem: (e) => e.harder ? ["warn", `A hidden problem came out: ${e.items} harder item${e.items > 1 ? "s" : ""} will be in your next Sprint`] : ["bad", "A problem you hid in the Daily Scrum came out and cost you rating"],
  standup_answered: (e) => e.rating ? ["good", `Rating +${e.rating}`] : null,
  card_sent_back: () => ["info", "Sent back to the team"],
  change_fixed: () => ["good", "Change fixed"],
  deck_changed: (e) => ["info", e.added ? `Added a ${CARD_KINDS[e.added][0]} card to your deck` : `Removed a ${CARD_KINDS[e.removed][0]} card`],
  hand_drawn: (e) => ["info", `New hand: ${e.cards.map((k) => CARD_KINDS[k][0]).join(", ")}`],
  dev_started: (e) => ["info", `${who(e.dev)} started working on it`],
  dev_done: (e) => ["good", `${who(e.dev)} finished! Check the work before it goes to users`],
  dev_stuck: (e) => ["bad", `${who(e.dev)} is stuck and has stopped working`],
  dev_unblocked: (e) => ["good", `${who(e.dev)} is back to work`],
  dev_still_stuck: (e) => ["bad", `${who(e.dev)} was stuck too long: the request got louder`],
  combo: (e) => ["good", `Combo ${e.count}! +${e.points} bonus points`],
  combo_broken: (e) => ["bad", `Combo broken: ${e.why}`],
  outage: (e) => ["bad", `Production outage! Users can't use the app. Fix it within ${e.minutes} min`],
  outage_fixed: (e) => ["good", `Outage fixed! +${e.points} pts, rating +${e.rating}`],
  outage_missed: (e) => ["bad", `The outage dragged on: rating ${e.rating}, Suspicion +${e.cover}`],
  urgent: (e) => ["warn", `Marlo: "This one is urgent!" Done within ${e.minutes} min pays +${e.points}`],
  speed_result: (e) => e.tier === "slow" ? ["warn", "Slow fix: no speed bonus"] : ["good", e.tier === "perfect" ? `PERFECT FIX! +${e.points}` : `Fast fix +${e.points}`],
  quick_save: (e) => ["good", `Quick save! +${e.points}`],
  wave: (e) => ["bad", `BUG WAVE! Clear all ${e.ids.length} in ${e.minutes} min: +${e.points}`],
  wave_progress: (e) => ["good", `${e.left} to go`],
  wave_clear: (e) => ["good", `WAVE CLEARED! +${e.points}`],
  wave_failed: () => ["bad", "The wave got away from you"],
  sprint_dealt: (e) => ["info", e.boss ? "Boss sprint: " + (BOSSES[e.boss] || {}).name : "Sprint " + e.sprint + " dealt"],
};

function collect(events) {
  for (const e of events) {
    const t = e.type;
    if (t === "card_revealed" || t === "offload_result" || (t === "card_spawned" && e.card_type === "help_call")) bump("github");   // something new to look at in GitHab
    if (REVIEWABLE.has(t) || t === "rating_resolved") bump("play");                                                                   // users have said something
    if (XTOAST[t]) { const r = XTOAST[t](e); if (r) toast(r[0], r[1]); if (["clutch", "practice_gained", "combo", "outage_fixed", "quick_save", "wave_clear"].includes(t) || (t === "speed_result" && e.tier === "perfect")) burst(); if (["last_stand", "outage", "dev_stuck", "combo_broken", "wave"].includes(t)) shakeScreen(); }
    if (t === "dev_started") markSeen("demo_give");
    if (["pushed", "push_blocked", "review_resolved", "rating_resolved", "attack_check_resolved", "warning_issued", "contradiction_detected", "card_escalated", "call_missed"].includes(t)) {
      run.wall.push(e); react(e);
    }
  }
}

const wallText = (e) => ({
  pushed: `Sent to users: ${e.label} (${e.points >= 0 ? "+" : ""}${e.points} pts${e.held ? ", waiting in the release" : ""}${e.mult ? `, ×${e.mult}` : ""})`, push_blocked: `Blocked: that fix crashes the app (${e.points} pts)`,
  review_resolved: "Reviews are in.", rating_resolved: `Rating moved ${e.delta >= 0 ? "+" : ""}${e.delta}`,
  attack_check_resolved: `Security attack on ${e.ticket}: ${e.rating} rating, ${e.points} points`, warning_issued: `Strike ${e.warnings} from management`,
  contradiction_detected: "A teammate noticed your standup answer was wrong: Suspicion +" + e.cover, card_escalated: `A request got louder: now a ${["message", "call", "meeting"][e.level]}`, call_missed: "You missed a call: Energy down",
}[e.type]);

function react(e) {
  const t = e.type;
  if (t === "pushed") { if (e.points > 0) { toast("good", wallText(e)); burst(); } else toast("bad", wallText(e)); }
  else if (t === "push_blocked" || t === "warning_issued") { toast("bad", wallText(e)); shakeScreen(); }
  else if (t === "attack_check_resolved" || t === "call_missed") toast("bad", wallText(e));
  else if (t === "contradiction_detected") toast("warn", wallText(e));   // "getting louder" is already shown on the card itself
  else if (t === "rating_resolved") toast(e.delta >= 0 ? "good" : "bad", wallText(e));
}

async function cmd(type, payload = {}) {
  if (type !== "run_script" && type !== "toggle_dod") run.runs = null;   // test results show until the player changes the fix; ticking the Done checklist keeps them
  run.busy = true;
  seqCounter = Math.max(seqCounter + 1, Date.now());
  try {
    const r = await api(`/api/v1/runs/${run.id}/commands`, "POST", { client_seq: seqCounter, type, payload });
    run.state = r.state; run.lastSeq = r.seq; collect(r.events);
    run.error = "";
  } catch (e) { run.error = e.message; }
  run.busy = false;
  await poll();
  if (run.state.status === "ended") return finishRun();
}

// A run can end from a command or from the chat (the team gives up): show the right ending once.
function finishRun() {
  if (run.endShown) return;
  run.endShown = true;
  if (run.state.ending === "lose_morale") { timers.forEach(clearInterval); return moraleOver(); }
  return debrief();
}
function moraleOver() {
  for (const layer of [sceneLayer, conceptLayer, confirmLayer]) { layer.hidden = true; layer.replaceChildren(); }   // nothing from the lost run stays on top
  run.modal = null;
  const close = () => document.getElementById("gameover")?.remove();
  document.body.append(h("div", { id: "gameover", class: "gameover", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "go-title", "aria-describedby": "go-text" },
    h("div", { class: "gocard" }, h("div", { class: "hero", "aria-hidden": "true" }, ic("c-heron-oops")), h("h2", { id: "go-title" }, "Team Morale Is Too Low!"),
      h("p", { id: "go-text" }, "Your team has lost hope and can no longer continue. Restart the game to try again."),
      h("div", { class: "row" }, h("button", { class: "primary", id: "go-restart", onclick: () => { close(); setupRun(); } }, "Restart the game"), h("button", { onclick: () => { close(); debrief(); } }, "See what happened")))));
  document.getElementById("go-restart").focus();
}

// The status meters are built ONCE. After that only their numbers, bars and colours change, in place,
// so icons never flash and nothing is re-created when you click something.
const METER_DEFS = [["Rating", "rating", "star", "sky", false], ["Points", "points", "coin", "yellow", false], ["Cover", "suspicion", "search", "lav", true],
  ["Focus", "energy", "bolt", "mint", true], ["Warnings", "strikes", "warn", "coral", false], ["Clock", "clock", "clock", "white", false], ["Morale", "morale", "chat", "mint", true]];
function buildMeters() {
  return h("div", { id: "meters", role: "group", "aria-label": "Your status" }, METER_DEFS.map(([k, termKey, icon, tone, bar]) =>
    h("div", { class: `meter t-${tone}`, "data-k": k }, h("span", { class: "lbl", "aria-hidden": "true" }, ic(icon)), h("span", { class: "mname" }, term(termKey)), h("b", {}),
      bar ? h("div", { class: "bar" }, h("i", {})) : null)));
}
const METER_FMT = { Points: (n) => String(Math.round(n)) + (run && run.state && run.state.x && run.state.x.calm ? "%" : ""), Rating: (n) => n.toFixed(1), Cover: (n) => String(Math.round(n)), Focus: (n) => String(Math.round(n)) };
function syncMeters(s) {
  const root = document.getElementById("meters");
  if (!root) return;
  const calmMode = !!(s.x && s.x.calm);   // learning mode: Points are the Grade, and there is no Energy
  const m = s.meters, now = { Points: calmMode ? s.x.grade : m.points, Rating: Number(m.rating), Cover: m.cover, Focus: Math.round(m.focus || 0) };
  const prev = run.lastM;
  run.lastM = now;
  const tile = (k) => root.querySelector(`[data-k="${k}"]`);
  for (const k of Object.keys(now)) {
    const t = tile(k), b = t.querySelector("b"), txt = METER_FMT[k](now[k]);
    if (b.dataset.v === undefined || b.dataset.v === "") { b.textContent = txt; b.dataset.v = txt; }
    else if (b.dataset.v !== txt) {
      const a = prev ? prev[k] : now[k], good = k === "Cover" ? now[k] < a : now[k] > a;
      b.dataset.v = txt;
      if (REDUCED || !prev) b.textContent = txt;
      else {
        const chip = h("span", { class: "delta " + (good ? "good" : "bad") }, (now[k] > a ? "+" : "−") + METER_FMT[k](Math.abs(now[k] - a)));
        t.classList.add(good ? "gain" : "loss"); t.append(chip);
        chip.addEventListener("animationend", () => { chip.remove(); t.classList.remove("gain", "loss"); });
        tween(b, a, now[k], METER_FMT[k]);
      }
    }
  }
  tile("Rating").classList.toggle("low", m.rating < 3);
  tile("Cover").classList.toggle("low", m.cover >= 70); tile("Cover").querySelector(".bar i").style.width = Math.max(0, Math.min(100, m.cover)) + "%";
  tile("Focus").hidden = calmMode;
  if (!calmMode) { tile("Focus").classList.toggle("low", m.focus < 30); tile("Focus").querySelector(".bar i").style.width = Math.max(0, Math.min(100, m.focus)) + "%"; }
  const pn = tile("Points").querySelector(".mname");
  if (calmMode && pn && !pn.dataset.grade) { pn.dataset.grade = "1"; pn.replaceChildren(term("grade")); }
  tile("Cover").hidden = calmMode;   // the fake-résumé idea is not part of learning mode
  const w = tile("Warnings"); w.hidden = calmMode || !s.warnings; w.classList.add("low"); w.querySelector("b").textContent = String(s.warnings);
  tile("Clock").hidden = calmMode;   // nothing is timed in learning mode, so no clock
  const mo = tile("Morale"), tm = s.x && s.x.team_mood;   // the team's morale is always in view: it decides whether the game can continue
  mo.hidden = !tm || !!s.x.tutorial;
  if (tm) {
    const lowest = Math.min(tm.morale, tm.sanity);
    mo.querySelector("b").textContent = String(tm.morale);
    mo.querySelector(".bar i").style.width = Math.max(2, tm.morale) + "%";
    mo.classList.toggle("low", lowest < 35); mo.title = `Team morale ${tm.morale}, sanity ${tm.sanity}. The team gives up under ${tm.floor}.`;
    mo.dataset.tone = lowest >= 60 ? "good" : lowest >= 35 ? "mid" : "bad";
  }
  const clk = tile("Clock").querySelector("b"), ct = s.clock_min + " min";
  if (!calmMode && clk.textContent !== ct) clk.textContent = ct;
}

const STAGE_FLOW = [["PLANNING", "Sprint Planning"], ["STANDUP", "Daily Scrum"], ["BUILD", "Work"], ["REVIEW", "Sprint Review"], ["RETRO", "Retrospective"]];
// The fake apps. Each game feature lives in one of them. Rename here to rebrand.
const APPS = [
  { id: "slack", name: "Slackish", icon: "chat", tag: "Team chat", url: "slackish.fake/scrumcorp/team-chat" },
  { id: "github", name: "GitHab", icon: "branch", tag: "Your to-do list and the code", url: "githab.fake/scrumcorp/app/issues" },
  { id: "play", name: "Play Storey", icon: "store", tag: "What users say", url: "playstorey.fake/store/apps/scrumcorp" },
  { id: "shop", name: "Amazin'", icon: "cart", tag: "Upgrades", url: "amazin.fake/upgrades" },
];
const appName = (id) => APPS.find((a) => a.id === id).name;

// ---- The guide: exactly one next step, why it matters, and which button to press (it glows).
const who = (id) => (NAMES[id] || id).split(" (")[0];
function guide(s) {
  const x = s.x || {}, w = s.work, f = new Set(x.features || []);
  const g = (step, why, target, app) => ({ step, why, target, app });
  if (s.status !== "active") return g("The run is over.", "", null);
  if (s.guide && s.guide.pending) return g("Read the scene and answer the question", "Each Scrum moment starts with a short scene. A wrong answer only explains why: nothing is timed.", "scene-next");
  if (s.stage === "REVIEW" && s.guide) return g("Look at what users said, then go to the Retrospective", "The Sprint Review is where the team inspects what it made. Play Storey shows how users reacted.", "to-retro", "play");
  if (s.stage === "RETRO" && s.guide) return g(s.sprint >= s.x.sprints_total ? "Finish the project" : `Start Sprint ${s.sprint + 1}`, "The Retrospective is done. The improvement you chose helps the next Sprint.", "next-sprint", "github");
  if (s.call && hasCard(s, "call")) return g(`Answer ${who(s.call.sender)}'s call`, "A teammate is stuck. Clearing what blocks the team is the Scrum Master's main job.", "answer-call");
  if (s.stage === "PLANNING") {
    if (x.shop && x.shop.free) return g("Pick one practice (it's free)", "Practices are good team habits. Each one changes a rule in your favour.", "shop-take", "github");
    return g(s.x && s.x.calm ? "Begin the Sprint" : `Start sprint ${s.sprint}`, s.sprint === 1 ? "A sprint is a short round of work, 2 days here. Each day starts with a quick team meeting called the Daily Scrum."
      : "Same rhythm as before: Daily Scrum, work, Daily Scrum, work, then the Sprint Review and Retrospective.", "start-sprint", "github");
  }
  if (s.stage === "STANDUP") {
    if (s.standup) return g(`Answer ${who(s.standup.teammate)}'s question`, "The standup is a 2-minute daily check-in. Honest answers keep Suspicion low. Bluffs raise it.", "standup", "slack");
    return g("Start the work day", "The meeting is done. Time to work on the to-do list.", "start-build", "slack");
  }
  if (s.stage !== "BUILD") return g("Sprint Review", "", null);
  if (w) {
    if (w.kind === "fix" && run.error && run.error.includes("not the broken one")) return g("That line looks fine: click a different one", "Compare each line with the description. The bug is the line that does something different.", "code", "github");
    if (w.kind === "fix" && !w.flagged) return g("Find the line that's wrong and click it", "Read what it should do at the top, then each line. The line that does not match the description is the bug.", "code", "github");
    if (!w.selected) return g(w.kind === "fix" ? "Choose the line that fixes it" : "Choose the line that fills the gap", "Pick the option that makes the code do what the description says.", "patch", "github");
    if (!w.last_run) return hasCard(s, "test") ? g("Test your fix", "A test runs the examples from the description and checks the answers before users ever see them.", "test", "github")
      : g("Regroup to get a Test card", "Every move needs a matching card. Regroup draws a fresh hand.", "regroup", "github");
    if (!w.last_run.all_pass) return g("The test failed: choose a different fix", "Red means at least one example gives the wrong answer.", "patch", "github");
    if (!Object.values(w.dod).every(Boolean)) return g("Tick the Done checklist, but only what's true", "Teams agree on what 'finished' means. Tests cannot spot security holes, so read the code before ticking that box.", "dod", "github");
    return g("Send your fix to users", "Users get your change and leave reviews, which move your app rating.", "push", "github");
  }
  if (s.help) return g("Answer the Help request", "Pick the answer you would really give. It changes how much they trust their own work.", null, "github");
  if (s.open_card) return g("Send your reply", "This request only needs an answer, no code.", "push", "github");
  const live = s.pile.filter((c) => c.state !== "done");
  const open = run.reviewing && live.find((c) => c.id === run.reviewing && c.review);
  if (open) {
    const r = open.review, found = r.changes.filter((ch) => ch.shown === "faulty" && ch.sure).length;
    const toFix = r.changes.find((ch) => ch.shown === "faulty" && !ch.fixed);
    if (toFix) return g("Fix the faulty change you found", "Fixing it now means users never see that mistake.", "fixchange", "github");
    if (found < r.faulty_count) return g(`Find the faulty change: ${r.faulty_count - found} still hidden`, "Test a change (needs a Test card later on) or ask the author (costs a little trust). You know how many are faulty, not which.", "inspect", "github");
    return g("Send it to users", r.faulty_count ? "You found and fixed every faulty change. This counts toward your sprint goal." : "Nothing is faulty. Shipping it counts toward your sprint goal.", "review-ship", "github");
  }
  const rev = live.find((c) => c.review);
  if (rev) return g(`Check the work ${who(rev.review.assignee || "dev1")} sent back`, "Work from the team can contain mistakes. Check it before users see it.", "review:" + rev.id, "github");
  const stuck = x.team && ["dev1", "dev2"].find((d) => x.team[d].stuck);
  if (stuck) return g(`${who(stuck)} is stuck: unblock them`, "A stuck teammate makes no progress. Clearing blockers is the Scrum Master's main job.", "unblock:" + stuck, "github");
  const help = live.find((c) => c.type === "help_call" && c.state === "pile");
  if (help && hasCard(s, "coach")) return g(`Help ${who(help.sender)}`, "Coaching costs a little time now, and next time they solve it alone. It raises your teamwork score.", "coach:" + help.id, "github");
  const goalMet = !x.goal || x.goal.met;
  const code = live.find((c) => (c.type === "fix" || c.type === "build") && c.state === "pile");
  const free = x.team && ["dev1", "dev2"].find((d) => !x.team[d].task);
  const urgentOne = live.find((c) => (c.outage || c.urgent) && c.state === "pile");
  const target = urgentOne || code;
  if (free && target && hasCard(s, "delegate") && f.has("delegate"))
    return g("Pick an item from your Sprint Backlog", "Fix one yourself, or hand one to Ines or Tobi. The more you lean on someone, the less likely their work is to succeed.", null, "github");
  if (!goalMet && code) {
    if (!hasCard(s, "work")) return g("Regroup to get a Work card", "Every move needs a matching card. Regroup draws a fresh hand.", "regroup", "github");
    return g(`Fix "${code.title}" yourself` + (x.team ? " while the team is busy" : ""), `Sprint goal: send ${x.goal.target} fix${x.goal.target > 1 ? "es" : ""} to users. ${x.goal.shipped} done so far.`, "work:" + code.id, "github");
  }
  if (x.release && x.release.items.length) return g("Send your release to users", "Finished fixes wait in the release until you send it. That's when the points arrive.", "ship-release", "github");
  const other = live.find((c) => c.state === "pile" && (c.type === "status_demand" || c.type === "problem_report"));
  if (other && hasCard(s, "work")) return g(`Answer "${typeLabel(other.type)}" from ${who(other.sender)}`, "Requests you ignore get louder and raise Suspicion.", "work:" + other.id, "github");
  if (code && hasCard(s, "work")) return g(`Goal done! Fix "${code.title}" too, or end the ${s.day >= 2 ? "sprint" : "day"}`, "Extra fixes earn points. Unfinished requests keep getting louder.", "work:" + code.id, "github");
  const busy = x.team && ["dev1", "dev2"].find((d) => x.team[d].task);
  if (busy && (!goalMet || s.day < 2)) {
    const m = x.team[busy];
    return g(`${who(busy)} is working on it: about ${m.eta_min} min left`, `When ${who(busy)} finishes, the work comes back for you to check. Ending the ${s.day >= 2 ? "sprint" : "day"} now would leave it unfinished.`, null, "github");
  }
  if (todoLeft(s) > 0) return g(`${todoLeft(s)} item${todoLeft(s) > 1 ? "s" : ""} still to do`, "Every item must be finished, handed to a teammate and checked, or put down before the " + (s.day >= 2 ? "Sprint" : "day") + " can end. More may still be arriving.", null, "github");
  return s.day >= 2 ? g("Finish the sprint", "Users see the result and you get your sprint review.", "end-sprint", "github")
    : g("End the day", "Tomorrow starts with another standup.", "end-day", "github");
}

function steps(s) {
  const at = STAGE_FLOW.findIndex(([k]) => k === s.stage);
  return h("div", { class: "steps", "aria-label": "Sprint steps" }, STAGE_FLOW.map(([, label], i) => h("span", { class: "step " + (i < at ? "done" : i === at ? "now" : "") }, i < at ? [ic("check"), " ", label] : label)));
}

const typeIcon = (t) => { t = String(t); return t.includes("fix") ? "bug" : t.includes("help") ? "sos" : t.includes("build") ? "hammer" : t.includes("problem") ? "alert" : t.includes("status") ? "megaphone" : "pin"; };
const TYPE_LABEL = { fix: "Bug", build: "New feature", help_call: "Help request", status_demand: "Status update", problem_report: "Problem report" };
const TYPE_TERM = { fix: "bug", build: "feature" };
const typeLabel = (t) => TYPE_LABEL[t] || String(t).replace("_", " ");
// countdowns are live text: they tick every update without rebuilding the page they sit in
const dueText = (at, clock) => at == null ? "Overdue" : at <= clock ? "Due now" : `Due in ${dur(at - clock)}`;
const liveDue = (at, clock) => h("span", { class: "live-due", "data-at": at == null ? "" : String(at) }, dueText(at, clock));
const inText = (at, clock) => Math.round(at - clock) <= 0 ? "now" : `in ${Math.round(at - clock)} min`;
function syncLive(s) {
  document.querySelectorAll(".live-due").forEach((e) => { const t = dueText(e.dataset.at === "" ? null : Number(e.dataset.at), s.clock_min); if (e.textContent !== t) e.textContent = t; });
  document.querySelectorAll(".live-in").forEach((e) => { const t = inText(Number(e.dataset.at), s.clock_min); if (e.textContent !== t) e.textContent = t; });
}
const dur = (mins) => { mins = Math.max(0, Math.round(mins)); const hh = Math.floor(mins / 60), mm = mins % 60; return hh ? `${hh} h ${mm} min` : `${mm} min`; };

function pilePanel(s) {
  const f = new Set((s.x && s.x.features) || []), canDelegate = !s.x || f.has("delegate");
  const isCode = (c) => c.type === "fix" || c.type === "build";
  const team = s.x && s.x.team;
  const giveWhy = (c, d) => c.sender === d ? `${who(d)} wrote this request, so it can't go to them` : (c.failed_devs || []).includes(d) ? `${who(d)} already tried this item and it did not work out` : team[d].task ? `${who(d)} is busy right now` : "";
  const give = (c, d) => h("button", { class: "give", "data-guide": `give:${c.id}:${d}`, title: giveWhy(c, d) || `Give it to ${who(d)}` + needs(s, "delegate"),
    disabled: !hasCard(s, "delegate") || !!giveWhy(c, d), onclick: () => cmd("delegate", { card_id: c.id, to: d }) }, avatar(d, "calm"), who(d));
  // each card has ONE main action, an optional "give to" group and a quiet "later"
  const actions = (c) => {
    if (s.stage !== "BUILD" || c.state === "delegated") return null;
    if (c.review) return h("div", { class: "pactions" }, h("button", { class: "pmain primary", "data-guide": "review:" + c.id, title: "Check their work change by change", onclick: () => { run.reviewing = c.id; run.sig = null; render(); } }, "Check their work"));
    const help = c.type === "help_call";
    const main = c.state === "open" ? (help ? null : h("button", { class: "pmain", title: "Remove this item for good. It costs a lot", onclick: () => confirmPutDown(s) }, "Put it down"))
      : help ? h("button", { class: "pmain", "data-guide": "coach:" + c.id, title: "Help them out", disabled: !!s.open_card, onclick: () => cmd("open_card", { card_id: c.id }) }, "Help them")
      : h("button", { class: "pmain", "data-guide": "work:" + c.id, title: (isCode(c) ? "Read the code and fix it yourself" : "Open it and reply") + needs(s, "work"), disabled: !!s.open_card || !hasCard(s, "work"), onclick: () => cmd("open_card", { card_id: c.id }) },
        c.state === "returned" ? "Check their work" : isCode(c) ? "Fix it myself" : "Open");
    const gives = canDelegate && c.state === "pile" && !help
      ? (team ? h("div", { class: "pgive" }, h("span", { class: "givelbl" }, "Give to"), give(c, "dev1"), give(c, "dev2"))
        : h("button", { class: "give", title: "Hand it to a developer. You check their work when it comes back." + needs(s, "delegate"), disabled: !hasCard(s, "delegate"), onclick: () => cmd("delegate", { card_id: c.id }) }, "Ask the team"))
      : null;
    return h("div", { class: "pactions" }, main, gives,
      s.x && s.x.retro_left > 0 && c.escalation > 0 ? h("button", { class: "quiet", title: "Retrospective: calm this card back down", onclick: () => cmd("retro", { card_id: c.id }) }, "Calm it down") : null);
  };
  const live = s.pile.filter((c) => c.state !== "done" && c.state !== "backlog");
  const louder = ["", "Getting louder: they called you", "Getting louder: they want a meeting"];
  const calm = !!(s.x && s.x.calm);
  return h("section", { class: "card", id: "pile", "aria-label": calm ? "Sprint Backlog" : "To-do list" }, h("h2", {}, ic("clipboard"), " ", calm ? "Sprint Backlog" : term("todo"), ` (${live.length})`),
    live.length ? null : h("p", { class: "muted" }, calm ? "Nothing left in the Sprint Backlog. When you are ready, end the day." : "Nothing here right now. New requests arrive during the day."),
    live.map((c) => h("div", { class: `pile-item esc${c.escalation}` + (c.state === "open" ? " open" : "") + (c.bounty ? " bounty" : "") + (c.spot ? " spot" : "") + (c.outage ? " outage" : "") + (c.urgent ? " urgent" : "") + (c.wave ? " wave" : ""),
      draggable: team && s.stage === "BUILD" && c.state === "pile" ? "true" : null,
      ondragstart: (e) => { run.dragCard = c.id; run.dragging = true; e.dataTransfer.setData("text/plain", c.id); },
      ondragend: () => { run.dragging = false; run.dragCard = null; setTimeout(() => { run.sig = null; render(); }, 0); } },
      c.outage ? h("span", { class: "chip danger" }, ic("alert"), " Outage! Users can't use the app") : null,
      c.urgent ? h("span", { class: "chip goal" }, ic("bolt"), " Urgent: bonus if done on time") : null,
      c.wave ? h("span", { class: "chip danger" }, ic("alert"), " Bug wave") : null,
      c.harder ? h("span", { class: "chip danger" }, ic("alert"), " Hidden problem: harder work") : null,
      c.bounty ? h("span", { class: "chip good" }, "Bounty: extra points for a clean fix") : null,
      h("div", { class: "ptitle" }, ic(typeIcon(c.type)), h("b", {}, (c.spot ? "Spot check: " : "") + (c.title || typeLabel(c.type)))),
      h("div", { class: "pmeta", title: [c.payoff.points ? `Reward: +${c.payoff.points} points.` : "", c.penalty.cover ? `Ignore it and Suspicion goes up by ${c.penalty.cover}.` : ""].join(" ").trim() },
        h("span", { class: "pill kind-" + c.type }, TYPE_TERM[c.type] ? term(TYPE_TERM[c.type], typeLabel(c.type)) : typeLabel(c.type)),
        h("span", { class: "pwho" }, avatar(c.sender, "calm"), who(c.sender)),
        s.x && s.x.calm ? null : h("span", { class: "pdue" }, ic("clock"), liveDue(c.deadline_min, s.clock_min))),
      c.failed_by ? h("div", { class: "pstate back" }, `${who(c.failed_by)} couldn't finish this. It's back with you.`) : c.state === "delegated" ? h("div", { class: "pstate" }, `${who(c.assignee || "dev1")} is on it`) : c.state === "returned" ? h("div", { class: "pstate back" }, `Back from ${who(c.assignee || "dev1")}: check it`) : null,
      c.escalation ? h("div", { class: "tag louder" }, term("escalation", louder[c.escalation] || louder[2])) : null,
      s.x ? priceTag(s, c) : null,
      actions(c))), s.x && s.x.feed && s.x.feed.left_today > 0 ? h("p", { class: "muted small" }, "More items are on their way...") : null);
}

// What a move costs right now, and which other requests would slip while you do it
function priceTag(s, c) {
  const x = s.x, cost = x.move_costs;
  const slip = (mins) => s.pile.filter((o) => o.id !== c.id && o.state !== "done" && o.state !== "delegated" && o.deadline_min != null && o.deadline_min <= s.clock_min + mins).length;
  const work = c.ticket ? cost.read : cost.open_other;
  const out = [];
  if (s.stage === "BUILD" && c.state === "pile") {
    const n = slip(work);   // only say something when there is a real cost to doing this now
    if (n) out.push(h("div", { class: "cost risk" }, `Doing this now: ${n} other request${n > 1 ? "s" : ""} will get louder`));
  }
  return out;
}

function codeDesk(s) {
  const w = s.work, f = new Set((s.x && s.x.features) || []);
  if (s.stage === "STANDUP" && s.standup) {
    const q = s.standup;
    const pr = s.x && s.x.prices, sus = (n) => "Suspicion " + (n > 0 ? "+" : "") + n;
    const calmMode = !!(s.x && s.x.calm);
    const label = calmMode ? { accurate: "Say honestly where it stands", vague: "Stay vague", wrong: "Say what sounds good (not true)" }
      : { accurate: "Explain honestly", vague: "Keep it vague", wrong: "Make something up" };
    const sg = (n) => (n > 0 ? "+" : n < 0 ? "−" : "±") + Math.abs(n);
    const eff = (c) => { const f = s.x.standup_outcomes && s.x.standup_outcomes[c];
      if (!f) return "";
      const stars = String(+Math.abs(f.rating * 0.05).toFixed(2));
      return [h("span", { class: "term-rating" }, `${f.rating > 0 ? "+" : f.rating < 0 ? "−" : "±"}${stars}★ rating`), " · ", h("span", { class: "term-trust" }, `${sg(f.trust)} trust`),
        f.items ? [" · ", h("span", { class: "term-hidden" }, term("hidden", `+${f.items} hidden problem${f.items > 1 ? "s" : ""}`))] : null]; };
    const say = calmMode ? { accurate: eff("accurate"), vague: eff("vague"), wrong: eff("wrong") }
      : { accurate: pr && `${sus(pr.standup.accurate)} now. If that fix later turns out broken: ${sus(pr.contradiction_cover)}.`,
      vague: pr && `${sus(pr.standup.vague * pr.vague_multiplier)}. A small bluff.`, wrong: pr && `${sus(pr.standup.wrong)}. A big bluff.` };
    const timer = s.x && s.x.standup_timer_s ? standupTimer(q, s.x.standup_timer_s) : null;
    return h("section", { class: "card", "aria-label": "Daily Scrum" }, h("h2", {}, term("standup"), " with " + who(q.teammate)),
      h("p", {}, `"How did your last fix go?"`),
      calmMode ? h("p", { class: "muted small" }, `The Daily Scrum works only when what we say is true. Trust changes are for ${who(q.teammate)}. A hidden problem comes out at the Sprint Review.`) : null, timer,
      h("div", { class: "row", "data-guide": "standup" }, q.choices.map((c) => h("button", { class: pr ? "deal" : "", "data-answer": c, onclick: () => { replyInChat(c); cmd("reply_standup", { answer: c }); } }, label[c] || c, pr ? h("small", {}, say[c]) : null))),
      null);
  }
  if (s.stage === "REVIEW" && s.guide) return reviewStage(s);
  if (s.stage === "RETRO" && s.guide) return retroStage(s);
  if (s.stage === "STANDUP") return h("section", { class: "card" }, h("h2", {}, s.x && s.x.calm ? "Daily Scrum done" : "Standup done"),
    h("button", { class: "primary", "data-guide": "start-build", onclick: () => cmd("advance_stage", { to: "BUILD" }) }, "Start the work day"));
  if (s.stage === "PLANNING" && s.guide) return planningStage(s);
  if (s.stage === "PLANNING") {
    const x = s.x, boss = x && (BOSSES[x.boss] || {});
    const soon = x && x.unlocks_next && x.unlocks_next.length ? x.unlocks_next.map((k) => FEATURE_NAMES[k]).filter(Boolean) : [];
    return h("div", {}, shopEl(s),
      h("section", { class: "card" }, h("h2", {}, "Planning" + (x ? ` · `: ""), x ? term("sprint", `sprint ${s.sprint} of ${x.sprints_total}`) : null),
        x && x.boss_live ? h("p", { class: "bossnote" }, ic("flag"), ` Boss sprint: ${boss.name}. ${boss.rule}`) : null,
        x ? h("p", { class: "goalnote" }, ic("flag"), " ", term("goal"), `: send ${x.goal.target} fix${x.goal.target > 1 ? "es" : ""} to users`) : null,
        h("button", { class: "primary", "data-guide": "start-sprint", onclick: () => cmd("advance_stage", { to: "STANDUP" }) }, "Start the sprint"),
        null));
  }
  if (!w && s.help) return helpCard(s);
  const rev = s.stage === "BUILD" && !w && run.reviewing && s.pile.find((c) => c.id === run.reviewing && c.review);
  if (rev) return reviewDesk(s, rev);
  if (s.stage === "BUILD" && !w) {
    const next = s.day >= 2 ? ["REVIEW", "Finish the sprint", "end-sprint"] : ["STANDUP", "End day 1", "end-day"];
    const short = s.x && s.day >= 2 && !s.x.goal.met;
    return h("section", { class: "card" }, h("h2", {}, ic("branch"), " Your desk"),
      h("p", { class: "muted" }, s.open_card ? "This request needs a reply, not code." : "Pick a request from your to-do list."),
      s.open_card ? h("button", { class: "primary", "data-guide": "push", onclick: () => cmd("push") }, "Send reply") : null,
      short && !s.x.calm ? h("p", { class: "cost risk" }, `Sprint goal not met yet (${s.x.goal.shipped} of ${s.x.goal.target}). Finishing now means a strike.`) : null,
      s.x ? releaseEl(s) : null,
      endNote(s, next[0]), h("div", { class: "row" }, h("button", { "data-guide": next[2], onclick: () => endStage(s, next[0]), disabled: !!s.open_card || needsWork(s, next[0]), title: endWhy(s, next[0]) }, next[1])));
  }
  if (!w) return h("section", { class: "card" }, h("h2", {}, "Your desk"));
  const lastRun = run.runs;
  const testWhy = (s2, w2) => (w2.kind === "fix" && w2.flag_ok !== true) ? "Click the faulty line first" : !w2.selected ? "Pick a replacement first" : (w2.last_run && w2.last_run.all_pass) ? "This fix already passed" : "";
  const perks = s.perks.includes("ai_assistant");
  const box = { tests: "The test passed", matches_doc: "It does what the description says", no_security: "It's safe: strangers can't misuse it" };
  return h("section", { class: "card", "aria-label": "Code desk" }, h("h2", {}, ic(w.kind === "fix" ? "bug" : "hammer"), " " + w.title),
    w.speed ? h("div", { class: "speed", "data-speed": "" }, h("div", { class: "speedbar" }, h("i", {}), h("em", { class: "mark" })), h("b", { class: "speedtier" }), h("small", { class: "speedmiss" })) : null,
    h("div", { class: "doc" }, h("small", {}, "What it should do"), h("p", {}, w.doc)),
    h("p", { class: "muted small" }, w.kind === "fix" ? "One line is wrong. Click it fast." : "One line is missing. Pick it."),
    h("pre", { class: "code", "data-guide": "code" }, w.lines.map((t, i) => h("div", { class: "line" + (w.flagged === i + 1 ? " flagged" : ""), role: w.kind === "fix" ? "button" : null, tabindex: w.kind === "fix" ? "0" : null,
      onclick: () => w.kind === "fix" && cmd("flag_line", { line_no: i + 1 }), onkeydown: (e) => { if (e.key === "Enter" && w.kind === "fix") cmd("flag_line", { line_no: i + 1 }); } }, h("span", { class: "n" }, i + 1), t))),
    h("h3", {}, w.kind === "fix" ? "Replace it with" : "Fill the gap with"),
    w.intro ? h("p", { class: "muted" }, w.intro) : null,
    w.kind === "fix" && w.flag_ok !== true ? h("p", { class: "muted small" }, "Click the faulty line first. The options unlock after that.") : null,
    h("div", { class: "opts", "data-guide": "patch" }, w.options.map((o) => h("button", { class: "opt" + (w.selected === o.id ? " sel" : "") + (w.assistant === o.id ? " hint" : ""), disabled: w.kind === "fix" && w.flag_ok !== true, title: w.kind === "fix" && w.flag_ok !== true ? "Click the faulty line first" : "", onclick: () => cmd("select_patch", { option_id: o.id }) }, o.text.trim()))),
    w.assistant ? h("p", { class: "muted" }, "The AI Assistant suggests the highlighted option. It can be wrong.") : null,
    h("div", { class: "row" }, h("button", { "data-guide": "test", title: testWhy(s, w) || "Run the description's examples on your fix" + needs(s, "test"), disabled: !hasCard(s, "test") || !!testWhy(s, w), onclick: runScript }, ic("play"), " Test my fix" + (s.x && !s.x.calm ? ` (${s.x.move_costs.test} min)` : "")),
      perks ? h("button", { disabled: !hasCard(s, "assist"), title: needs(s, "assist"), onclick: () => cmd("use_assistant") }, "Ask the AI") : null),
    lastRun ? h("div", {}, lastRun.map((r, i) => seqIn(h("div", { class: "run " + (r.pass ? "pass" : "fail") }, ic(r.pass ? "check" : "cross"), " ", r.text), i, lastRun))) : null,
    w.scan ? h("div", { class: "run " + (w.scan === "hole" ? "fail" : "pass") }, ic(w.scan === "hole" ? "alert" : "search"), w.scan === "hole" ? " Security Scan: this fix leaves a security hole." : " Security Scan: no security problem found.") : null,
    w.challenge ? null : h("h3", {}, term("dod")),
    w.challenge ? null : h("div", { "data-guide": "dod" }, ["tests", "matches_doc", "no_security"].map((b) => {
      if (b === "no_security") return h("label", { class: "check manual" }, h("input", { type: "checkbox", checked: w.dod[b], onchange: () => cmd("toggle_dod", { box: b }) }), h("span", {}, box[b]));
      // these two follow the test run: waiting, ticked (it passed) or crossed out (it failed)
      const st = !w.last_run ? "idle" : w.last_run.all_pass ? "ok" : "bad";
      const lab = h("label", { class: "check auto " + st, title: st === "idle" ? "Ticks itself after you press Test my fix" : st === "ok" ? "The test passed" : "The test failed, so this is not true yet" },
        h("input", { type: "checkbox", checked: st === "ok", disabled: true, "aria-label": box[b] + (st === "bad" ? " (failed)" : "") }), st === "bad" ? ic("cross") : null, h("span", {}, box[b]));
      return st !== "idle" && lastRun ? seqIn(lab, lastRun.length + (b === "matches_doc" ? 1 : 0), lastRun, lastRun.length + 2) : lab;   // the boxes settle after the runs have all shown
    })),
    s.x && !w.challenge ? pushDeal(s, w) : null,
    w.challenge ? null : h("div", { class: "row" }, h("span", { class: "tipwrap" }, h("button", { class: "primary has-tip", "data-guide": "push", title: "Put your fix into the live app", onclick: () => cmd("push"),
      disabled: !w.selected || (s.x && s.x.boss_live && s.x.boss === "friday_deploy" && !Object.values(w.dod).every(Boolean)) }, ic("rocket"), " ", h("span", { class: "term-text" }, TERMS.ship[0])), help("ship", TERMS.ship[0], true)), w.challenge ? null : h("button", { onclick: () => confirmPutDown(s) }, "Put it down")));
}


// Test runs appear one after another (Run 1, then Run 2, then Run 3). The screen is rebuilt often, so each row's delay is measured from
// when this set of results first appeared: a rebuild in the middle carries on where the animation was instead of starting over.
const SEQ_STEP = 0.55;
function seqIn(el, i, list, total = list.length) {
  const key = JSON.stringify(list);
  if (run.seqKey !== key) { run.seqKey = key; run.seqAt = performance.now(); }
  const elapsed = (performance.now() - run.seqAt) / 1000;
  if (REDUCED || elapsed > total * SEQ_STEP + 0.6) return el;
  el.classList.add("seq");
  el.style.animationDelay = (i * SEQ_STEP - elapsed).toFixed(2) + "s";
  return el;
}

// ---- Learning mode: the five Scrum events as real screens, and the scene dialog that teaches each one
const WHEN_LABEL = { planning: "Sprint Planning", daily_1: "Daily Scrum", daily_2: "Daily Scrum", review: "Sprint Review", retro: "Retrospective" };
function backlogList(g) {
  return h("ol", { class: "backlog", "aria-label": "Product Backlog" }, g.backlog.map((b) => h("li", { class: b.in_sprint && g.committed ? "in" : "" },
    h("span", { class: "btitle" }, b.title), b.harder ? h("span", { class: "chip danger" }, ic("alert"), " Hidden problem") : b.in_sprint && g.committed ? h("span", { class: "chip good" }, ic("check"), " In this Sprint") : (g.committed ? h("span", { class: "chip faint" }, "Stays in the Product Backlog") : null))));
}
function planningStage(s) {
  const g = s.guide, last = s.sprint >= s.x.sprints_total;
  return h("section", { class: "card stagecard", "aria-label": "Sprint Planning" }, h("h2", {}, ic("clipboard"), ` Sprint Planning · Sprint ${s.sprint} of ${s.x.sprints_total}`),
    h("p", { class: "lead" }, g.theme),
    h("div", { class: "goalbox" }, ic("flag"), h("div", {}, h("small", {}, "Sprint Goal"), h("b", {}, g.goal))),
    h("h3", {}, "Product Backlog (Marlo's order)"), backlogList(g),
    h("p", { class: "muted small" }, "The items marked for this Sprint are the Sprint Backlog: they appear on your list when the work starts. Nothing is timed."),
    h("button", { class: "primary", "data-guide": "start-sprint", onclick: () => cmd("advance_stage", { to: "STANDUP" }) }, "Begin the Sprint: Daily Scrum"));
}
function reviewStage(s) {
  const done = s.pile.filter((c) => c.state === "done" && c.ticket).length, tot = s.pile.filter((c) => c.ticket && c.state !== "backlog").length, g = s.x.goal;
  return h("section", { class: "card stagecard", "aria-label": "Sprint Review" }, h("h2", {}, ic("flag"), ` Sprint Review · Sprint ${s.sprint}`),
    h("div", { class: "goalbox" }, ic(g.met ? "check" : "flag"), h("div", {}, h("small", {}, "Sprint Goal"), h("b", {}, g.text), h("span", { class: "small" }, g.met ? ` Goal met: ${g.shipped} of ${g.target} items` : ` Goal not met: ${g.shipped} of ${g.target} items`))),
    h("p", {}, `${done} of ${tot} Sprint Backlog items were sent to users. Open ${appName("play")} to see what users said: that is the Sprint Review feedback.`),
    h("p", { class: "muted small" }, "Items that were not finished go back to the Product Backlog. The Product Owner decides what comes next."),
    h("button", { class: "primary", "data-guide": "to-retro", onclick: () => cmd("advance_stage", { to: "RETRO" }) }, "On to the Retrospective"));
}
function retroStage(s) {
  const last = s.sprint >= s.x.sprints_total;
  const pct = (v) => Math.round(v * 100) + "%";
  return h("section", { class: "card stagecard", "aria-label": "Retrospective" }, h("h2", {}, ic("bulb"), ` Retrospective · Sprint ${s.sprint}`),
    h("p", {}, "The team looked at how it worked and chose one improvement."),
    s.x.practices.length ? h("p", { class: "pracs" }, s.x.practices.map((p) => h("span", { class: "pchip", title: (PRACTICES[p.id] || ["", ""])[1] }, practiceName(p.id)))) : null,
    s.x.team ? successBars(s) : null,
    h("button", { class: "primary", "data-guide": "next-sprint", onclick: () => cmd("advance_stage", { to: "PLANNING" }) }, last ? "Finish the project" : `Start Sprint ${s.sprint + 1}`));
}

// The scene dialog: one Scrum moment, one question. A wrong answer explains why and lets you try again; nothing is timed or scored down.
const sceneLayer = h("div", { id: "scene", hidden: true });
document.body.append(sceneLayer);
function speakerAvatar(who_) { return who_ === "heron" ? h("span", { class: "heron", "aria-hidden": "true" }, ic("c-heron")) : h("span", { class: "heron", "aria-hidden": "true" }, avatar(who_, "calm")); }
function syncScene(s) {
  const g = s.guide, p = g && g.pending;
  if (!p) {
    if (run.sceneId) { run.sceneId = null; run.modal = null; sceneLayer.hidden = true; sceneLayer.replaceChildren(); }
    return;
  }
  const first = run.sceneId !== p.id;
  const sceneSig = JSON.stringify([p, g.premise && g.premise.title, run.error || ""]);
  if (!first && sceneSig === run.sceneSig && !sceneLayer.hidden) return;
  run.sceneSig = sceneSig;
  run.sceneId = p.id; run.modal = "scene";
  if (conceptLayer && !conceptLayer.hidden) { conceptLayer.hidden = true; conceptLayer.replaceChildren(); }
  const tried = new Map(p.tried.map((t) => [t.id, t]));
  const choice = (c, i) => {
    const t = tried.get(c.id), wrong = t && !t.ok, right = t && t.ok;
    return h("button", { class: "scene-choice" + (wrong ? " wrong" : "") + (right ? " right" : "") + (c.suggested ? " hint" : ""), disabled: p.resolved || !!t,
      onclick: () => cmd("guide_answer", { choice_id: c.id }) },
      h("span", { class: "ci", "aria-hidden": "true" }, right ? ic("check") : wrong ? ic("cross") : String.fromCharCode(65 + i)),
      h("span", { class: "ct" }, h("b", {}, c.text), c.detail ? h("small", {}, c.detail) : null, c.suggested && !t ? h("small", { class: "evid" }, "The evidence from this Sprint points here") : null));
  };
  const last = p.tried[p.tried.length - 1];
  const prem = g.premise && p.step === 1 && p.when === "planning" ? h("div", { class: "premise" }, h("small", { class: "kicker" }, "Project brief"), h("b", {}, g.premise.title), g.premise.lines.map((l) => h("p", {}, l))) : null;
  const head = h("div", { class: "scene-head" }, speakerAvatar(p.speaker),
      h("div", {}, h("small", { class: "newidea" }, `${WHEN_LABEL[p.when] || p.when} · scene ${p.step} of ${p.of}`), h("h2", { id: "scene-title" }, p.concept)));
  const body = [
    h("p", { class: "scene-text" }, p.scene), p.list ? h("ol", { class: "scene-list" }, p.list.map((x) => h("li", {}, x))) : null,
    h("h3", { class: "scene-q" }, p.question),
    h("div", { class: "scene-choices" }, p.choices.map((c, i) => choice(c, i))),
    last ? h("div", { class: "scene-fb " + (last.ok ? "ok" : "no"), role: "status" }, h("b", {}, last.ok ? (p.kind === "pick" ? "Decision made. " : "Right. ") : "Not quite. "), last.feedback) : null,
    p.resolved ? h("div", { class: "scene-teach" }, ic("bulb"), h("div", {}, h("small", {}, "Scrum idea"), p.teach)) : null,
    p.resolved ? h("div", { class: "row" }, h("button", { class: "primary", "data-guide": "scene-next", onclick: () => cmd("guide_next") }, "Continue")) : (p.tried.length ? h("p", { class: "muted small" }, "Read why, then pick another answer.") : null),
    run.error ? h("div", { class: "err", role: "alert" }, run.error) : null];
  const card = prem
    ? h("div", { class: "scene-card brief", role: "dialog", "aria-modal": "true", "aria-labelledby": "scene-title" }, h("div", { class: "scene-col" }, head, prem), h("div", { class: "scene-col" }, ...body))
    : h("div", { class: "scene-card", role: "dialog", "aria-modal": "true", "aria-labelledby": "scene-title" }, head, ...body);
  const keep = sceneLayer.querySelector(".scene-card");
  const top = keep ? keep.scrollTop : 0;
  sceneLayer.replaceChildren(card);
  sceneLayer.hidden = false;
  if (!first) card.scrollTop = top;
  if (first) { card.scrollTop = 0; const b = card.querySelector(".scene-choice:not([disabled])") || card.querySelector("button"); if (b) b.focus({ preventScroll: true }); }
}


// ---- Ending a day or a sprint (learning mode): day 1 needs some work first; finishing a sprint asks you to look at what is done
const todoLeft = (s) => (s.x && s.x.todo && s.x.todo.blocking) || 0;
const needsWork = (s, to) => !!(s.guide && to === "STANDUP" && !s.guide.worked) || todoLeft(s) > 0;
const endWhy = (s, to) => todoLeft(s) > 0 ? `${todoLeft(s)} item${todoLeft(s) > 1 ? "s" : ""} still to do. Finish or put down every item first.`
  : needsWork(s, to) ? "Pick an item first: fix it yourself or give it to Ines or Tobi" : "";
const endNote = (s, to) => todoLeft(s) > 0 ? h("p", { class: "cost risk endnote" }, endWhy(s, to)) : null;
const confirmLayer = h("div", { id: "confirm", hidden: true });
document.body.append(confirmLayer);
confirmLayer.addEventListener("keydown", (e) => {   // a dialog must be usable from the keyboard alone: Escape backs out, Tab never leaves it
  if (e.key === "Escape") { const c = confirmLayer.querySelector("[data-cancel]"); if (c) { e.preventDefault(); c.click(); } }
  if (e.key === "Tab") {
    const b = [...confirmLayer.querySelectorAll("button:not([disabled])")];
    if (!b.length) return;
    const i = b.indexOf(document.activeElement);
    if (e.shiftKey && i <= 0) { e.preventDefault(); b[b.length - 1].focus(); } else if (!e.shiftKey && i === b.length - 1) { e.preventDefault(); b[0].focus(); }
  }
});
function helpCard(s) {
  const hp = s.help;
  return h("section", { class: "card helpcard", "aria-label": "Help request" }, h("h2", {}, avatar(hp.dev, "calm"), " " + hp.title),
    h("p", { class: "helpq" }, `${who(hp.dev)}: "${hp.prompt}"`),
    h("p", { class: "muted small" }, "Pick the answer you would really give. Each one changes how much they trust their own work."),
    h("div", { class: "opts helpopts" }, hp.answers.map((a) => h("button", { class: "opt", "data-answer": a.id, onclick: () => cmd("help_answer", { answer_id: a.id }) }, a.text))));
}

function confirmPutDown(s) {
  const P = s.x.penalties.put_down;
  const close = () => { confirmLayer.hidden = true; confirmLayer.replaceChildren(); run.modal = null; };
  const tile = (icon, value, what, note) => h("li", { class: "ptile" }, h("span", { class: "pic", "aria-hidden": "true" }, ic(icon)),
    h("b", { class: "pval" }, value), h("span", { class: "pwhat" }, what), h("small", {}, note));
  run.modal = "confirm";
  confirmLayer.replaceChildren(h("div", { class: "scene-card confirm", role: "dialog", "aria-modal": "true", "aria-labelledby": "confirm-title" },
    h("div", { class: "confirm-head" }, h("span", { class: "confirm-ic", "aria-hidden": "true" }, ic("warn")),
      h("div", {}, h("h2", { id: "confirm-title" }, "Put this item down?"), h("p", { class: "confirm-sub" }, "It is removed and counts as finished, but the whole team pays for it."))),
    h("ul", { class: "penlist" }, tile("clipboard", `−${P.grade}`, "Grade", "the whole team"), tile("chat", `−${P.trust}`, "Trust", "Ines and Tobi"), tile("star", `−${P.rating}`, "Stars", `never below ${P.rating_floor}`)),
    h("div", { class: "row confirm-actions" }, h("button", { class: "primary", onclick: () => { close(); run.sig = null; render(); } }, "Keep working on it"),
      h("button", { class: "danger", onclick: () => { close(); cmd("hold"); } }, "Yes, put it down"))));
  confirmLayer.hidden = false;
  confirmLayer.querySelector("button.primary").focus();   // the safe choice has the focus
}

function endStage(s, to) {
  if (!(s.guide && to === "REVIEW")) return cmd("advance_stage", { to });
  const items = s.pile.filter((c) => c.ticket && c.state !== "backlog");
  const group = (label, tone, list) => list.length ? h("div", { class: "cgroup " + tone }, h("b", {}, `${label} (${list.length})`), h("ul", {}, list.map((c) => h("li", {}, c.title)))) : null;
  const done = items.filter((c) => c.state === "done"), team = items.filter((c) => c.state === "delegated" || c.state === "returned"), todo = items.filter((c) => c.state === "pile" || c.state === "open");
  const close = () => { confirmLayer.hidden = true; confirmLayer.replaceChildren(); run.modal = null; };
  run.modal = "confirm";
  confirmLayer.replaceChildren(h("div", { class: "scene-card", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "confirm-title" },
    h("h2", { id: "confirm-title" }, "Finish the Sprint?"),
    h("p", {}, "The Sprint ends and users see what was sent. Here is where your Sprint Backlog stands:"),
    group("Sent to users", "ok", done), group("With the team, not checked yet. It goes out unchecked", "warn", team), group("Not finished: back to the Product Backlog", "no", todo),
    h("p", { class: "muted small" }, "Only work that meets the Definition of Done counts toward the Increment."),
    h("div", { class: "row" }, h("button", { class: "primary", onclick: () => { close(); cmd("advance_stage", { to }); } }, "Finish the Sprint"), h("button", { "data-cancel": "1", onclick: () => { close(); run.sig = null; render(); } }, "Keep working"))));
  confirmLayer.hidden = false;
  confirmLayer.querySelector("button.primary").focus();
}

// A graphic, not a sentence: each teammate's success rate (their trust) as a bar. Higher is better.
function successBars(s) {
  const x = s.x, rows = ["dev1", "dev2"].map((d) => {
    const v = x.team ? x.team[d].trust : 0, tone = v >= 70 ? "good" : v >= 40 ? "mid" : "bad";
    const fill = h("i", { class: tone });
    fill.style.width = Math.max(3, v) + "%";
    return h("div", { class: "riskrow" }, avatar(d, "calm"), h("b", {}, who(d)),
      h("div", { class: "risktrack", role: "img", "aria-label": `${who(d)}: ${v} percent success rate` }, fill), h("span", { class: "riskpct" }, v + "%"));
  });
  return h("div", { class: "riskbars" }, h("h3", {}, "Success rate of work you give them"), rows,
    h("small", { class: "muted" }, "Higher is better. Coaching, honest Daily Scrum answers and honest checks raise it. Giving them work and skipped checks lower it."));
}

// ---- The tutorial: a practice Sprint that runs BEFORE the real Sprint 1 (so no Scrum scene can interrupt it).
// Every step: a guide talks (short bubbles; the dots show which bubble you are on, the last one ends with "Got it"), then you do
// the real action on the one highlighted control. Everything else is dimmed and cannot be clicked. A step with no action is just
// talking. Tab switches go action first (you click the highlighted tab), explanation second. "Back" replays earlier dialogue
// read-only: it never undoes anything in the game. Bubbles are a string (Herb) or { who: "po", text } (Marlo and friends);
// {rating} {trust} {hidden} are the three terms the tester wanted readable.
const tinfo = (s) => (s.work && s.work.tutorial) || {};
const lineSel = (n) => `pre.code .line:nth-child(${n})`;
const wrongOpt = (s) => !!(s.work && s.work.selected && tinfo(s).answer_option && s.work.selected !== tinfo(s).answer_option);
const answerOptSel = (s) => { const i = s.work ? s.work.options.findIndex((o) => o.id === tinfo(s).answer_option) : -1; return i >= 0 ? `.opts .opt:nth-child(${i + 1})` : ".opts .opt"; };
const MARLO = (text) => ({ who: "po", text });
const TUT = [
  { id: "flow", at: () => ".rail", act: () => ".rail .rdot[aria-current=step]", click: true,
    say: ["Hi, I'm Herb! I'm a heron, and I'll be your guide. Let's walk through your first Sprint together, nice and slow.",
      "A Sprint is a short, fixed stretch of work, the heartbeat of Scrum. Here, one Sprint lasts just two days.",
      "Every Sprint has the same five moments, and this map shows where you are. Let's click the glowing one."],
    todo: () => "Click the glowing dot on the map." },
  { id: "planning", at: () => ".stagecard", act: () => "[data-guide=start-sprint]", spot: () => "[data-guide=start-sprint]", done: (s) => s.stage !== "PLANNING",
    say: ["This is Sprint Planning. It's where the team decides why this Sprint matters, what to work on, and how to get started.",
      MARLO("Team! Quick sync! I've groomed the backlog and aligned it to our checkout KPIs. We need to move the needle, like, yesterday!"),
      "That's Marlo, our Product Owner. He's always in a hurry, but he owns the order of the list. The Sprint Goal is the one thing we're all aiming for.",
      "Everything looks good to me. Let's begin the Sprint with the green button."],
    todo: () => "Press “Begin the Sprint: Daily Scrum”." },
  { id: "slackGo", at: () => "[data-guide='tab:slack']", act: () => "[data-guide='tab:slack']", click: true,
    say: ["Next comes the Daily Scrum, and that happens in Slackish, your team chat. Click the Slackish tab and let's go there."],
    todo: () => "Click the Slackish tab." },
  { id: "slackSee", at: () => "section[aria-label='Team chat']", act: null,
    say: ["Here we are! This is where you chat with Marlo, Ines and Tobi.",
      "Everyone sees the same messages, so nothing is hidden. Scrum calls that transparency, and it keeps a team honest.",
      "They'll answer what you do, too. The more they trust you, the friendlier they sound.",
      "Now let's look at how your team feels, and how to talk to them."] },
  { id: "mood", at: () => "aside.side", act: null,
    say: ["On the left is the team's mood. Each teammate has two bars: {morale} and {sanity}, from 0 to 100.",
      "{morale} is how motivated they feel. Kind, honest words lift it. Mistakes, pressure and silence wear it down.",
      "{sanity} is how much strain they can take. Harsh words and a pile of mistakes drain it, and tired people make more errors.",
      "The big bar at the top is the whole team. If it falls too low, the team gives up and the game is over. In this practice Sprint nothing you say can hurt them, so feel free to try."] },
  { id: "typeMsg", at: () => ".chatform", act: () => ".chatform", done: () => !!(run && run.tut && run.tut.typed),
    say: ["You can talk to your team by typing in the box under the chat. Write @Ines, @Tobi or @Marlo to talk to one of them, or just write to everyone.",
      "Try something kind, like thanking them for their work. Type it, then press Send."],
    todo: () => "Type a message to the team, then press Send." },
  { id: "typeReply", at: () => ".chatcard", act: null,
    say: ["Nice! Now watch the chat: when your team is writing back you'll see “Your team is typing…” under the messages.",
      "Their answer depends on how you wrote. Kind and clear words raise their {morale} and {sanity}, rude ones lower them.",
      "In a real Sprint, staying quiet costs {morale} too, so check in with them often. Now let's hold the Daily Scrum."] },
  { id: "daily", at: (s) => s.standup ? "[data-guide=standup]" : "[data-guide=start-build]", act: (s) => s.standup ? "[data-answer=accurate]" : "[data-guide=start-build]",
    spot: (s) => s.standup ? "[data-answer=accurate]" : "[data-guide=start-build]", done: (s) => s.stage === "BUILD",
    say: (s) => ["This is the Daily Scrum: a quick check, fifteen minutes at most, on how we're doing toward the Sprint Goal.",
      `${s.standup ? who(s.standup.teammate) : "Your teammate"} is asking how your last fix went. Look at what each answer does.`,
      "Each one changes your {rating}, moves your teammate's {trust}, and sometimes leaves a {hidden} for later.",
      "A lie looks great today, but it costs you trust and comes back as harder work. Let's be honest, then start the work day."],
    todo: (s) => s.standup ? "Pick “Say honestly where it stands”." : "Now press “Start the work day”." },
  { id: "githabGo", at: () => "[data-guide='tab:github']", act: () => "[data-guide='tab:github']", click: true,
    say: ["Time to work! That happens in GitHab. Click the GitHab tab."], todo: () => "Click the GitHab tab." },
  { id: "githabSee", at: () => "#pile", act: null,
    say: ["This is GitHab, where your team's tasks and the code live. You'll spend most of your time right here.",
      MARLO("Those are our deliverables, people! Ship them and we hit our targets!")] },
  { id: "playGo", at: () => "[data-guide='tab:play']", act: () => "[data-guide='tab:play']", click: true,
    say: ["Quick detour. Play Storey is where real users review your app. Click its tab."], todo: () => "Click the Play Storey tab." },
  { id: "playSee", at: () => ".play .store-head", act: null,
    say: ["This is what users think of your app. The number up here is your {rating}: the app's star score, from 1 to 5.",
      "Each teammate has {trust} too. It's how much you can rely on them, and it's also their success rate: the chance their work succeeds when you give it to them.",
      "And watch out for a {hidden}. Give a vague or untrue answer at the Daily Scrum and a harder problem builds up. It shows up at the Sprint Review and lands in your next Sprint Backlog.",
      "Scrum teams look at what really happened, then adjust. That's called inspection and adaptation, and it's the heart of Scrum.",
      "No reviews of ours yet. We'll be back after some work."] },
  { id: "backGo", at: () => "[data-guide='tab:github']", act: () => "[data-guide='tab:github']", click: true,
    say: ["Let's head back to GitHab and start on some work. Click its tab."], todo: () => "Click the GitHab tab." },
  { id: "backlog", at: () => "#pile", act: () => "#pile .pile-item [data-guide^='work:']", done: (s) => !!s.work,
    say: ["This is your Sprint Backlog. In Scrum, it's the work the team picked for the Sprint, together with a plan for getting it done.",
      MARLO("Those are our commitments, folks! Let's operationalize them, stat!"),
      "Here, you manage the tasks the team committed to. You can fix one yourself or give it to Ines or Tobi, and we'll try both.",
      "Let's fix the first one ourselves. Press “Fix it myself”."],
    todo: () => "Press “Fix it myself” on the first item." },
  { id: "findbug", at: () => "pre.code", act: () => "pre.code .line", spot: (s) => (tinfo(s).buggy_line ? lineSel(tinfo(s).buggy_line) : "pre.code"),
    done: (s) => !!(s.work && s.work.flag_ok === true),
    say: ["This is the code desk. The box at the top says what the code should do, and exactly one line doesn't match it.",
      "Checking work carefully is how a team keeps its quality up.",
      "Read the description, then click the line you think is wrong."],
    todo: (s) => {
      const w = s.work, ti = tinfo(s);
      if (!w || w.flag_ok !== false) return "Click the line you think doesn't match the description.";
      const note = (ti.line_notes && ti.line_notes[w.flagged]) || `Line ${w.flagged} looks fine to me.`;
      if (w.flag_misses >= 3) return `${note} Let's narrow it down. ${ti.hints[1] || ""} I've lit up where to look.`.trim();
      if (w.flag_misses === 2) return `${note} ${ti.hints[0] || ""}`.trim();
      return `${note} Try another line.`;
    } },
  { id: "fixPick", at: () => ".opts", act: (s) => wrongOpt(s) ? answerOptSel(s) : ".opts .opt", spot: (s) => wrongOpt(s) ? answerOptSel(s) : ".opts",
    done: (s) => !!(s.work && s.work.selected && s.work.selected === tinfo(s).answer_option),
    say: ["Nice spotting! Now pick the replacement that makes the code do what the description says."],
    todo: (s) => wrongOpt(s) ? `${(tinfo(s).option_notes || {})[s.work.selected] || "That one isn't it."} Let's pick the highlighted one instead.` : "Pick the fix you think is right." },
  { id: "fixWhy", at: () => ".opts", act: null,
    say: (s) => [tinfo(s).right_why || "That one does exactly what the description says.", "A test will show us the truth before users ever see it."] },
  { id: "fixTest", at: () => "[data-guide=test]", act: () => "[data-guide=test]", done: (s) => !!(s.work && s.work.last_run && s.work.last_run.all_pass),
    say: ["Let's test it. A test runs the examples from the description and checks the answers.", "Press “Test my fix”."],
    todo: () => "Press “Test my fix”." },
  { id: "done", at: () => "[data-guide=dod]", act: () => "[data-guide=dod] label.manual", spot: () => "[data-guide=dod]", done: (s) => !!(s.work && Object.values(s.work.dod).every(Boolean)),
    say: ["Passing the test is great, but is it really finished? Scrum uses a Definition of Done for that: a shared checklist of what “finished” means.",
      "It keeps quality up and keeps us honest, so we only tick what's true. The test passed, so the first two boxes ticked themselves. A failed test would have crossed them out.", "Tests cannot see security holes, so that last box is yours. Read the code, then tick it."],
    todo: () => "Tick the last box: it's safe." },
  { id: "send", at: () => "[data-guide=push]", act: () => "[data-guide=push]", done: (s) => !s.work && s.pile.some((c) => c.state === "done"),
    say: ["Only work that meets the Definition of Done counts as part of the Increment, the usable result of the Sprint.", "Yours does, so let's send it to users."],
    todo: () => "Press “Send to users”." },
  { id: "delegate", at: () => "#pile", act: () => "[data-guide^='give:'][data-guide$=':dev1']", spot: () => "[data-guide^='give:'][data-guide$=':dev1']",
    done: (s) => !!(s.x.team && s.x.team.dev1 && s.x.team.dev1.last),
    say: ["You're not on your own. Ines and Tobi are the Developers, and the Developers are the ones who decide how the work gets done.",
      "As Scrum Master you help them and clear their way. You can also hand them an item, and the result comes back right away. Let's give this one to Ines.",
      "Press “Ines” under “Give to”."],
    todo: () => "Press “Ines” under “Give to”." },
  { id: "trust", at: () => "[data-trust=dev1]", act: () => "[data-trust]", click: true,
    say: (s) => ["Look at the number on each teammate. That's their {trust}, and it's their success rate too: the chance their work succeeds when you give it to them. It starts at 80% and moves with what you do.",
      `Giving Ines that item just lowered hers by 2, to ${s.x.team.dev1.trust}%. Every offload does that, so you can't lean on the team for everything.`,
      "Honest answers, coaching and honest checks raise it. In this practice Sprint it always works, so your result stays. Click her success rate to see."],
    todo: () => "Click Ines's success rate." },
  { id: "endday", at: () => "[data-guide=end-day]", act: () => "[data-guide=end-day]", done: (s) => s.stage !== "BUILD" || s.day >= 2,
    say: ["Nice work today! A Sprint is timeboxed, which means it has a fixed length, so we wrap up the day and move on.",
      MARLO("Great hustle, team! Let's circle back tomorrow and keep the momentum!"),
      "Tomorrow starts with another Daily Scrum. After day two come the Sprint Review and the Retrospective, and you'll meet those for real in a moment.",
      "Press “End the day”."],
    todo: () => "Press “End the day”." },
];
const TERM_WORDS = { rating: "Rating", trust: "Trust", hidden: "Hidden Problem", morale: "Morale", sanity: "Sanity" };
const richText = (text) => String(text).split(/(\{rating\}|\{trust\}|\{hidden\}|\{morale\}|\{sanity\})/).filter(Boolean).map((part) => {
  const m = part.match(/^\{(rating|trust|hidden|morale|sanity)\}$/);
  return m ? h("span", { class: "term-" + m[1] }, TERM_WORDS[m[1]]) : part;
});
const sayOf = (step, s) => (typeof step.say === "function" ? step.say(s) : step.say);
const bub = (b) => (typeof b === "string" ? { who: "herb", text: b } : b);
// the dialogue of a step as first shown (some steps use the game state, which is gone once you move on)
function sayList(i, s) {
  const t = run.tut, id = TUT[i].id;
  if (!t.cache[id]) { try { t.cache[id] = sayOf(TUT[i], s).map(bub); } catch (_) { t.cache[id] = [bub("Let's keep going.")]; } }
  return t.cache[id];
}

const tourLayer = h("div", { id: "tour", hidden: true });
const tdim = ["main", "hole"].map((k) => h("div", { class: "tdim " + k }));   // one dimmer with a cut-out (no seams), plus a blocker over the cut-out
const tring = h("div", { class: "tring" });
const tbox = h("div", { class: "tbox", role: "dialog", "aria-live": "polite" });
const thand = h("div", { class: "thand", "aria-hidden": "true" }, h("span", { class: "tripple" }), h("span", { class: "tfinger" }, "\u{1F446}"));   // an animated hand that taps the control to press next
tourLayer.append(...tdim, tring, thand, tbox);
document.body.append(tourLayer);

const tutorialDone = () => { try { return localStorage.getItem("tutorialDone:" + me.id) === "1"; } catch (_) { return false; } };
const markTutorialDone = () => { try { localStorage.setItem("tutorialDone:" + me.id, "1"); } catch (_) { /* storage can be blocked */ } };
const tutStep = () => (run && run.tut ? TUT[run.tut.view ? run.tut.view.step : run.tut.step] : null);
const firstVisible = (sel) => (sel ? [...document.querySelectorAll(sel)].find((e) => e.offsetParent !== null) : null);

// Only the one required control works, and only once the guide has finished talking. The dimmed area blocks the rest.
function lockGuard(e) {
  if (!run || !run.tut || run.tut.finished) return;
  if (e.type === "wheel" || e.type === "touchmove") { if (!(e.target instanceof Element && e.target.closest(".tbox"))) e.preventDefault(); return; }
  if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
  const t = e.target, step = tutStep();
  if (t instanceof Element && t.closest(".tbox")) return;
  const sel = run.tut.phase === "do" && !run.tut.view && step && step.act ? step.act(run.state) : null;
  if (sel && t instanceof Element && t.closest(sel)) {
    if (step.click && e.type === "click") { run.tut.clicks++; setTimeout(() => { if (run && run.state) syncTour(run.state); }, 0); }
    return;
  }
  e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation();
}
["click", "pointerdown", "mousedown", "dblclick", "dragstart", "keydown", "contextmenu"].forEach((t) => document.addEventListener(t, lockGuard, true));
["wheel", "touchmove"].forEach((t) => document.addEventListener(t, lockGuard, { capture: true, passive: false }));

function tutGo(i) {
  run.tut.step = i; run.tut.bubble = 0; run.tut.phase = "talk"; run.tut.clicks = 0; run.tut.key = null; run.tut.view = null;
  if (i >= TUT.length) finishTutorial();
}

function finishTutorial() {
  if (!run || !run.tut || run.tut.finished) return;
  run.tut.finished = true;
  timers.forEach(clearInterval);
  if (!run.tut.replay) markTutorialDone();
  const after = run.tut.after;
  tourLayer.hidden = true;
  document.documentElement.classList.remove("tour-lock");
  document.body.classList.remove("tutorial-on");
  run = null;
  mount(h("section", { class: "card narrow herbsays" }, h("div", { class: "hero", "aria-hidden": "true" }, ic("c-heron-cheer")),
    h("div", { class: "w-bubble w-below" }, "Well done finishing the tutorial! I'll be leaving you to practice your first ever Sprint!"),
    h("div", { class: "row" }, h("button", { class: "primary", onclick: () => newRun(after).catch((e) => { toast("bad", e.message); }) }, "Start Sprint 1"))));
}

// Where the player is looking: the live step, or an earlier one they went Back to.
function tutPos() {
  const t = run.tut;
  if (t.view) return { step: t.view.step, bubble: t.view.bubble, talk: true, review: true };
  return { step: t.step, bubble: t.bubble, talk: t.phase === "talk", review: false };
}
function tutBack() {
  const t = run.tut, say = (i) => sayList(i, run.state);
  let p = t.view ? { step: t.view.step, bubble: t.view.bubble } : { step: t.step, bubble: t.phase === "do" ? say(t.step).length : t.bubble };
  if (p.bubble > 0) p = { step: p.step, bubble: p.bubble - 1 };
  else if (p.step > 0) p = { step: p.step - 1, bubble: say(p.step - 1).length - 1 };
  else return;
  t.view = p; t.key = null; syncTour(run.state);
}
function tutNext() {   // forward through earlier dialogue until you are back where you were
  const t = run.tut, v = t.view, len = sayList(v.step, run.state).length;
  const liveEnd = v.step === t.step ? (t.phase === "do" ? len - 1 : t.bubble) : -1;
  if (v.step === t.step && v.bubble >= liveEnd) t.view = null;
  else if (v.bubble < len - 1) v.bubble++;
  else { v.step++; v.bubble = 0; }
  t.key = null; syncTour(run.state);
}

function tutBox(s) {
  const t = run.tut, pos = tutPos(), step = TUT[pos.step], say = sayList(pos.step, s);
  const talking = pos.talk, last = pos.bubble >= say.length - 1;
  const cur = talking ? say[Math.min(pos.bubble, say.length - 1)] : { who: "herb", text: step.todo(s) || "" };
  // the dots count the bubbles of THIS step only: they fill as you move through it and reset at the next step
  const dots = h("div", { class: "tdots", role: "img", "aria-label": `Bubble ${Math.min(pos.bubble, say.length - 1) + 1} of ${say.length} in this step` },
    say.map((_, i) => h("i", { class: !talking || i < pos.bubble ? "done" : i === pos.bubble ? "now" : "" })));
  const canBack = t.view ? (t.view.step > 0 || t.view.bubble > 0) : (t.step > 0 || t.bubble > 0 || t.phase === "do");
  const buttons = [];
  if (canBack) buttons.push(h("button", { class: "back", onclick: tutBack }, "Back"));
  if (pos.review) buttons.push(h("button", { class: "primary", onclick: tutNext }, "Next"));
  else if (talking) buttons.push(h("button", { class: "primary", onclick: () => {
    if (!last) { t.bubble++; t.key = null; syncTour(run.state); }
    else if (!step.act) { tutGo(t.step + 1); if (run && run.tut && !run.tut.finished) { run.sig = null; render(); } }   // redraw: a step can reveal part of the screen (the mood bars)
    else { t.phase = "do"; t.key = null; run.sig = null; render(); }
  } }, last ? "Got it" : "Next"));
  buttons.push(h("button", { class: "quiet", onclick: finishTutorial }, "Skip tutorial"));
  const who_ = cur.who === "herb" ? h("span", { class: "heron", "aria-hidden": "true" }, ic("c-heron")) : h("span", { class: "heron", "aria-hidden": "true" }, avatar(cur.who, "calm"));
  return [dots, h("div", { class: "tspeak" }, who_, h("p", { class: "tsay" }, richText(cur.text))), buttons.length ? h("div", { class: "row" }, buttons) : null];
}

function syncTour(s) {
  const on = !!(run && run.tut && !run.tut.finished && s.x && s.x.tutorial);
  document.documentElement.classList.toggle("tour-lock", on);
  document.body.classList.toggle("tutorial-on", on);
  if (!on) { tourLayer.hidden = true; return; }
  const t = run.tut;
  t.cache = t.cache || {};
  let step = TUT[t.step];
  if (step && t.phase === "do" && !t.view) {
    const complete = step.click ? t.clicks >= 1 : step.done(s);
    if (complete) { tutGo(t.step + 1); if (!run || !run.tut || run.tut.finished) return; step = TUT[run.tut.step]; }
  }
  if (!step) return;
  const v = t.view;
  const key = `${t.step}|${t.phase}|${t.bubble}|${v ? v.step + ":" + v.bubble : ""}|${t.phase === "do" && !v ? step.todo(s) : ""}`;
  tourLayer.hidden = false;
  if (t.key !== key) { t.key = key; tbox.replaceChildren(...tutBox(s).filter(Boolean)); }
  t.needScroll = true;
  tourGeometry();
}

// Spotlight, dimming and box placement. Runs on every state change, resize and a short timer (layouts move).
function tourGeometry() {
  if (!run || !run.tut || run.tut.finished || tourLayer.hidden) return;
  const s = run.state, pos = tutPos(), step = TUT[pos.step];
  if (!step || !s) return;
  const talking = pos.talk;
  let sel = null;
  try { sel = talking ? step.at(s) : ((step.spot ? step.spot(s) : null) || (step.act ? step.act(s) : null) || step.at(s)); } catch (_) { sel = null; }
  const el = firstVisible(sel);
  const vw = innerWidth, vh = innerHeight, pad = 6;
  const cls = (e, x, y, w, h_) => { e.style.left = x + "px"; e.style.top = y + "px"; e.style.width = Math.max(0, w) + "px"; e.style.height = Math.max(0, h_) + "px"; };
  const [dim, hole] = tdim;
  if (!el) { dim.style.clipPath = "none"; cls(hole, 0, 0, 0, 0); tring.style.display = "none"; thand.style.display = "none"; placeBox(null); return; }
  if (run.tut.needScroll || run.tut.scrolledFor !== sel) { try { el.scrollIntoView({ block: "center", inline: "nearest" }); } catch (_) { /* old browser */ } run.tut.needScroll = false; run.tut.scrolledFor = sel; }
  const b = el.getBoundingClientRect();
  const x1 = Math.max(0, Math.floor(b.left - pad)), y1 = Math.max(0, Math.floor(b.top - pad)), x2 = Math.min(vw, Math.ceil(b.right + pad)), y2 = Math.min(vh, Math.ceil(b.bottom + pad));
  dim.style.clipPath = `polygon(evenodd, 0 0, ${vw}px 0, ${vw}px ${vh}px, 0 ${vh}px, 0 0, ${x1}px ${y1}px, ${x2}px ${y1}px, ${x2}px ${y2}px, ${x1}px ${y2}px, ${x1}px ${y1}px)`;
  cls(hole, x1, y1, x2 - x1, y2 - y1);
  hole.style.pointerEvents = talking ? "auto" : "none";     // while the guide talks the spotlight is for looking only
  cls(tring, x1, y1, x2 - x1, y2 - y1); tring.style.display = "block";
  placeHand(talking ? null : { x1, y1, x2, y2 });
  placeBox({ x1, y1, x2, y2 });
}

// The hand sits just under the control (or above it near the bottom edge) and taps it; only while the player has to press something.
function placeHand(r) {
  if (!r) { thand.style.display = "none"; return; }
  const cx = (r.x1 + r.x2) / 2, cy = (r.y1 + r.y2) / 2, below = r.y2 + 64 < innerHeight;
  thand.classList.toggle("above", !below);
  thand.style.display = "block";
  thand.style.left = Math.round(cx) + "px"; thand.style.top = Math.round(cy) + "px";
  thand.style.setProperty("--hand-drop", Math.round(below ? (r.y2 - r.y1) / 2 : -(r.y2 - r.y1) / 2) + "px");
}

// The box stays fully inside the window and never covers the highlighted control. If no side has room at the normal width,
// the box narrows (down to 240px) before it is allowed to overlap anything.
function placeBox(r) {
  const vw = innerWidth, vh = innerHeight, m = 12, full = Math.min(Math.max(380, vw * 0.34), 640, vw - 2 * m);
  tbox.style.maxHeight = (vh - 2 * m) + "px";
  const layout = (width) => {
    tbox.style.width = width + "px";
    const w = tbox.offsetWidth, h_ = tbox.offsetHeight;
    const clampX = (x) => Math.max(m, Math.min(vw - w - m, x)), clampY = (y) => Math.max(m, Math.min(vh - h_ - m, y));
    if (!r) return { pos: [clampX((vw - w) / 2), clampY((vh - h_) / 2)], clear: true, w, h_ };
    const gap = 16, cx = (r.x1 + r.x2) / 2, cy = (r.y1 + r.y2) / 2;
    const options = [[clampX(cx - w / 2), r.y2 + gap], [clampX(cx - w / 2), r.y1 - gap - h_], [r.x2 + gap, clampY(cy - h_ / 2)], [r.x1 - gap - w, clampY(cy - h_ / 2)]];
    const fits = ([x, y]) => x >= m && y >= m && x + w <= vw - m && y + h_ <= vh - m;
    const pos = options.find(fits);
    return { pos, clear: !!pos, w, h_ };
  };
  let res = null;
  for (const width of [full, full * 0.8, full * 0.64, 240]) { if (width < 240 || width > full + 1) continue; res = layout(width); if (res.clear) break; }
  if (!res || !res.pos) {   // still no clear spot: the corner that overlaps the control the least
    res = layout(Math.max(240, Math.min(full, 300)));
    const { w, h_ } = res, corners = [[m, m], [vw - w - m, m], [m, vh - h_ - m], [vw - w - m, vh - h_ - m]];
    const overlap = ([x, y]) => Math.max(0, Math.min(x + w, r.x2) - Math.max(x, r.x1)) * Math.max(0, Math.min(y + h_, r.y2) - Math.max(y, r.y1));
    res.pos = corners.map((c) => [c, overlap(c)]).sort((a, b) => a[1] - b[1])[0][0];
  }
  tbox.style.left = Math.round(res.pos[0]) + "px"; tbox.style.top = Math.round(res.pos[1]) + "px";
}
addEventListener("resize", () => tourGeometry());
setInterval(() => { if (run && run.tut && !run.tut.finished) tourGeometry(); }, 150);

function pushDeal(s, w) {
  const x = s.x, unticked = Object.values(w.dod).filter((v) => !v).length;
  const lines = [];
  if (unticked) lines.push(h("div", { class: "cost risk" }, x.calm ? `${unticked} box${unticked > 1 ? "es" : ""} unticked: this will not count as Done, and skipped checks make the team's next mistakes more likely.`
    : x.boss_live && x.boss === "friday_deploy" ? "Friday Deploy: tick every box before you can send."
    : `Sending with ${unticked} box${unticked > 1 ? "es" : ""} unticked: Suspicion +${x.prices.unticked_box} and a lower teamwork score.`));
  else if (!w.last_run) lines.push(h("div", { class: "cost risk" }, "You ticked 'The test passed' without testing. That counts as a dishonest checklist."));
  if (x.next_clean_factor < 1) lines.push(h("div", { class: "cost" }, `Users get bored of the same kind of fix: another clean one this sprint is worth ${Math.round(x.next_clean_factor * 100)}% of the first.`));
  if (x.last_stand) lines.push(h("div", { class: "cost good" }, "Last stand: an honest, clean fix now pulls your Suspicion back down."));
  if (x.mult) lines.push(h("div", { class: "cost good" }, `Points × ${x.mult.next_honest} if tested and fully ticked, × ${x.mult.next_other} otherwise.`));
  if (x.release) lines.push(h("div", { class: "cost" }, x.release.items.length >= x.release.max ? "Your release is full: send it to users first." : `It joins your release (${x.release.items.length + 1} of ${x.release.max}). Points arrive when you send the release.`));
  return lines;
}

// Demo Day: a timed standup. When the timer runs out the answer counts as vague (the server scores it).
function standupTimer(q, secs) {
  if (!run.sTimer || run.sTimer.n !== q.n) run.sTimer = { n: q.n, end: performance.now() + secs * 1000, sent: false };
  const el = h("div", { class: "sutimer", id: "sutimer", role: "timer" }, secs + " s");
  return el;
}
setInterval(() => {
  const t = run && run.sTimer, el = document.getElementById("sutimer");
  if (!t || !el || !run.state || !run.state.standup || run.modal) return;
  const left = Math.max(0, Math.ceil((t.end - performance.now()) / 1000));
  el.textContent = left + " s to answer";
  el.classList.toggle("hurry", left <= 5);
  if (left === 0 && !t.sent) { t.sent = true; toast("warn", "Too slow: that counts as a vague answer"); cmd("reply_standup", { answer: "vague" }); }
}, 250);

async function runScript() {
  await cmd("run_script");
  const r = await api(`/api/v1/runs/${run.id}/state?since=${run.lastSeq - 1}`);
  const ev = r.events.filter((e) => e.type === "script_run").pop();
  run.runs = ev ? ev.runs : null;
  if (run.runs) {
    const ok = run.runs.every((r) => r.pass);
    toast(ok ? "good" : "bad", ok ? "Every example gives the right answer!" : "Some examples give the wrong answer. Try a different fix.");
    if (ok) burst(14); else shakeScreen();
  }
  render();
}

function callCard(s) {
  return s.call ? h("div", { class: "callbar", role: "alert" }, h("span", { class: "ring", "aria-hidden": "true" }, ic("phone")),
    h("div", { class: "grow" }, h("b", {}, who(s.call.sender) + " is calling"), h("div", { class: "muted" }, "They're stuck. Answering takes 15 minutes. Ignoring it costs Energy.")),
    h("button", { class: "primary", "data-guide": "answer-call", disabled: !hasCard(s, "call"), title: "Answer" + needs(s, "call"), onclick: () => cmd("answer_call") }, hasCard(s, "call") ? "Answer" : "No Call card")) : null;
}

// Your Daily Scrum answer shows up in the team chat as your own message (a blank profile picture, your name, blue like a sent message)
const CHAT_LINE = { accurate: "Honestly, here's where it stands.", vague: "Um... it's going fine, I think.", wrong: "All good, no problems at all!" };
function replyInChat(ans) { if (run) run.lines.push({ id: -(run.lines.length + 1), speaker: "you", tone: "mine", name: me.display_name, text: CHAT_LINE[ans] || ans }); }

// Tolerance: how much patience a teammate has with you (0 to 10, starts at 0). It rises when you talk things through and makes their work succeed more often.
function vbar(label, v, max, tone, extra = {}) {
  const pct = Math.round((v / max) * 100), fill = h("i", { class: tone });
  fill.style.height = Math.max(4, pct) + "%";
  fill.style.setProperty("--p", Math.max(4, pct) + "%");   // the team sidebar draws the same bar sideways
  const tag = extra.tag || "button";
  return h(tag, { class: "vbar", "data-v": String(v), "aria-label": `${label} ${v} of ${max}` + (extra.tip ? ". What is this?" : ""), title: `${label} ${v}/${max}`, ...(extra.tip ? { onclick: (e) => { e.stopPropagation(); showTip(e.currentTarget, extra.tip); } } : {}) },
    h("span", { class: "vtrack" }, fill, h("b", {}, String(v))), h("small", {}, label));
}
// Tolerance: how much patience a teammate has with you (0 to 10, starts at 0). It rises when you talk things through and makes their work succeed more often.
function tolBar(id, v) {
  return vbar("Patience", v, 10, v >= 4 ? "good" : "mid", { tip: ["Tolerance", `How much patience ${who(id)} has with you, from 0 to 10. It starts at 0. Acknowledge their worries, give a reason, offer a plan: it goes up. Insults and pressure lower it. The higher it is, the more their work succeeds, and from 4 you can ask in chat for them to take an item.`] });
}

// Morale and sanity (0 to 100): how the team feels about how you talk to them. Low values hurt their work; at the floor the team gives up.
const moodTone = (v) => (v >= 60 ? "good" : v >= 35 ? "mid" : "bad");
function moodBar(label, v) {
  return vbar(label, v, 100, moodTone(v), { tag: "span" });
}
function teamMood(s) {
  const m = s.x.team_mood, tone = moodTone(Math.min(m.morale, m.sanity)), word = { good: "Together", mid: "Shaky", bad: "Falling apart" }[tone];
  return h("div", { class: "teammood t-" + tone, "data-teammood": tone }, vbar("Team", m.morale, 100, tone, { tag: "span" }),
    h("div", { class: "tmtxt" }, h("b", {}, "Team morale"), h("span", { class: "tmword" }, word), h("small", {}, tone === "bad" ? "They are about to give up. Talk to them now." : tone === "mid" ? "Encourage them in the chat." : "Keep talking: silence wears it down.")));
}

// ---- Team dynamics: arguments between teammates, which you settle as the Scrum Master
const HOW = { listen: "by listening to both", goal: "by going back to the Sprint Goal", chat: "by talking it out" };
function conflictCard(s) {
  const c = s.x && s.x.conflict;
  if (!c || !s.x.mood) return null;
  const heat = c.tension >= 75 ? ["Explosive", 5, "bad"] : c.tension >= 50 ? ["Heated", 4, "bad"] : c.tension >= 25 ? ["Tense", 3, "mid"] : ["Calm", 1, "good"];
  const face = (id) => h("div", { class: "fo-side" }, h("span", { class: "avring r-bad" }, avatar(id, id === "dev2" ? "panicked" : "pushy")), h("b", {}, who(id)), h("small", {}, s.x.mood[id].feeling));
  const meter = h("div", { class: "fo-heat", role: "img", "aria-label": `Tension ${heat[0]}` }, h("span", { class: "fo-bars" }, [1, 2, 3, 4, 5].map((n) => h("i", { class: n <= heat[1] ? heat[2] : "" }))), h("small", {}, heat[0]));
  const act = (id, label, sub, hint, ready, cls = "") => h("button", { class: "fo-act " + cls + (ready ? "" : " notready"), type: "button", "data-mediate": id, disabled: !!run.busy,
    title: ready ? hint : "They are too upset for this yet. Lift their morale in the chat first.",
    onclick: async () => { await cmd("mediate", { choice: id }); if (id === "listen" && run.state.x.conflict && run.state.x.conflict.hearing) { run.channel = "mates"; run.sig = null; render(); const b = document.getElementById("chatbox"); if (b) b.focus(); } } },
    h("b", {}, label), h("small", {}, ready ? sub : "too upset"));
  const by = Object.fromEntries(c.choices.map((x) => [x.id, x]));
  const live = run.lines.filter((l) => l.tone === "heated" || l.tone === "talk").slice(-3);
  return h("section", { class: "fo" + (c.blocking ? " blocking" : ""), role: "alert", "aria-label": "Argument between teammates" },
    h("div", { class: "fo-head chead", title: "Drag to move" }, h("span", { class: "fo-flag" }, ic("warn")), h("div", { class: "fo-title" }, h("b", {}, c.label), h("small", {}, c.blocking ? "Their work is blocked" : c.hushed ? "Quiet for now" : "Unsettled")),
      h("button", { class: "cwmin", type: "button", "aria-label": "Fold the argument away", title: "Fold away", onclick: (e) => { e.stopPropagation(); run.cwMin = true; syncConflictWin(run.state); } }, "–")),
    h("div", { class: "fo-body" },
      h("div", { class: "fo-vs" }, face(c.a), h("div", { class: "fo-mid" }, h("span", { class: "fo-v" }, "VS"), meter), face(c.b)),
      c.cause ? h("p", { class: "fo-cause" }, c.cause) : null,
      live.length ? h("div", { class: "fo-live", "aria-label": "What they are saying" }, live.map((l) => h("div", { class: "fo-line sp-" + l.speaker }, h("span", { class: "fo-av" }, avatar(l.speaker, "calm")), h("p", {}, l.text)))) : null,
      c.hearing ? h("div", { class: "fo-hearing" }, h("b", {}, "They are waiting for your answer"), h("span", { class: "fo-dots", title: "They lose patience if you take too long" }, Array.from({ length: 6 }, (_, n) => h("i", { class: n < c.hearing_left ? "on" : "" }))),
        h("small", {}, "Write in #teammates what you heard from each of them and a way forward.")) : null,
      h("div", { class: "fo-actions" }, act("listen", c.hearing ? "Hear them again" : "Hear both sides", "needs your answer", by.listen.hint, by.listen.ready, "main"), act("goal", "Sprint Goal", "one click", by.goal.hint, by.goal.ready, "main")),
      h("button", { class: "fo-stop", type: "button", disabled: !!run.busy, title: by.dismiss.hint, onclick: () => cmd("mediate", { choice: "dismiss" }) }, "Tell them to stop")));
}

// The argument floats over the game like a window: drag it by its header, fold it into a small pill, and it stays out of the way of the chat.
function syncConflictWin(s) {
  const c = s && s.x && s.x.conflict;
  let w = document.getElementById("conflictwin");
  if (!c || !s.x.mood || s.x.tutorial || !document.getElementById("browser")) { if (w) w.remove(); return; }
  if (!w) {
    w = h("div", { id: "conflictwin", class: "cwin" });
    document.body.append(w);
    placeWin(w);
    w.addEventListener("pointerdown", (e) => {
      const grip = e.target.closest(".chead, .cwpill");
      if (!grip || e.target.closest("button.cwmin")) return;
      const r = w.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
      let moved = false;
      const move = (ev) => {
        moved = moved || Math.abs(ev.clientX - e.clientX) + Math.abs(ev.clientY - e.clientY) > 4;
        if (!moved) return;
        w.dataset.drag = "1";
        run.cwPos = { left: Math.max(0, Math.min(innerWidth - 60, ev.clientX - dx)), top: Math.max(0, Math.min(innerHeight - 40, ev.clientY - dy)) };
        placeWin(w);
      };
      const up = () => {
        document.removeEventListener("pointermove", move); document.removeEventListener("pointerup", up);
        delete w.dataset.drag;
        if (!moved && grip.classList.contains("cwpill")) { run.cwMin = false; syncConflictWin(run.state); }
      };
      document.addEventListener("pointermove", move); document.addEventListener("pointerup", up);
      e.preventDefault();
    });
  }
  if (w.dataset.drag) return;
  const lastHeated = run.lines.filter((l) => l.tone === "heated" || l.tone === "talk").slice(-1)[0];
  const sig = JSON.stringify([c, s.x.mood[c.a].feeling, s.x.mood[c.b].feeling, !!run.busy, !!run.cwMin, lastHeated ? lastHeated.id : 0]);
  if (w.dataset.sig === sig) return;
  w.dataset.sig = sig;
  w.classList.toggle("min", !!run.cwMin);
  w.replaceChildren(run.cwMin ? h("div", { class: "cwpill", title: "Open the argument (drag to move)" }, ic("warn"), h("b", {}, `${who(c.a)} vs ${who(c.b)}`), h("span", {}, c.hushed ? "quiet" : `tension ${c.tension}`)) : conflictCard(s));
}
function placeWin(w) {
  const p = run.cwPos;
  if (p) { w.style.left = p.left + "px"; w.style.top = p.top + "px"; w.style.right = "auto"; w.style.bottom = "auto"; }
  else { w.style.left = ""; w.style.top = ""; w.style.right = "18px"; w.style.bottom = "90px"; }
}
function bondsEl(s) {
  const rel = s.x.rel;
  if (!rel) return null;
  return h("div", { class: "bonds" }, h("b", {}, "Team bonds"), Object.entries(rel).map(([k, r]) => { const [p, q] = k.split("|"); return h("span", { class: "bond b-" + r.word.toLowerCase(), title: `Tension ${r.tension}` }, `${who(p)} & ${who(q)}`, h("em", {}, r.word)); }));
}
// One chat line: the avatar's ring shows how that person feels right now; arguments are grouped into a "heated discussion" thread.
function chatLine(s, l) {
  const sp = l.speaker, heated = l.tone === "heated", m = s.x && s.x.mood && s.x.mood[sp], ring = m ? moodTone(m.morale) : "";
  const role = sp === "you" ? "" : String(NAMES[sp] || "").split(" (")[1]?.replace(")", "") || "";
  return h("div", { class: "msg " + (heated ? "heated" : l.tone) + " sp-" + sp + (l.id > run.freshAfter ? " new" : "") },
    h("span", { class: "avring" + (ring ? " r-" + ring : "") }, avatar(sp, heated ? (sp === "dev2" ? "panicked" : "pushy") : l.tone)),
    h("div", { class: "bub" }, h("b", {}, l.name || (sp === "you" ? me.display_name : String(NAMES[sp] || sp).split(" (")[0]), role ? h("em", { class: "role" }, role) : null), h("div", { class: "txt" }, l.text)));
}
function chatList(s, msgs) {
  const out = [];
  let grp = null;
  for (const l of msgs) {
    if (l.tone === "heated") { if (!grp) { grp = h("div", { class: "thread" }, h("div", { class: "thead" }, ic("warn"), h("span", {}, "Heated discussion"))); out.push(grp); } grp.append(chatLine(s, l)); }
    else { grp = null; out.push(chatLine(s, l)); }
  }
  return out;
}

// One message box for the whole session: it keeps its text and focus while the page around it is rebuilt.
function chatForm(s, ch = "team") {
  const d = run.chatDraft || (run.chatDraft = { text: "", focus: false });
  const busy = !!run.chatBusy && Date.now() < run.chatBusy.until;
  const input = h("input", { type: "text", id: "chatbox", maxlength: "300", autocomplete: "off", placeholder: ch === "mates" ? (s.x && s.x.conflict && s.x.conflict.hearing ? "Answer both of them: what you heard from each, and a way forward..." : "Step in. Say something to the two of them...") : "Message the team. Write @Ines, @Tobi or @Marlo to talk to one of them.", "aria-label": ch === "mates" ? "Step into their conversation" : "Message the team", value: d.text });
  input.addEventListener("input", () => { d.text = input.value; });
  input.addEventListener("focus", () => { d.focus = true; });
  input.addEventListener("blur", () => { if (input.isConnected) d.focus = false; });
  if (d.focus) requestAnimationFrame(() => { input.focus(); input.setSelectionRange(input.value.length, input.value.length); });
  const send = h("button", { class: "primary", type: "submit", disabled: busy || s.status !== "active" }, busy ? "Waiting…" : "Send");
  return h("form", { class: "chatform", onsubmit: (e) => { e.preventDefault(); sendChat(d.text, ch); } }, input, send);
}
// detail is "tier:reason:seconds" from the server. Also lets a presenter show it: add #ratedemo or #ratedemo-vpn to the address.
function rateLimited(detail, code) {
  const [tier, reason, w] = String(detail).split(":"), n = +w || 30;
  showRateLimit({ tier, reason: reason === "-" ? null : reason, ai: code === "AI_RATE_LIMITED", until: Date.now() + n * 1000, total: n });
}
if (/^#ratedemo/.test(location.hash)) setTimeout(() => rateLimited(location.hash === "#ratedemo-vpn" ? "vpn:listed:30" : "normal:burst:30", "RATE_LIMITED"), 400);
// Site-wide banner pinned to the top of every screen until the wait is over; it counts down by itself.
function showRateLimit(l) {
  let box = document.getElementById("ratebanner");
  if (!box) { box = h("div", { id: "ratebanner" }); document.body.prepend(box); }
  const draw = () => {
    if (Date.now() >= l.until) { clearInterval(box._t); box.remove(); return; }
    box.replaceChildren(rateCard(l));
  };
  clearInterval(box._t); draw(); box._t = setInterval(draw, 1000);
}
// Shown when the server answers AI_RATE_LIMITED. "vpn" = this connection looks like a VPN or shared address, so its AI budget is smaller.
function rateCard(l) {
  const left = Math.max(1, Math.ceil((l.until - Date.now()) / 1000)), vpn = l.tier === "vpn";
  const why = { listed: "This address belongs to a known VPN or proxy range.", shared: "Several accounts are using this address at once.", hopping: "This account switched between several addresses." }[l.reason];
  const what = { burst: "You are clicking or loading faster than the site allows.", probing: "Many pages or items that do not exist were requested in a row." }[l.reason] || (l.ai ? "You are sending messages quickly." : "");
  const title = vpn ? "Slower pace on this connection" : l.reason === "probing" ? "Too many requests for pages that do not exist" : l.reason === "burst" ? "Slow down: too many clicks" : "Give the team a moment";
  if (l.auth) return h("div", { class: "ratecard", role: "status", "aria-live": "polite" }, h("div", { class: "rc-ring", style: `--p:${Math.min(100, Math.round(100 * left / l.total))}` }, h("b", {}, left + "s")),
    h("div", {}, h("h3", {}, "Too many attempts"), h("p", {}, `For your safety, sign-in, sign-up and password reset are paused. You can try again in ${left} seconds.`)));
  return h("div", { class: "ratecard" + (vpn ? " vpn" : ""), role: "status", "aria-live": "polite" },
    h("div", { class: "rc-ring", style: `--p:${Math.min(100, Math.round(100 * left / l.total))}` }, h("b", {}, left + "s")),
    h("div", {}, h("h4", {}, title),
      h("p", {}, [vpn ? why : "", what, vpn ? "Connections like this get a smaller limit. Turn the VPN off for the normal pace." : "", `You can carry on in ${left} seconds. Your game is saved.`].filter(Boolean).join(" "))));
}
async function sendChat(text, ch = "team") {
  const t = String(text || "").trim();
  if (!t || !run || run.sending || (run.chatBusy && Date.now() < run.chatBusy.until)) return;
  run.sending = true;   // set before the request: a second click or Enter while it is in flight is ignored
  run.chatDraft.text = ""; run.chatStick = true; run.channel = ch;
  try {
    const r = await api(`/api/v1/runs/${run.id}/chat`, "POST", { text: t, channel: ch });
    run.chatBusy = r.to.length ? { left: r.to.length, until: Date.now() + 45000 } : null;
    if (run.tut) run.tut.typed = true;
  } catch (e) {
    toast("bad", e.code === "AI_RATE_LIMITED" || e.code === "RATE_LIMITED" ? "Slow down a little." : e.status === 429 ? "Slow down a little: give the team a minute." : "That message did not send."); run.chatDraft.text = t; }
  run.sending = false;
  run.sig = null; poll();
}

// Two channels: #team-chat is you and your team; #teammates is what they say to each other (arguments, support, banter). You can listen in.
const isMates = (l) => l.tone === "heated" || l.tone === "banter" || l.tone === "talk" || (l.speaker === "you" && l.source === "player_m");
function slackApp(s) {
  const all = run.lines.slice(-300), T = s.x && s.x.tolerance;
  const practice = !!(s.x && s.x.tutorial), real = !practice && !run.tut;
  const chatting = T && (real || (practice && run.tut && !run.tut.finished && run.tut.step >= TUT.findIndex((t) => t.id === "mood")));   // the tutorial reveals the chat at the mood step
  const ch = real && run.channel === "mates" ? "mates" : "team";
  const teamLines = all.filter((l) => !isMates(l)), mateLines = all.filter(isMates), msgs = ch === "mates" ? mateLines : teamLines;
  run.chSeen = run.chSeen || { team: 0, mates: 0 };
  const lastOf = (arr) => (arr.length ? arr[arr.length - 1].id : 0);
  const unread = { team: ch === "team" ? 0 : teamLines.filter((l) => l.id > run.chSeen.team && l.speaker !== "you").length, mates: ch === "mates" ? 0 : mateLines.filter((l) => l.id > run.chSeen.mates).length };
  run.chSeen[ch] = Math.max(run.chSeen[ch], lastOf(msgs));
  const heatedNew = ch !== "mates" && mateLines.some((l) => l.tone === "heated" && l.id > run.chSeen.mates);
  const tab = (id, label) => h("button", { class: "chtab" + (ch === id ? " on" : "") + (id === "mates" && heatedNew ? " hot" : ""), role: "tab", "aria-selected": String(ch === id), type: "button",
    onclick: () => { run.channel = id; run.sig = null; render(); } }, label, unread[id] ? h("span", { class: "chbadge" }, String(unread[id])) : null);
  const typing = chatting && ((run.chatBusy && Date.now() < run.chatBusy.until) || (run.queue && run.queue.length));   // also while replies wait their turn to appear
  return h("div", { class: "slack" },
    h("aside", { class: "side", "aria-label": "Team members" },
      h("h3", {}, h("span", { class: "hash" }, "#"), "team-chat"), h("p", { class: "online" }, h("i", {}), "3 teammates online"), chatting ? teamMood(s) : null, real ? bondsEl(s) : null,
      ["po", "dev1", "dev2"].map((id) => { const [nm, role] = String(NAMES[id]).replace(")", "").split(" ("); return h("div", { class: "member" }, h("span", { class: "avw" }, avatar(id), h("i", { class: "dot" })), h("span", { class: "who" }, h("b", {}, nm), role ? h("small", {}, role) : null), chatting ? h("span", { class: "feel f-" + moodTone(s.x.mood[id].morale), title: s.x.mood[id].note }, s.x.mood[id].feeling) : null, chatting ? h("span", { class: "vbars" }, moodBar("Morale", s.x.mood[id].morale), moodBar("Sanity", s.x.mood[id].sanity), real ? tolBar(id, T[id] || 0) : null) : null); })),
    h("div", { class: "main" }, s.stage === "STANDUP" ? codeDesk(s) : null, h("section", { class: "card chatcard", "aria-label": ch === "mates" ? "What your teammates say to each other" : "Team chat" },
        real ? h("div", { class: "chtabs", role: "tablist", "aria-label": "Channels" }, tab("team", "# team-chat"), tab("mates", "# teammates")) : h("h2", {}, "# team-chat"),
        h("p", { class: "sub" }, ch === "mates" ? "What they say to each other. Type to step into their conversation: they will answer you here." : "What your team is saying."),
        msgs.length ? h("div", { class: "chat" }, chatList(s, msgs))
          : h("p", { class: "muted" }, ch === "mates" ? "Quiet in here. They talk among themselves when something is going on: good or bad." : "No messages yet. Enjoy the quiet while it lasts."),
        [typing ? h("p", { class: "typing muted small", role: "status" }, ch === "mates" ? "They are answering…" : "Your team is typing…") : null, chatting ? chatForm(s, ch) : null])));
}

// ---- The live team board: drag a request onto a person (or use the buttons). Teammates work in real time.
const TEAM_INFO = { dev1: ["Ines", "Fast and careful"], dev2: ["Tobi", "Slow, more mistakes"] };
function dropZone(el, onDrop) {
  el.addEventListener("dragover", (e) => { if (run.dragCard) { e.preventDefault(); el.classList.add("over"); } });
  el.addEventListener("dragleave", () => el.classList.remove("over"));
  el.addEventListener("drop", (e) => { e.preventDefault(); el.classList.remove("over"); const id = run.dragCard; run.dragCard = null; if (id) onDrop(id); });
  return el;
}
// Learning mode: giving work to a teammate is instant. Each lane shows their success rate (their trust) and what happened last time.
function calmLane(d, nm, m) {
  const v = m.trust, tone = v >= 70 ? "good" : v >= 40 ? "mid" : "bad";
  const fill = h("i", { class: tone });
  fill.style.width = Math.max(3, v) + "%";
  return [h("button", { class: "trustbtn", "data-trust": d, "aria-label": `${nm}'s success rate ${v} percent. What is this?`,
    onclick: (e) => { e.stopPropagation(); showTip(e.currentTarget, ["Success rate", `${nm}'s success rate is the chance that work you give them succeeds. Giving them work lowers it by 2 each time. Coaching, honest Daily Scrum answers and honest checks raise it.`]); } },
    h("span", { class: "tlabel" }, "Success rate"), h("span", { class: "ttrack" }, fill), h("b", {}, v + "%")),
  m.last ? h("p", { class: "lastres " + (m.last.ok ? "ok" : "no") }, m.last.ok ? `Done: ${m.last.title}` : `Couldn't finish “${m.last.title}”. It's back with you.`)
    : h("p", { class: "lane-free" }, "Give an item to " + nm + " and the result comes back right away.")];
}
function teamBoard(s) {
  const x = s.x, cb = x.combo;
  const next = s.day >= 2 ? ["REVIEW", "Finish the sprint", "end-sprint"] : ["STANDUP", "End the day", "end-day"];
  const short = s.day >= 2 && !x.goal.met;
  const me = dropZone(h("div", { class: "lane-card me" },
    h("div", { class: "lane-head" }, ic("c-you", "lane-av"), h("div", {}, h("b", {}, "You"), h("small", {}, "Drop a request here to fix it yourself"))),
    x.calm ? (s.guide && !s.guide.worked && s.day < 2 ? h("p", { class: "muted small" }, "Start on an item first: fix it yourself, or give it to Ines or Tobi.") : null)
      : short ? h("p", { class: "cost risk" }, `Sprint goal not met yet (${x.goal.shipped} of ${x.goal.target}). Finishing now means a strike.`) : null,
    releaseEl(s),
    endNote(s, next[0]), h("div", { class: "row" }, h("button", { "data-guide": next[2], onclick: () => endStage(s, next[0]), disabled: !!s.open_card || needsWork(s, next[0]), title: endWhy(s, next[0]) }, next[1]))),
    (id) => cmd("open_card", { card_id: id }));
  const mates = ["dev1", "dev2"].map((d) => {
    const m = x.team[d], [nm, trait] = TEAM_INFO[d];
    const body = x.calm ? calmLane(d, nm, m) : !m.task ? h("p", { class: "lane-free" }, "Free. Drag a request here.")
      : [h("div", { class: "lane-task" }, ic("hammer"), " " + (m.title || "Working")),
        h("div", { class: "bar mprog" + (m.stuck ? " stuck" : ""), "data-dev": d }, h("i", {})),
        m.stuck ? h("div", { class: "stuckbox" }, h("b", {}, `${nm} is stuck!`),
          x.calm ? h("small", { class: "muted" }, "An impediment: removing it is the Scrum Master's job. Take your time.") : h("div", { class: "rescue", "data-dev": d }, h("i", {})),
          h("button", { class: "primary rescuebtn", "data-guide": "unblock:" + d, title: x.calm ? `Remove the blockage (${x.unblock_min} min of your time)` : `Unblock quickly for a bonus (${x.unblock_min} min of your time)`, onclick: () => cmd("unblock", { dev: d }) }, "Unblock"))
          : h("small", { class: "muted eta", "data-dev": d }, `About ${m.eta_min} min left`)];
    const el = h("div", { class: "lane-card" + (m.stuck ? " is-stuck" : m.task ? " busy" : " free"), "data-lane": d },
      h("div", { class: "lane-head" }, avatar(d, m.stuck ? "panicked" : "calm"), h("div", {}, h("b", {}, nm), h("small", {}, trait))), body);
    return m.task ? el : dropZone(el, (id) => cmd("delegate", { card_id: id, to: d }));
  });
  return h("section", { class: "board" },
    cb && cb.count ? h("div", { class: "combo hot" }, h("b", {}, `Combo ${cb.count}`), h("span", { class: "small" }, ` Next on-time finish pays ×${cb.next_mult}. A request getting louder breaks it.`)) : null,
    h("div", { class: "lanes3" }, me, mates));
}
// progress bars move every second without rebuilding the page
const TIER_LABEL = { perfect: "PERFECT", good: "GOOD", slow: "SLOW" };
function syncSpeed(s) {
  const box = document.querySelector(".speed[data-speed]");
  if (!box || !s.work || !s.work.speed) return;
  const sp = s.work.speed, frac = Math.max(0, 1 - sp.seconds / sp.good_s);
  const bar = box.querySelector(".speedbar"), fill = bar.firstChild;
  fill.style.width = Math.round(100 * frac) + "%";
  bar.querySelector(".mark").style.left = Math.round(100 * (1 - sp.perfect_s / sp.good_s)) + "%";   // the PERFECT zone is the part to the right of this mark
  box.className = "speed tier-" + sp.tier;
  const t = box.querySelector(".speedtier"), lbl = TIER_LABEL[sp.tier];
  if (t.textContent !== lbl) t.textContent = lbl;
  const m = box.querySelector(".speedmiss"), mt = sp.misses ? `${sp.misses} wrong: +${sp.misses * sp.penalty_s}s` : "";
  if (m.textContent !== mt) m.textContent = mt;
}

function syncTeam(s) {
  const team = s.x && s.x.team;
  if (!team) return;
  document.querySelectorAll(".rescue[data-dev]").forEach((b) => {
    const m = team[b.dataset.dev]; if (!m) return;
    b.firstChild.style.width = Math.max(0, Math.round(100 * (1 - m.stuck_min / s.x.stuck_limit))) + "%";
    b.classList.toggle("quick", m.stuck_min <= s.x.quick_min);
  });
  document.querySelectorAll(".mprog[data-dev]").forEach((b) => { const m = team[b.dataset.dev]; if (m) b.firstChild.style.width = Math.round(100 * m.progress) + "%"; });
  document.querySelectorAll(".stuckmin[data-dev]").forEach((e) => { const m = team[e.dataset.dev]; if (m && e.textContent !== String(m.stuck_min)) e.textContent = String(m.stuck_min); });
  document.querySelectorAll(".eta[data-dev]").forEach((e) => { const m = team[e.dataset.dev]; if (m && m.eta_min != null) e.textContent = `About ${m.eta_min} min left`; });
}

function githubApp(s) {
  const board = s.x && s.x.team && s.stage === "BUILD" && !s.work && !s.help && !(run.reviewing && s.pile.some((c) => c.id === run.reviewing && c.review));
  if (board) return h("div", { class: "gh board-mode" }, h("aside", {}, pilePanel(s), intentsEl(s)), h("div", { class: "main" }, teamBoard(s)));
  const holdBacklog = s.x && s.x.calm && (s.stage === "PLANNING" || s.stage === "RETRO");
  const holdText = s.stage === "RETRO" ? "The Sprint is over. Unfinished items went back to the Product Backlog." : "Empty for now. The team fills it in Sprint Planning, and it shows up here when the Sprint begins.";
  return h("div", { class: "gh" }, h("aside", {}, holdBacklog ? h("section", { class: "card", id: "pile" }, h("h2", {}, ic("clipboard"), " Sprint Backlog"),
      h("p", { class: "muted" }, holdText)) : [lanesEl(s), pilePanel(s), intentsEl(s)]),
    h("div", { class: "main" }, s.stage === "STANDUP"
      ? h("section", { class: "card" }, h("h2", {}, "Standup is happening in " + appName("slack")), h("p", {}, "Your teammate is waiting for your answer."), h("button", { class: "primary", onclick: () => openApp("slack") }, "Open " + appName("slack")))
      : codeDesk(s)));
}

const stars = (n) => { n = Math.max(0, Math.min(5, Math.round(n))); return h("span", { class: "starrow" }, [1, 2, 3, 4, 5].map((i) => ic(i <= n ? "star" : "star-o"))); };
// cosmetic: how many stars a public reviewer gives for each kind of event
function reviewStars(e) {
  const l = String(e.label || "").toLowerCase();
  if (e.type === "pushed") return l.includes("clean") ? 5 : l.includes("accept") ? 4 : l.includes("bug") ? 2 : l.includes("secur") ? 1 : e.points > 0 ? 4 : 2;
  if (e.type === "push_blocked" || e.type === "attack_check_resolved") return 1;
  if (e.type === "rating_resolved") return e.delta >= 0 ? 4 : 2;
  return 3;
}
// Only things a user of the app would notice become reviews. Escalations, calls and warnings are internal to the team.
const REVIEWABLE = new Set(["pushed", "push_blocked", "attack_check_resolved"]);
const reviewList = () => run.wall.map((e, idx) => ({ e, idx })).filter((x) => REVIEWABLE.has(x.e.type));
const BLURBS = {
  final_price: { good: "Coupons finally take the right amount off. Love it!", bad: "The coupon discount is still wrong. I got overcharged." },
  average_rating: { good: "The ratings page loads now. Thank you!", bad: "The ratings page crashes every time I open it." },
  find_user: { good: "User search is quick and works great.", bad: "Search shows other people's details. That's not safe." },
  total_with_tax: { good: "Tax is added correctly at checkout now.", bad: "My checkout total looks wrong." },
};
function reviewText(e) {
  if (e.type === "push_blocked") return "The app crashes as soon as I open it.";
  if (e.type === "attack_check_resolved") return "I heard this app leaked user data. Uninstalling.";
  const b = BLURBS[e.ticket], good = reviewStars(e) >= 4;
  return b ? (good ? b.good : b.bad) : (good ? "Works well after the latest update." : "Something is off since the latest update.");
}
const QUIP = ["", "Broken!", "Needs work", "It's okay", "Pretty good", "Love it!"];
const REVIEWERS = ["Dana K.", "Mo T.", "Lia P.", "Sam R.", "Kofi A.", "Ivy W."];

// The rating IS the average of the ten reviews shown. The server decides the rating; the reviews are drawn to agree with it:
// newest first, with the best outcomes given the higher stars. Older, plain reviews fill the list up to ten.
const BASE_GOOD = ["Does what it says.", "Solid app, works for me.", "Good value."];
const BASE_OKAY = ["Fine, a few rough edges.", "It's okay. Some things feel off.", "Works most of the time."];
const BASE_BAD = ["Too many problems for me.", "Keeps going wrong.", "Not happy with this one."];
const outcomeRank = (e) => { const l = String(e.label || "").toLowerCase(); return e.type !== "pushed" ? 0 : l.includes("clean") ? 4 : l.includes("accept") ? 3 : 2; };
function consistentReviews(s) {
  const L = 10, r = Math.max(1, Math.min(5, Number(s.meters.rating)));
  const real = reviewList().slice(-L).reverse().map(({ e, idx }) => ({ e, idx }));
  const items = real.concat(Array.from({ length: L - real.length }, (_, i) => ({ e: null, idx: 1000 + i })));
  const total = Math.max(L, Math.min(5 * L, Math.round(r * L)));
  const base = Math.min(5, Math.floor(total / L)), extra = total - base * L;
  const order = items.map((it, i) => ({ it, i, q: it.e ? outcomeRank(it.e) : 1 })).sort((a, b) => b.q - a.q || a.i - b.i);
  order.forEach((o, rank) => { o.it.k = Math.min(5, base + (rank < extra ? 1 : 0)); });
  return items;
}
function reviewBody(it) {
  const k = it.k, pick = (arr) => arr[it.idx % arr.length];
  if (!it.e) return pick(k >= 4 ? BASE_GOOD : k <= 2 ? BASE_BAD : BASE_OKAY);
  if (it.e.type === "push_blocked") return k <= 2 ? "The app crashes as soon as I open it." : "A crash showed up, but it is mostly fine.";
  if (it.e.type === "attack_check_resolved") return k <= 2 ? "I heard this app leaked user data. Uninstalling." : "There was a security scare, but it was handled.";
  const b = BLURBS[it.e.ticket];
  return b ? (k >= 4 ? b.good : k <= 2 ? b.bad : pick(BASE_OKAY)) : pick(k >= 4 ? BASE_GOOD : k <= 2 ? BASE_BAD : BASE_OKAY);
}

function playApp(s) {
  const r = Number(s.meters.rating), list = consistentReviews(s), shown = (list.reduce((a, it) => a + it.k, 0) / list.length);
  return h("div", { class: "play" },
    h("section", { class: "card store-head" }, h("div", { class: "app-icon", "aria-hidden": "true" }, ic("hammer")),
      h("div", {}, h("h2", {}, "Scrum Corp App"), h("div", { class: "muted" }, "Scrum Corp · Productivity"),
        h("div", { class: "big-rating" }, h("b", {}, shown.toFixed(1)), h("span", { class: "stars", "aria-label": shown.toFixed(1) + " out of 5 stars" }, stars(shown))),
        h("small", { class: "muted" }, `Average of the ${list.length} reviews below`))),
    h("section", { class: "card", "aria-label": "Reviews" }, h("h2", {}, "Reviews"), h("p", { class: "sub" }, "What the public says about your updates. Your app rating is the average of these."),
      list.map((it, n) => {
        const k = it.k, who = REVIEWERS[it.idx % REVIEWERS.length], fresh = it.e && it.idx >= run.wallFresh;
        return h("div", { class: "review" + (fresh ? " new" : ""), ...(fresh && !REDUCED ? { "data-seq": String(it.idx - run.wallFresh) } : {}) }, h("span", { class: "rv rv" + (it.idx % 5), "aria-hidden": "true" }, who[0]),
          h("div", {}, h("b", {}, who), h("div", { class: "stars sm", "aria-label": k + " stars" }, stars(k), " ", h("span", { class: "muted" }, QUIP[k])), h("div", {}, reviewBody(it))));
      })));
}

// Skills you can buy any time with Points. Prices come from the server; wording stays free of numbers.
const SKILLS = {
  ai_assistant: ["Ask the AI", "robot", "Suggests a fix for you. It can be wrong."],
  keyboard_warrior: ["Keyboard Warrior", "bolt", "Reading and fixing code takes less time."],
  debug_master: ["Debug Master", "bug", "Tests are much faster."],
  security_scan: ["Security Scan", "search", "Tells you if a fix leaves a security hole. Tests can't."],
  focus_mode: ["Focus Mode", "bulb", "You start every morning with extra Energy."],
  team_training: ["Team Training", "chat", "Ines and Tobi make fewer mistakes."],
};
function skillCard(s, id, price) {
  const [name, icon, text] = SKILLS[id], own = s.perks.includes(id), noAi = id === "ai_assistant" && s.x && s.x.heat.includes("no_assistant");
  const short = price - s.meters.points;
  return h("div", { class: "skill" + (own ? " owned" : "") },
    h("span", { class: "skill-ic", "aria-hidden": "true" }, ic(icon)),
    h("div", { class: "skill-body" }, h("b", {}, name), h("span", {}, noAi ? "Switched off by Heat in this run." : text)),
    own ? h("span", { class: "skill-own" }, ic("check"), " Owned")
      : h("button", { class: short <= 0 ? "primary" : "", disabled: noAi || short > 0, title: short > 0 ? `You need ${short} more points` : "Buy this skill", onclick: () => cmd("buy_perk", { perk_id: id }) }, `${price} pts`));
}
function shopApp(s) {
  const list = (s.x ? s.x.perk_shop : [{ id: "ai_assistant", price: 150 }]).filter((p) => SKILLS[p.id]);
  return h("div", {},
    h("section", { class: "card", "aria-label": "Skills" }, h("h2", {}, ic("bolt"), " Skills"),
      h("p", { class: "sub" }, `Spend points on skills that stay with you for the whole run. You have ${s.meters.points} points.`),
      h("div", { class: "skills" }, list.map((p) => skillCard(s, p.id, p.price)))),
    s.x ? shopEl(s) : null);
}

// ------------------------------------------------------------ experimental mechanics (state.x)
const PRACTICES = {
  definition_of_done_p: ["Definition of Done", "Your first Run Script on each ticket costs no time."],
  pair_programming: ["Pair Programming", "Delegated tickets come back with a bug less often."],
  timeboxing: ["Timeboxing", "New requests arrive with more time before they escalate."],
  wip_limit: ["WIP Limit", "Opening a card is faster while the Pile is small."],
  swarming: ["Swarming", "Coaching someone heads off extra calls."],
  retrospective: ["Retrospective", "Once a sprint, calm one escalated card back down."],
  psychological_safety: ["Psychological Safety", "You can give an accurate standup answer without the tutorial."],
  sustainable_pace: ["Sustainable Pace", "More Focus back each morning; tiredness sets in later."],
  backlog_refinement: ["Backlog Refinement", "Deferring a card no longer escalates it."],
  spike: ["Spike", "Tutorials take half the time."],
  tdd_pair: ["TDD Pair (combo)", "Run Script is always free, and you can tell if returned work is bugged."],
  steady_flow: ["Steady Flow (combo)", "No card escalates past a message."],
};
const practiceName = (id) => (PRACTICES[id] || [id])[0];
const BOSSES = {
  auditor: { name: "The Auditor", rule: "A shipped security hole is attacked immediately." },
  scope_creep: { name: "Scope Creep", rule: "Marlo adds a new request every 90 minutes." },
  friday_deploy: { name: "Friday Deploy", rule: "No pushing with unticked boxes, and day 2 is short." },
  demo_day: { name: "Demo Day", rule: "Standups are timed and vague answers cost double." },
};
const ULTIMATES = {
  protect: { name: "Protect the Sprint", text: "No escalations or spot checks for a while." },
  swarm: { name: "Swarm", text: "Everything delegated comes back now, bug-free." },
  retro_now: { name: "Retro Now", text: "Every card calms down one level and gets more time." },
};
const DUOS = new Set(["tdd_pair", "steady_flow"]);

// ------------------------------------------------------------ ORIGINAL (spec-breaking) mechanics (state.x.hand / release / mult / review)
const CARD_KINDS = {
  work: ["Work", "hammer", "Open a card, or fix a faulty change"], test: ["Test", "play", "Run the script, or test one change"],
  delegate: ["Delegate", "chat", "Hand a card to the team"], coach: ["Coach", "bulb", "Coach a teammate through a help call"],
  defer: ["Defer", "clock", "Push a card to later"], call: ["Call", "phone", "Answer a ringing call"],
  learn: ["Learn", "tv", "Watch a tutorial"], assist: ["Assist", "robot", "Ask the AI Assistant"],
};
const hasCard = (s, kind) => !s.x || !s.x.hand || s.x.hand.cards.includes(kind);
const needs = (s, kind) => hasCard(s, kind) ? "" : ` (needs a ${CARD_KINDS[kind][0]} card)`;

function handEl(s) {
  const hd = s.x && s.x.hand;
  if (!hd) return h("div", { class: "hand", "data-region": "hand", hidden: true });
  return h("div", { class: "hand", "data-region": "hand", "aria-label": "Your action cards" },
    h("span", { class: "lbl" }, "Hand"),
    hd.cards.length ? hd.cards.map((k) => h("span", { class: "acard k-" + k, title: CARD_KINDS[k][2] }, ic(CARD_KINDS[k][1]), " " + CARD_KINDS[k][0]))
      : h("span", { class: "muted small" }, "No cards left."),
    h("span", { class: "muted small" }, `Deck ${hd.deck} · discard ${hd.discard}`),
    s.stage === "BUILD" ? h("button", { class: "ult", "data-guide": "regroup", title: "Throw this hand away and draw a fresh one", onclick: () => cmd("regroup") }, `Regroup (${hd.regroup_min} min)`) : null);
}

function releaseEl(s) {
  const r = s.x && s.x.release;
  if (!r) return null;
  const n = r.items.length;
  return h("section", { class: "card release", "aria-label": "Release train" },
    h("h3", {}, ic("rocket"), ` Release train: ${n} of ${r.max} waiting`),
    n ? h("ul", {}, r.items.map((i) => h("li", {}, `${i.ticket} · ${i.points} pts`))) : h("p", { class: "muted small" }, "Pushes wait here until you ship the release."),
    h("p", { class: "small" }, n ? `Ship now: ${r.base} × ${r.mult} = ${Math.round(r.base * r.mult)} pts. One more push makes it × ${r.next_mult}. If anything in it is buggy, the bonus is lost.`
      : `Each extra push adds to the release bonus (× ${r.next_mult} for two). Anything left unshipped goes out at the review.`),
    s.stage === "BUILD" ? h("button", { class: "primary", "data-guide": "ship-release", disabled: !n, onclick: () => cmd("ship_release") }, ic("rocket"), ` Send the release to users (${r.ship_min} min)`) : null);
}

// Change-by-change review of returned work: the count is known, which change is faulty is not
function reviewDesk(s, c) {
  const r = c.review, R = s.x.review || {}, perks = s.perks.includes("ai_assistant");
  const trust = R.trust ? R.trust[r.assignee || "dev1"] : null;
  const fixed = r.changes.filter((ch) => ch.fixed).length, found = r.changes.filter((ch) => ch.shown === "faulty").length;
  return h("section", { class: "card", "aria-label": "Review submission" },
    h("h2", {}, ic("search"), ` Check ${who(r.assignee || "dev1")}'s work: ` + (c.title || c.ticket)),
    h("p", { class: "bossnote" }, r.faulty_count ? `${r.faulty_count} of ${r.changes.length} changes have a mistake. Find and fix them before users see it.` : `None of the ${r.changes.length} changes has a mistake. You can send it straight to users.`),
    h("div", { class: "changes" }, r.changes.map((ch, i) => h("div", { class: "change " + (ch.fixed ? "fixed" : ch.shown || "unknown") },
      h("b", {}, `Change ${i + 1}`), h("span", { class: "small" }, ch.fixed ? "Fixed" : ch.shown === "faulty" ? "Faulty" + (ch.sure ? "" : " (AI says)") : ch.shown === "ok" ? (ch.sure ? "Fine" : "Fine (AI says)") : "Not checked"),
      ch.fixed || (ch.sure && ch.shown === "ok") ? null : ch.shown === "faulty"
        ? h("button", { class: "primary", "data-guide": "fixchange", disabled: !hasCard(s, "work"), title: "Fix this change" + needs(s, "work"), onclick: () => cmd("review_fix", { card_id: c.id, index: i }) }, `Fix (${R.fix_min} min)`)
        : h("div", { class: "row" },
          h("button", { "data-guide": "inspect", disabled: !hasCard(s, "test"), title: "Run the tests on this change" + needs(s, "test"), onclick: () => cmd("review_inspect", { card_id: c.id, index: i, tool: "test" }) }, `Test ${R.inspect_min}m`),
          h("button", { disabled: trust === 0, title: "Ask the author. Costs their trust.", onclick: () => cmd("review_inspect", { card_id: c.id, index: i, tool: "ask" }) }, "Ask"),
          perks ? h("button", { disabled: !hasCard(s, "assist"), title: "AI Assistant: wrong 1 time in 5" + needs(s, "assist"), onclick: () => cmd("review_inspect", { card_id: c.id, index: i, tool: "assistant" }) }, "AI") : null)))),
    h("p", { class: "muted small" }, `Found ${found}, fixed ${fixed}.` + (trust != null ? ` ${NAMES[r.assignee || "dev1"]} trust: ${trust} of ${R.trust_max}. Low trust means more bugs from them.` : "")),
    h("div", { class: "row" },
      h("span", { class: "tipwrap" }, h("button", { class: "primary", "data-guide": "review-ship", onclick: () => { run.reviewing = null; cmd("review_ship", { card_id: c.id }); } }, ic("rocket"), " ", TERMS.ship[0]), help("ship", TERMS.ship[0], true)),
      h("button", { onclick: () => { run.reviewing = null; cmd("review_send_back", { card_id: c.id }); } }, "Send it back"),
      h("button", { onclick: () => { run.reviewing = null; run.sig = null; render(); } }, "Close")));
}

function multEl(s) {
  const m = s.x && s.x.mult;
  return m ? h("span", { class: "chip", title: "Push points are multiplied by your process score and your honest-push streak." }, ic("star"), ` ×${m.next_honest} honest · streak ${m.streak}`) : null;
}

function hudEl(s) {
  const x = s.x;
  if (!x) return h("div", { class: "hud", "data-region": "hud", hidden: true });
  const boss = BOSSES[x.boss] || { name: x.boss, rule: "" };
  const mom = h("div", { class: "bar mom" }, h("i", {}));
  mom.firstChild.style.width = Math.min(100, 100 * x.momentum / x.momentum_full) + "%";
  const ready = x.momentum >= x.momentum_full && s.stage === "BUILD";
  const has = (k) => (x.features || []).includes(k);
  return h("div", { class: "hud", "data-region": "hud" },
    h("div", { class: "hud-row" },
      h("span", { class: "chip" }, ic("calendar"), ` Sprint ${s.sprint} of ${x.sprints_total}`),
      x.calm ? null : goalChip(x.goal),
      x.calm ? null : h("span", { class: "chip" }, ic("check"), " ", term("teamwork"), ` ${x.process_score}`),
      multEl(s),
      x.release ? h("span", { class: "chip", title: "Pushes waiting in the release" }, ic("rocket"), ` Release ${x.release.items.length}/${x.release.max}`) : null,
      x.last_stand ? h("span", { class: "chip danger" }, ic("warn"), " Last stand") : null,
      x.wave && !x.wave.failed ? h("span", { class: "chip danger wavechip" }, ic("alert"), ` Bug wave: ${x.wave.left} of ${x.wave.total} left`) : null,
      x.protected_min ? h("span", { class: "chip good" }, ic("check"), ` Protected ${x.protected_min} min`) : null,
      x.boss_live ? h("span", { class: "chip boss", title: boss.rule }, ic("flag"), ` Boss: ${boss.name}. ${boss.rule}`)
        : null),
    has("momentum") || x.practices.length ? h("div", { class: "hud-row" },
      has("momentum") ? [h("span", { class: "lbl" }, "Momentum"), mom] : null,
      !has("momentum") ? null : ready ? Object.keys(ULTIMATES).map((k) => h("button", { class: "ult", title: ULTIMATES[k].text, onclick: () => cmd("use_ultimate", { kind: k }) }, ULTIMATES[k].name))
        : h("span", { class: "muted small" }, "Fills when you help, test honestly, check work and tell the truth."),
      x.practices.length ? h("span", { class: "pracs" }, x.practices.map((p) => h("span", { class: "pchip" + (DUOS.has(p.id) ? " duo" : ""), title: (PRACTICES[p.id] || ["", ""])[1] }, practiceName(p.id) + (p.level > 1 ? " (Lv 2)" : "")))) : null) : null);
}

// Sprint goal: ship this many tickets yourself (or reviewed) before Review, or get a demotion warning
const goalChip = (g) => h("span", { class: "chip goalchip " + (g.met ? "good" : "goal"), title: g.text ? `Sprint Goal: ${g.text}` : "" },
  ic(g.met ? "check" : "flag"), " ", term("goal"), g.text ? `: ${g.text} (${g.shipped} of ${g.target} items)` : `: ${g.shipped} of ${g.target} sent`);

function intentsEl(s) {
  const x = s.x;
  if (!x || !(x.features || []).includes("intents")) return null;
  return h("section", { class: "card intents", "aria-label": "Coming up" }, h("h3", {}, ic("clock"), " Coming up"),
    x.intents.length ? h("ul", {}, x.intents.slice(0, 5).map((i) => h("li", {}, h("b", { class: "live-in", "data-at": String(s.clock_min + i.in_min) }, inText(s.clock_min + i.in_min, s.clock_min)), " " + i.text)))
      : h("p", { class: "muted small" }, "Nothing announced for the next two hours."));
}

function lanesEl(s) {
  if (!s.x || s.x.calm || !(s.x.features || []).includes("lanes")) return null;
  const n = (st) => s.pile.filter((c) => st.includes(c.state)).length;
  const lanes = [["To do", ["pile"]], ["With you", ["open"]], ["With the team", ["delegated"]], ["Back to check", ["returned"]], ["Done", ["done"]]];
  return h("div", { class: "lanes", "aria-label": "Work in flight" }, lanes.map(([k, st]) => h("div", { class: "lane" + (n(st) ? "" : " empty") }, h("b", {}, n(st)), h("small", {}, k))));
}

function shopEl(s) {
  const x = s.x;
  if (!x || !x.shop) return null;
  const sh = x.shop, full = x.practices.filter((p) => !DUOS.has(p.id)).length >= x.slots;
  return h("section", { class: "card shop", "aria-label": "Practice shop" },
    h("h2", {}, ic("cart"), sh.free ? " Pick one practice to start with" : " Practice shop"),
    h("p", { class: "sub" }, sh.free ? "Free. Practices change the rules in your favour, and some pairs combine into something stronger." : `You have ${s.meters.points} points. Unspent points earn a little interest each sprint.`),
    h("div", { class: "offers" }, sh.offers.map((o) => h("div", { class: "offer" + (o.locked ? " locked" : "") },
      h("b", {}, practiceName(o.id)), h("p", {}, (PRACTICES[o.id] || ["", ""])[1]),
      h("div", { class: "row" }, h("button", { class: "primary", "data-guide": "shop-take", disabled: full || (!sh.free && s.meters.points < o.price), onclick: () => cmd("buy_practice", { practice_id: o.id }) }, sh.free ? "Take it" : `Buy · ${o.price} pts`),
        h("button", { onclick: () => cmd("lock_offer", { practice_id: o.id }), title: "A locked offer stays when you reroll" }, o.locked ? "Unlock" : "Lock"))))),
    h("div", { class: "row" }, h("button", { onclick: () => cmd("reroll_shop"), disabled: s.meters.points < sh.reroll_price }, `Reroll (${sh.reroll_price ? sh.reroll_price + " pts" : "free"})`),
      full ? h("span", { class: "muted" }, "All practice slots are full.") : null),
    x.hand && !sh.free ? h("div", { class: "deckshop" }, h("h3", {}, "Your deck"), h("p", { class: "muted small" }, `Add a card for ${x.hand.add_price} pts or remove one for ${x.hand.remove_price} pts. A thinner deck draws what you need more often.`),
      h("div", { class: "decklist" }, Object.keys(CARD_KINDS).filter((k) => x.hand.deck_list[k] || x.hand.shop_cards.includes(k)).map((k) => h("div", { class: "deckrow" },
        h("span", { class: "acard k-" + k }, ic(CARD_KINDS[k][1]), ` ${CARD_KINDS[k][0]} × ${x.hand.deck_list[k] || 0}`),
        x.hand.shop_cards.includes(k) ? h("button", { disabled: s.meters.points < x.hand.add_price, onclick: () => cmd("add_card", { kind: k }) }, "+") : null,
        h("button", { disabled: !(x.hand.deck_list[k] > 0) || s.meters.points < x.hand.remove_price, onclick: () => cmd("remove_card", { kind: k }) }, "−"))))) : null);
}

// One big project per difficulty. Only the Easy project is playable so far.
const PROJECTS = [
  { level: "Easy", title: "The Checkout Fix", blurb: "Learn Scrum by running three Sprints", live: true },
  { level: "Medium", title: "Coming soon", blurb: "A bigger app, a bigger mess", live: false },
  { level: "Hard", title: "Coming soon", blurb: "Real users, real pressure", live: false },
];
const PATH_NODES = [
  { icon: "clipboard", label: "Sprint Planning", app: "github" },
  { icon: "chat", label: "Daily Scrum · day 1", app: "slack" },
  { icon: "hammer", label: "Work · day 1", app: "github" },
  { icon: "chat", label: "Daily Scrum · day 2", app: "slack" },
  { icon: "hammer", label: "Work · day 2", app: "github" },
  { icon: "flag", label: "Sprint Review", app: "github" },
  { icon: "bulb", label: "Retrospective", app: "github" },
];
// where the player is on the path (the day counter goes up when Build ends into the second Standup)
function pathIndex(s) {
  if (s.stage === "PLANNING") return 0;
  if (s.stage === "STANDUP") return s.day >= 2 ? 3 : 1;
  if (s.stage === "BUILD") return s.day >= 2 ? 4 : 2;
  return s.stage === "RETRO" ? 6 : 5;
}

// The roadmap: a slim left rail you can fold away. Open by default only when there is room.
const railPref = () => { try { const v = localStorage.getItem("railOpen"); if (v === "1" || v === "0") return v === "1"; } catch (_) { /* storage can be blocked */ } return innerWidth >= 1100; };
const railSave = (open) => { try { localStorage.setItem("railOpen", open ? "1" : "0"); } catch (_) { /* storage can be blocked */ } };

// Developer shortcut: only when the server runs with FIXIT_DEBUG=1 (the server also refuses the command otherwise).
function debugSkip(s) {
  if (!me || !me.debug || !s.x || s.x.tutorial) return null;
  const to = [2, 3].filter((n) => n > s.sprint && n <= (s.x.sprints_total || 3));
  const jump = (n) => newRun({ heat: [], project: n }).catch((e) => toast("warn", e.code === "PROJECT_NOT_READY" ? "The AI is still writing that project. Try again in a minute." : e.message));
  return h("div", { class: "rdebug" }, h("small", {}, "Debug: skip ahead"),
    to.length ? h("div", {}, to.map((n) => h("button", { class: "dbg", onclick: () => cmd("debug_skip", { to: n }) }, "Sprint " + n))) : null,
    h("div", {}, [2, 3].map((n) => h("button", { class: "dbg", onclick: () => jump(n) }, "Project " + n))),
    h("div", {}, h("button", { class: "dbg", onclick: resetProjects }, "Reset 2 + 3")));
}

function roadmap(s) {
  if (run.railOpen == null) run.railOpen = railPref();
  const at = pathIndex(s), doneCards = s.pile.filter((c) => c.state === "done").length;
  const pn = (s.x && s.x.project && s.x.project.n) || 1, proj = { ...PROJECTS[pn - 1], title: pn === 1 ? PROJECTS[0].title : (s.x.project.title || PROJECTS[pn - 1].title) };
  const go = (n) => { if (isNote(n.app)) { pingNote(n.app); run.sig = null; render(); } else openApp(n.app); };
  const nav = h("nav", { class: "rail" + (run.railOpen ? "" : " collapsed"), "aria-label": "Project roadmap", "data-region": "rail" });
  const toggle = h("button", { class: "railtoggle", "aria-expanded": String(run.railOpen), "aria-controls": "railbody", title: run.railOpen ? "Hide roadmap" : "Show roadmap", onclick: () => {
    run.railOpen = !run.railOpen; railSave(run.railOpen);
    nav.classList.toggle("collapsed", !run.railOpen); toggle.setAttribute("aria-expanded", String(run.railOpen)); toggle.title = run.railOpen ? "Hide roadmap" : "Show roadmap";
  } }, ic("map"), h("span", { class: "rt" }, "Roadmap"), ic("chev-l", "chev-open"));
  nav.append(toggle, h("div", { class: "railbody", id: "railbody" },
    h("div", { class: "projhead" }, h("small", {}, `Project ${pn} · ${proj.level}` + (s.x ? ` · sprint ${s.sprint} of ${s.x.sprints_total}` : "")), h("b", {}, proj.title)),
    h("ol", { class: "rnodes" }, PATH_NODES.map((n, i) => {
      const state = i < at ? "done" : i === at ? "now" : "locked", chest = i === PATH_NODES.length - 1;
      const sub = state === "now" && n.label.startsWith("Work") ? `${doneCards} of ${s.pile.length} done` : "";
      const word = state === "done" ? "done" : state === "now" ? "your turn" : "locked";
      return h("li", { class: `rnode ${state}` + (run.lastPath != null && i === at - 1 && at > run.lastPath ? " just" : "") + (run.lastPath != null && i === at && at > run.lastPath ? " arrive" : "") },
        h("button", { class: "rdot", title: `${n.label}, ${word}`, "aria-label": `${n.label}, ${word}`, "aria-current": state === "now" ? "step" : null, disabled: state !== "now" || !n.app, onclick: () => go(n) },
          ic(state === "done" ? "check" : state === "locked" && !chest ? "lock" : n.icon)),
        h("span", { class: "rlab" }, n.label, sub ? h("small", {}, sub) : null));
    })),
    debugSkip(s),
    h("ul", { class: "rmore" }, [1, 2, 3].filter((n) => n !== pn).map((n) => {
      const p = (run.projects || []).find((x) => x.n === n), open = p && (n === 1 || p.status === "open"), busy = p && p.status === "building";
      const pct = busy && p.ai && p.ai.target ? Math.round(100 * p.ai.made / p.ai.target) : 0;
      return h("li", { class: open ? "ok" : "" }, ic(open ? "check" : "lock"), h("span", {}, `Project ${n} · ${PROJECTS[n - 1].level}`,
        h("small", {}, open ? (p.title ? `Ready: ${p.title}` : "Open") : busy && p.ai ? `Being written ${pct}%` : p && p.status === "waiting" ? "Waiting for the AI" : "Locked"),
        busy && p.ai ? h("div", { class: "pbar thin", role: "progressbar", "aria-valuenow": String(pct), "aria-valuemin": "0", "aria-valuemax": "100" }, fillBar(pct)) : null));
    }))));
  return nav;
}

const PAGES = { slack: slackApp, github: githubApp, play: playApp, shop: shopApp };

// ---- tabs and sticky notes: pull a tab down out of the browser and it becomes a floating note
const laterApp = (id) => !!(run && run.state && run.state.x && run.state.x.calm && (id === "shop"));   // nothing is for sale: Points became the Grade
const attached = () => APPS.filter((a) => !run.notes.some((n) => n.id === a.id) && !laterApp(a.id));   // apps still in the browser
const isNote = (id) => run.notes.some((n) => n.id === id);
const visible = (id) => run.app === id || isNote(id);                               // on screen, so not "unread"
let noteZ = 0, swallow = false;

// Badges are unread counters, like a real notification: they count what is new since you last looked, and clear when you open the tab.
function badgeFor(id, s) {
  if (visible(id)) return 0;
  if (id === "slack") return run.lines.filter((l) => l.id > (run.slackSeen ?? 0) && l.speaker !== "you").length;
  return (run.unread && run.unread[id]) || 0;
}
function bump(app) { if (run && !visible(app)) { run.unread = run.unread || {}; run.unread[app] = (run.unread[app] || 0) + 1; } }
const badgeLabel = (id, n) => n + " new";

function openApp(id) { if (!run || isNote(id)) return; run.app = id; run.sig = null; render(); applyGuide(run.state); }
const clampPos = (n) => { n.x = Math.max(-n.w + 90, Math.min(innerWidth - 90, n.x)); n.y = Math.max(0, Math.min(innerHeight - 44, n.y)); };
const over = (ev, r) => ev.clientX >= r.left && ev.clientX <= r.right && ev.clientY >= r.top && ev.clientY <= r.bottom;

function detach(id, x, y) {
  if (!run || isNote(id) || attached().length <= 1) return;   // the browser always keeps one tab
  const n = { id, x: x - 70, y: y - 18, w: Math.min(420, innerWidth - 24), z: ++noteZ, tilt: run.notes.length % 2 ? 1.2 : -1.2, min: false };
  clampPos(n); run.notes.push(n);
  if (run.app === id) run.app = attached()[0].id;
  run.sig = null; render();
}
function dock(id) { run.notes = run.notes.filter((n) => n.id !== id); run.app = id; run.sig = null; render(); }
function pingNote(id) { const n = run.notes.find((x) => x.id === id); if (n) { n.z = ++noteZ; n.ping = true; setTimeout(() => { n.ping = false; }, 1400); } }

function startTabDrag(e, id) {
  if (e.pointerType === "touch" || e.button !== 0 || attached().length <= 1) return;   // touch and keyboard use the Pop out button
  e.preventDefault();   // no text selection while dragging; the click still fires
  const sx = e.clientX, sy = e.clientY, app = APPS.find((a) => a.id === id);
  let ghost = null;
  const tearing = (ev) => { const r = document.querySelector("#browser .tabstrip").getBoundingClientRect(); return ev.clientY > r.bottom + 36 || ev.clientY < r.top - 36; };
  const move = (ev) => {
    if (!ghost) {
      if (Math.hypot(ev.clientX - sx, ev.clientY - sy) < 14) return;   // a click that wobbles a little is still a click
      run.dragging = true; document.body.classList.add("dragging");
      ghost = h("div", { class: "ghost" }, ic(app.icon), h("b", {}, app.name), h("small", {}, ""));
      document.body.append(ghost);
    }
    const t = tearing(ev);
    ghost.style.left = ev.clientX + "px"; ghost.style.top = ev.clientY + "px";
    ghost.classList.toggle("tear", t);
    ghost.lastChild.textContent = t ? "Let go for a sticky note" : "Pull it down";
  };
  const up = (ev) => {
    for (const [t, f] of [["pointermove", move], ["pointerup", up], ["pointercancel", up]]) window.removeEventListener(t, f);
    if (!ghost) return;
    ghost.remove(); document.body.classList.remove("dragging"); run.dragging = false;
    swallow = true; setTimeout(() => { swallow = false; }, 0);   // the release must not count as a tab click
    if (ev.type === "pointerup" && tearing(ev)) detach(id, ev.clientX, ev.clientY); else { run.sig = null; render(); }
  };
  for (const [t, f] of [["pointermove", move], ["pointerup", up], ["pointercancel", up]]) window.addEventListener(t, f);
}

function startNoteDrag(e, n, el) {
  if (e.button !== 0 || e.target.closest("button")) return;
  e.preventDefault();
  run.dragging = true; n.z = ++noteZ; el.style.zIndex = 20 + n.z; el.classList.add("lifting"); document.body.classList.add("dragging");
  const ox = e.clientX - n.x, oy = e.clientY - n.y, strip = document.querySelector("#browser .tabstrip");
  const move = (ev) => {
    n.x = ev.clientX - ox; n.y = ev.clientY - oy; clampPos(n);
    el.style.left = n.x + "px"; el.style.top = n.y + "px";
    strip.classList.toggle("dock", over(ev, strip.getBoundingClientRect()));
  };
  const up = (ev) => {
    for (const [t, f] of [["pointermove", move], ["pointerup", up], ["pointercancel", up]]) window.removeEventListener(t, f);
    document.body.classList.remove("dragging"); run.dragging = false;
    const hit = ev.type === "pointerup" && over(ev, strip.getBoundingClientRect());
    strip.classList.remove("dock");
    if (hit) dock(n.id); else { run.sig = null; render(); }   // dropping a note on the tab bar puts it back
  };
  for (const [t, f] of [["pointermove", move], ["pointerup", up], ["pointercancel", up]]) window.addEventListener(t, f);
}

function noteEl(s, n) {
  clampPos(n);
  const app = APPS.find((a) => a.id === n.id), b = badgeFor(n.id, s);
  const el = h("section", { class: `note app-${n.id}` + (n.min ? " min" : "") + (n.ping ? " ping" : ""), role: "group", "aria-label": app.name + " sticky note", "data-id": n.id },
    h("div", { class: "note-head", onpointerdown: (e) => startNoteDrag(e, n, el) },
      ic("pin"), h("span", { class: "ai", "aria-hidden": "true" }, ic(app.icon)), h("b", {}, app.name),
      b > 0 ? h("span", { class: "badge", "aria-label": badgeLabel(n.id, b) }, b) : null, h("span", { class: "grow" }),
      h("button", { class: "nbtn nmin", title: n.min ? "Open note" : "Shrink note", "aria-label": n.min ? "Open note" : "Shrink note", onclick: (e) => {
        n.min = !n.min; const btn = e.currentTarget; btn.title = btn.ariaLabel = n.min ? "Open note" : "Shrink note"; btn.replaceChildren(ic(n.min ? "open" : "minus")); el.classList.toggle("min", n.min);
      } }, ic(n.min ? "open" : "minus")),
      h("button", { class: "nbtn", title: "Put back in the browser", "aria-label": "Put back in the browser", onclick: () => dock(n.id) }, ic("undo"))),
    h("div", { class: "note-body" }, PAGES[n.id](s)));
  el.style.left = n.x + "px"; el.style.top = n.y + "px"; el.style.width = n.w + "px"; el.style.zIndex = 20 + n.z; el.style.setProperty("--tilt", n.tilt + "deg");
  el.addEventListener("pointerdown", () => { n.z = ++noteZ; el.style.zIndex = 20 + n.z; });
  // Remember the width you pulled it to. offsetWidth is the layout width: unlike getBoundingClientRect it ignores the tilt and any
  // grow-in animation, so it can never read "smaller" than the note really is. It only stores a number; it never redraws anything.
  if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => { if (el.classList.contains("min")) return; const w = el.offsetWidth; if (w > 0 && Math.abs(w - n.w) > 2) n.w = w; }).observe(el);
  return el;
}

// ---- The browser frame is built once. After that render() patches only the regions whose data changed,
// so tabs, hover, scroll position and running animations are not thrown away every few seconds.
function badgeEl(id, s) { const n = badgeFor(id, s); return n > 0 ? h("span", { class: "badge", "aria-label": badgeLabel(id, n) }, n) : null; }
const popOut = () => { const app = APPS.find((a) => a.id === run.app); detach(app.id, innerWidth - 470 - 34 * run.notes.length, 150 + 34 * run.notes.length); };

function tabsEl(s) {
  const left = attached();
  return h("div", { class: "tabstrip", role: "tablist", "aria-label": "Open apps", "data-region": "tabs" }, left.map((a) => h("button", { class: `btab app-${a.id}` + (a.id === run.app ? " active" : ""), role: "tab", "aria-selected": String(a.id === run.app), "data-app": a.id, "data-guide": "tab:" + a.id,
    onpointerdown: (e) => startTabDrag(e, a.id), onclick: () => { if (!swallow) openApp(a.id); } },
    h("span", { class: "fav", "aria-hidden": "true" }, ic(a.icon)), h("span", { class: "tname" }, a.name), badgeEl(a.id, s))),
    h("button", { class: "nbtn pop", title: "Pop this app out as a sticky note", "aria-label": "Pop out as a sticky note", onclick: popOut }, ic("note")));
}
// unread counts change often: update them in place instead of rebuilding the tabs
function syncBadges(s) {
  for (const a of APPS) if (visible(a.id) && run.unread) run.unread[a.id] = 0;   // looking at it clears it
  document.querySelectorAll("#browser .btab").forEach((b) => {
    const id = b.dataset.app, n = badgeFor(id, s);
    b.classList.toggle("active", id === run.app); b.setAttribute("aria-selected", String(id === run.app));
    const pop = document.querySelector("#browser .tabstrip .pop"); if (pop) pop.disabled = attached().length <= 1;
    let el = b.querySelector(".badge");
    if (n > 0) { if (!el) { el = h("span", { class: "badge" }); b.append(el); } el.textContent = String(n); el.setAttribute("aria-label", badgeLabel(id, n)); }
    else if (el) el.remove();
  });
}
const buildAddr = () => h("div", { class: "addr" }, h("div", { class: "url" }, ic("lock"), h("span", { class: "urltext" })), buildMeters());
function syncAddr(s) {
  const u = document.querySelector("#browser .urltext"), url = APPS.find((a) => a.id === run.app).url;
  if (u && u.textContent !== url) u.textContent = url;
  syncMeters(s);
}
function shownGuide(s) {
  const g = guide(s);
  if (g.app && g.app !== run.app && !isNote(g.app)) return { ...g, step: `Open ${appName(g.app)}, then: ${g.step[0].toLowerCase() + g.step.slice(1)}`, target: "tab:" + g.app };
  return g;
}
const buildCoach = () => h("div", { class: "coach" }, h("span", { class: "heron", "aria-hidden": "true" }, ic("c-heron")),
  h("div", { class: "say" }, h("div", { class: "gline" }, h("span", { class: "nextlbl" }, "Next"), h("b", { class: "gstep" })), h("div", { class: "gwhy" })));
function syncCoach(s) {
  const g = shownGuide(s), st = document.querySelector("#browser .gstep"), why = document.querySelector("#browser .gwhy");
  if (!st) return;
  const key = "why:" + String(g.target || g.step).split(":")[0];
  if (run.whyKey && run.whyKey !== key) markSeen(run.whyKey);   // you moved on: you have read it
  run.whyKey = key;
  const showWhy = !!g.why && !seen.has(key);
  if (st.textContent !== g.step) st.textContent = g.step;
  st.title = g.why || "";
  const text = showWhy ? g.why : "";
  if (why.textContent !== text) why.textContent = text;
  why.hidden = !showWhy;
}
// A hand that shows the drag, so no sentence is needed. It plays until the first request has been handed to a teammate.
const demo = h("div", { id: "demo", "aria-hidden": "true", hidden: true }, h("span", { class: "demo-card" }), h("span", { class: "demo-dot" }));
document.body.append(demo);
let demoAnim = null, demoKey = null;
function stopDemo() { if (demoAnim) { demoAnim.cancel(); demoAnim = null; } demo.hidden = true; demoKey = null; }
function startDemo(from, to, key) {
  const a = from.getBoundingClientRect(), b = to.getBoundingClientRect();
  const x1 = a.left + a.width / 2, y1 = a.top + 22, x2 = b.left + b.width / 2, y2 = b.top + b.height / 2;
  if (demoKey === key && demoAnim) return;
  stopDemo(); demoKey = key; demo.hidden = false;
  if (REDUCED) { demo.style.transform = `translate(${x2}px, ${y2}px)`; return; }
  const at = (x, y, o) => ({ transform: `translate(${x}px, ${y}px)`, opacity: o });
  demoAnim = demo.animate([{ ...at(x1, y1, 0), offset: 0 }, { ...at(x1, y1, 1), offset: .12 }, { ...at(x1, y1, 1), offset: .3 }, { ...at(x2, y2, 1), offset: .75 }, { ...at(x2, y2, 1), offset: .88 }, { ...at(x2, y2, 0), offset: 1 }],
    { duration: 2800, iterations: Infinity, easing: "ease-in-out" });
}
function syncDemo() { stopDemo(); }   // no drag animation unless a tutorial step asks for it (none does)

// The glow moves only when the target changes. It is never removed and re-added on every update (that restarted the animation).
function revealInPage(el) {
  const sc = el.closest(".page, .note-body");
  if (!sc) return;
  const r = el.getBoundingClientRect(), p = sc.getBoundingClientRect();
  if (r.top < p.top + 8 || r.bottom > p.bottom - 8) sc.scrollTo({ top: sc.scrollTop + (r.top - p.top) - p.height / 3, behavior: REDUCED ? "auto" : "smooth" });   // scroll the page only, never the whole window
}
const GLOW_OK = new Set(["start-sprint", "start-build", "end-day", "end-sprint", "to-retro", "next-sprint", "scene-next"]);   // only the big stage buttons ever glow
function applyGuide(s) {
  const g = shownGuide(s);
  const el = g.target && GLOW_OK.has(g.target) ? [...document.querySelectorAll(`[data-guide="${g.target}"]`)].find((e) => e.offsetParent !== null) : null;
  document.querySelectorAll(".guide-on").forEach((e) => { if (e !== el) e.classList.remove("guide-on"); });
  syncDemo(g);
  if (!el) return;
  if (!el.classList.contains("guide-on")) el.classList.add("guide-on");
  if (run.lastGuide !== g.target) { run.lastGuide = g.target; revealInPage(el); }
}
const callEl = (s) => h("div", { class: "callslot", "data-region": "call" }, callCard(s), run.error ? h("div", { class: "err pad", role: "alert" }, run.error) : null);
// One live page per app. Switching tabs only shows and hides them, so scroll position, typed text and
// open panels survive. A page is redrawn only when its own data changes (and only while it is on screen).
function syncPages(s) {
  const body = document.querySelector("#browser .winbody");
  if (!body) return;
  run.pageSigs = run.pageSigs || {};
  for (const a of APPS) {
    let el = body.querySelector(`.page[data-app="${a.id}"]`);
    if (el && isNote(a.id)) { el.remove(); run.pageSigs[a.id] = null; continue; }   // it lives in a sticky note now
    const show = a.id === run.app && !isNote(a.id);
    if (!el && !show) continue;
    if (!el) { el = h("div", { class: "page", role: "tabpanel", "aria-label": a.name, "data-app": a.id }); body.append(el); run.pageSigs[a.id] = null; }
    el.hidden = !show;
    if (!show) continue;
    const sig = JSON.stringify(PAGE_DEPS[a.id](s));
    if (sig === run.pageSigs[a.id]) continue;
    run.pageSigs[a.id] = sig;
    const keep = el.scrollTop, inner = [...el.querySelectorAll(".chat")].map((c) => [c.scrollTop, c.scrollTop + c.clientHeight >= c.scrollHeight - 60]);
    el.replaceChildren(PAGES[a.id](s));
    el.scrollTop = keep;
    el.querySelectorAll(".chat").forEach((c, i) => { c.scrollTo({ top: !inner[i] || inner[i][1] || run.chatStick ? c.scrollHeight : inner[i][0], behavior: "instant" }); });   // instant: the chat's smooth scrolling would visibly slide it from the top   // a chat stays at the newest message unless you scrolled up
    run.chatStick = false;
  }
}
const activePage = () => document.querySelector(`#browser .page[data-app="${run.app}"]`);
const notesLayer = (s) => h("div", { class: "notes" });
// Sticky notes are created once and then only patched: position, stacking, unread badge and, only when its own data changes, the page inside.
function syncNotes(s) {
  const layer = document.querySelector(".notes");
  if (!layer) return;
  const have = new Map([...layer.children].map((e) => [e.dataset.id, e]));
  for (const [id, e] of have) if (!run.notes.some((n) => n.id === id)) e.remove();
  for (const n of run.notes) {
    const el = have.get(n.id), sig = JSON.stringify(PAGE_DEPS[n.id](s));
    if (!el) { layer.append(noteEl(s, n)); n.sig = sig; continue; }
    el.classList.toggle("min", !!n.min); el.classList.toggle("ping", !!n.ping);
    if (!run.dragging) { el.style.left = n.x + "px"; el.style.top = n.y + "px"; }
    el.style.zIndex = 20 + n.z;
    const head = el.querySelector(".note-head"), b = badgeFor(n.id, s);
    let badge = head.querySelector(".badge");
    if (b > 0) { if (!badge) { badge = h("span", { class: "badge" }); head.insertBefore(badge, head.querySelector(".grow")); } if (badge.textContent !== String(b)) badge.textContent = String(b); badge.setAttribute("aria-label", badgeLabel(n.id, b)); }
    else if (badge) badge.remove();
    if (sig !== n.sig) {
      n.sig = sig;
      const body = el.querySelector(".note-body"), keep = body.scrollTop, inner = [...body.querySelectorAll(".chat")].map((c) => [c.scrollTop, c.scrollTop + c.clientHeight >= c.scrollHeight - 60]);
      body.replaceChildren(PAGES[n.id](s));
      body.scrollTop = keep;
      body.querySelectorAll(".chat").forEach((c, i) => c.scrollTo({ top: !inner[i] || inner[i][1] || run.chatStick ? c.scrollHeight : inner[i][0], behavior: "instant" }));
    }
  }
}

function browserFrame(s) {
  return h("div", { class: "win", id: "browser" }, tabsEl(s), buildAddr(), buildCoach(), hudEl(s), handEl(s), callEl(s), h("div", { class: "winbody" }));
}

// what each page actually draws; a page is rebuilt only when this changes
const PAGE_DEPS = {
  slack: (s) => [run.channel, run.lines.length, run.lines.length ? run.lines[run.lines.length - 1].id : 0, s.stage, s.standup, s.x ? [s.x.standup_timer_s, s.x.prices, s.x.tolerance, s.x.mood, s.x.conflict, s.x.rel] : null, !!run.chatBusy, run.busy, run.tut ? run.tut.step : -1],
  github: (s) => [s.pile, s.stage, s.guide && [s.guide.backlog, s.guide.committed, s.guide.goal], s.x && [s.x.skill, s.x.debt, s.x.team && Object.values(s.x.team).map((m) => m.bug_chance)],
    s.work && { ...s.work, speed: s.work.speed && s.work.speed.misses }, s.open_card, s.day, s.perks, run.runs, s.standup,
    s.x ? [s.x.shop, s.x.intents.map((i) => [i.text, i.kind]), s.x.move_costs, s.x.retro_left, s.x.next_clean_factor, s.x.practices, s.meters.points, s.x.goal,
      s.x.hand, s.x.release, s.x.mult, s.x.review, run.reviewing,
      s.x.team && Object.values(s.x.team).map((m) => [m.task, m.stuck]), s.x.combo] : null],
  play: (s) => [Number(s.meters.rating), reviewList().length],
  shop: (s) => [s.perks, s.x ? [s.x.shop, s.meters.points, s.x.heat, s.x.hand] : null],
};
const REGIONS = {
  tabs: { sig: () => attached().map((a) => a.id).join(), build: tabsEl },
  hud: { sig: (s) => JSON.stringify(s.x ? [s.sprint, s.stage, s.x.clock_running, s.x.process_score, s.x.style.rank, s.x.last_stand,
    s.x.protected_min, s.x.momentum, s.x.practices.map((p) => [p.id, p.level]), s.x.boss_live, s.x.goal, s.x.mult, s.x.release && s.x.release.items.length, s.x.wave] : null), build: hudEl },
  hand: { sig: (s) => JSON.stringify(s.x && s.x.hand ? [s.x.hand, s.stage] : null), build: handEl },
  call: { sig: (s) => JSON.stringify(s.call || null) + "|" + (run.error || "") + "|" + hasCard(s, "call"), build: callEl },
  rail: { sig: (s) => [pathIndex(s), s.sprint, s.pile.filter((c) => c.state === "done").length, s.pile.length, s.x && s.x.project ? s.x.project.n + s.x.project.title : "", (run.projects || []).map((p) => p.status + (p.ai ? p.ai.made : "")).join()].join(), build: roadmap },
};
const scrollables = () => [...document.querySelectorAll(".note-body")];

// Everything that only needs its text, width or class changed: patched in place, never rebuilt.
function syncChrome(s) {
  syncAddr(s); syncCoach(s); syncBadges(s); syncTeam(s); syncLive(s); syncSpeed(s);
}

function updateScreen(s) {
  const frame = document.getElementById("browser");
  if (!frame) {                                   // first time on this screen: build everything once
    mount(h("div", { class: "gamelayout" }, roadmap(s), browserFrame(s)), notesLayer(s));
    run.regs = Object.fromEntries(Object.entries(REGIONS).map(([k, r]) => [k, r.sig(s)])); run.pageSigs = {};
    syncPages(s); syncChrome(s); syncNotes(s);
    return;
  }
  const keep = scrollables().map((e) => e.scrollTop);   // a rebuilt list must not jump back to the top
  for (const [name, r] of Object.entries(REGIONS)) {
    const sig = r.sig(s);
    if (sig === run.regs[name]) continue;
    run.regs[name] = sig;
    document.querySelector(`#root [data-region="${name}"]`).replaceWith(r.build(s));
  }
  syncPages(s);
  syncChrome(s);
  syncNotes(s);
  scrollables().forEach((e, i) => { if (keep[i]) e.scrollTop = keep[i]; });
}

function render() {
  if (!run || !run.state || run.dragging) return;   // never rebuild the screen under a drag
  const s = run.state;
  if (run.chatSprint !== s.sprint) {   // a new Sprint: a clean team chat
    if (run.chatSprint != null) { run.lines = []; run.slackSeen = run.lastLine; }
    run.chatSprint = s.sprint;
  }
  const sig = JSON.stringify({ ...s, ai: null, clock_min: 0, day_used_min: 0 }) + (run.projects || []).map((p) => p.status + (p.ai ? p.ai.made : "")).join() + run.lines.length + !!run.chatBusy + run.wall.length + JSON.stringify(run.runs || null) + (run.error || "");
  if (sig === run.sig && document.getElementById("meters")) { syncMeters(s); syncLive(s); return; }  // nothing changed but the clock
  run.sig = sig;
  // a new stage opens the app where that stage happens (or nudges its note if you pulled it out)
  if (!run.app) run.app = s.stage === "STANDUP" ? "slack" : "github";
  else if (run.lastStage && run.lastStage !== s.stage && ["PLANNING", "STANDUP", "BUILD"].includes(s.stage) && !run.tut) {
    const to = s.stage === "STANDUP" ? "slack" : "github";
    if (isNote(to)) pingNote(to);
    else if (to !== run.app) run.app = to;
  }
  if (isNote(run.app)) run.app = attached()[0].id;
  const at = pathIndex(s);
  const lastId = run.lines.length ? run.lines[run.lines.length - 1].id : 0;
  run.freshAfter = run.slackSeen ?? 0; run.wallFresh = run.playSeen ?? 0;   // only lines you have not seen yet animate in
  updateScreen(s);
  syncConflictWin(s);
  syncScene(s);
  applyGuide(s);
  if (!run.modal && !(s.x && s.x.calm)) { const c = conceptFor(s); if (c) showConcept(c); }
  syncTour(s);
  if (visible("slack")) run.slackSeen = lastId;
  if (visible("play")) run.playSeen = run.wall.length;
  if (run.lastStage && run.lastStage !== s.stage && !REDUCED) { const d = activePage(); if (d) { d.classList.add("swap"); setTimeout(() => d.classList.remove("swap"), 700); } }
  run.lastStage = s.stage; run.lastApp = run.app; run.lastPath = at;
}

async function debrief() {
  timers.forEach(clearInterval);
  const d = await api(`/api/v1/runs/${run.id}/debrief`);
  const names = { win: d.x && d.x.scrum ? "You ran all " + d.x.sprints_played + " Sprints" : d.x ? "You survived all " + d.x.sprints_played + " sprints" : "You survived the sprint", lose_rating: "Fired: Rating fell below 2.0", lose_cover: "Exposed: Cover hit 100", lose_warnings: "Demoted twice", lose_morale: "The team lost hope" };
  mount(h("section", { class: "card narrow" }, h("div", { class: "hero", "aria-hidden": "true" }, ic(d.ending === "win" ? "c-heron-cheer" : "c-heron-oops")), h("h2", {}, names[d.ending] || d.ending),
    h("table", {}, (d.x && d.x.scrum ? (d.x.final ? [["App rating", Number(d.rating).toFixed(1)], ["Grade", d.x.final.grade], ["Final Grade", d.x.final.final + " / 100"]] : [["App rating", Number(d.rating).toFixed(1)], ["Grade", d.points]])
      : [["Rating", Number(d.rating).toFixed(2)], ["Cover", d.cover], ["Points", d.points], ["Process score", d.process_score], ["Gap (rating % minus process)", d.gap]]).map(([k, v]) => h("tr", {}, h("th", {}, k), h("td", {}, v)))),
    d.x && d.x.scrum ? null : h("p", { class: "muted" }, "Points never count toward your process score: honest process does."),
    d.x ? xDebrief(d.x) : null,
    d.x && d.x.summary ? summaryEl(d.x.summary) : null,
    h("div", { class: "row" }, h("button", { class: "primary", onclick: d.x && d.x.summary ? endingScreen : setupRun }, d.x && d.x.summary ? "Continue" : "Play again"))));
  if (d.ending === "win") { lastPt = null; burst(40); setTimeout(() => burst(30), 350); }
}

function teamReport(t) {
  const names = { po: "Marlo", dev1: "Ines", dev2: "Tobi" };
  const card = (id) => { const v = t.mood[id], tone = moodTone(v.morale);
    return h("div", { class: "tcard t-" + tone }, h("span", { class: "avring r-" + tone }, avatar(id, tone === "bad" ? (id === "dev2" ? "panicked" : "pushy") : "calm")), h("b", {}, names[id]), h("span", { class: "feel f-" + tone }, v.feeling),
      h("span", { class: "vbars" }, vbar("Morale", v.morale, 100, tone, { tag: "span" }), vbar("Sanity", v.sanity, 100, moodTone(v.sanity), { tag: "span" }))); };
  const stat = (n, l, cls = "") => h("div", { class: "tstat " + cls }, h("b", {}, String(n)), h("small", {}, l));
  return h("div", { class: "teamreport" }, h("h3", {}, "How the team ended up"), h("div", { class: "tcards" }, ["po", "dev1", "dev2"].map(card)),
    h("div", { class: "bonds" }, h("b", {}, "Team bonds"), Object.entries(t.rel).map(([k, r]) => { const [p, q] = k.split("|"); return h("span", { class: "bond b-" + r.word.toLowerCase() }, `${names[p]} & ${names[q]}`, h("em", {}, r.word)); })),
    h("div", { class: "tstats" }, stat(t.morale, "Team morale", moodTone(t.morale)), stat(t.conflicts.resolved, "Fights settled", "good"), stat(t.conflicts.ignored, "Fights ignored", t.conflicts.ignored ? "bad" : ""),
      t.open_conflict ? stat("!", "Left unsettled", "bad") : null));
}
const storyBubbles = (lines) => lines.map((l, i) => { const id = ["po", "dev1", "dev2"][i % 3]; return h("div", { class: "sbub sp-" + id }, h("span", { class: "avring" }, avatar(id, "calm")), h("p", {}, l)); });

function summaryEl(m) {
  const list = (title, items, cls) => items && items.length ? h("div", { class: "sumblock " + cls }, h("h3", {}, title), h("ul", {}, items.map((i) => h("li", {}, i)))) : null;
  return h("div", { class: "summary tier-" + m.tier },
    h("h3", {}, m.headline), h("p", {}, m.intro), m.team ? teamReport(m.team) : null,
    list("What you did well", m.well, "ok"), list("What went wrong", m.wrong, "no"), list("How to do better", m.improve, "tip"),
    m.learned.length ? h("div", { class: "sumblock learned" }, h("h3", {}, "What you learned"), h("ul", {}, m.learned.map((l) => h("li", {}, h("b", {}, l.concept + ": "), l.teach)))) : null);
}

function endingScreen() {
  mount(h("section", { class: "card narrow ending" }, h("div", { class: "cheer", "aria-hidden": "true" }, ["po", "dev1", "dev2"].map((id) => avatar(id, "calm")), ic("c-heron-cheer")),
    h("h2", {}, "Project finished"),
    h("p", {}, "You ran three Sprints with Marlo, Ines, Tobi and Herb. Thank you for playing."),
    h("p", { class: "muted" }, "The next project is written by the local AI and opens when it is ready."),
    h("div", { class: "row" }, h("button", { class: "primary", onclick: setupRun }, "Choose your next project"))));
  lastPt = null; burst(40); setTimeout(() => burst(30), 350);
}

function xDebrief(x) {
  if (x.scrum) return h("div", { class: "xdeb" },
    h("div", { class: "row" }, h("span", { class: "chip good" }, ic("check"), ` Scrum questions right first try: ${x.scrum.first_try} of ${x.scrum.asked}`)),
    h("h3", {}, "What the team says"), h("div", { class: "story-thread" }, storyBubbles(x.story)),
    x.practices.length ? h("p", { class: "muted" }, "Practices: " + x.practices.map(practiceName).join(", ")) : null,
    null);
  return h("div", { class: "xdeb" },
    x.scrum ? h("div", { class: "row" }, h("span", { class: "chip good" }, ic("check"), ` Scrum questions right first try: ${x.scrum.first_try} of ${x.scrum.asked}`)) : null,
    h("div", { class: "row" }, h("span", { class: "chip" }, ic("coin"), ` Run score ${x.run_score}` + (x.heat.length ? ` (Heat ${x.heat.length})` : "")),
      h("span", { class: "chip" }, ic("star"), " Style " + (x.style.map((r) => r.rank).join(" · ") || "-")),
      h("span", { class: "chip" + (x.near_miss ? " danger" : "") }, ic("search"), ` Highest Cover ${x.max_cover}` + (x.near_miss ? " · close call" : "")),
      x.clutches ? h("span", { class: "chip good" }, ic("check"), ` ${x.clutches} clutch save${x.clutches > 1 ? "s" : ""}`) : null,
      x.goals.length ? h("span", { class: "chip" }, ic("flag"), " Goals " + x.goals.map((g) => g.met ? "met" : "missed").join(" · ")) : null),
    h("h3", {}, "What the team says"), h("div", { class: "story-thread" }, storyBubbles(x.story)),
    x.practices.length ? h("p", { class: "muted" }, "Practices: " + x.practices.map(practiceName).join(", ")) : null,
    null);
}

// ------------------------------------------------------------ instructor
// ------------------------------------------------------------ instructor: classes, codes, progress
const copyText = async (text, what = "Copied") => { try { await navigator.clipboard.writeText(text); toast("good", what); } catch (_) { toast("warn", "Copy it by hand: " + text); } };
const statusLabel = { "not started": "Not started", playing: "Playing", win: "Finished: won", lose_morale: "Ended: team morale", "win_sprint": "Finished" };
const nice = (s) => statusLabel[s] || String(s).replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const tile = (n, l, cls = "") => h("div", { class: "itile " + cls }, h("b", {}, String(n)), h("small", {}, l));

const instructorTabs = () => null;   // the Engines page moved to the head admin (/engines/)

async function instructorScreen(tab = "classes") {
  const list = h("div", { class: "classgrid" });
  mount(h("section", { class: "card wide admin idash" }, instructorTabs("classes"),
    h("div", { class: "ihead" }, h("div", {}, h("h2", {}, "Your classes"), h("p", { class: "muted" }, "Make a class, give its code to your students, and watch them play.")),
      h("button", { class: "primary", onclick: () => newClassForm(list) }, "+ New class")), list));
  try {
    const r = await api("/api/v1/instructor/classes");
    list.replaceChildren(...r.classes.map(classCard), ...(r.classes.length ? [] : [h("p", { class: "muted" }, "No classes yet. Press “New class” to make one.")]));
  } catch (e) { list.replaceChildren(h("div", { class: "err" }, e.message)); }
}

function classCard(c) {
  return h("article", { class: "classcard" + (c.active ? "" : " closed") },
    h("div", { class: "cc-top" }, h("h3", {}, c.name), h("span", { class: "badge-pill " + (c.active ? "on" : "off") }, c.active ? "Open" : "Closed")),
    h("div", { class: "codechip", title: "The class code" }, h("small", {}, "Class code"), h("code", {}, c.code),
      h("button", { class: "mini", "aria-label": "Copy the class code", onclick: () => copyText(c.code, "Class code copied") }, "Copy")),
    h("div", { class: "cc-stats" }, tile(c.students, "students"), tile(c.started, "started"), tile(c.completed, "finished")),
    h("button", { onclick: () => classScreen(c.id) }, "Open class"));
}

function newClassForm(list) {
  if (list.querySelector(".newclass")) return;
  const name = h("input", { type: "text", maxlength: "60", placeholder: "For example: Section A, Spring", "aria-label": "Class name" });
  const code = h("input", { type: "text", maxlength: "20", placeholder: "Leave empty to generate one", "aria-label": "Class code (optional)", autocapitalize: "characters" });
  const err = h("div", { class: "err", role: "alert" });
  const form = h("form", { class: "classcard newclass", onsubmit: async (e) => {
    e.preventDefault(); err.textContent = "";
    if (!name.value.trim()) { err.textContent = "Give the class a name."; return; }
    try { const c = await api("/api/v1/instructor/classes", "POST", { name: name.value.trim(), code: code.value.trim() || undefined }); toast("good", "Class created: " + c.code); classScreen(c.id); }
    catch (x) { err.textContent = x.message; }
  } },
    h("h3", {}, "New class"), h("label", {}, "Class name"), name,
    h("label", {}, "Class code ", h("span", { class: "muted" }, "(4 to 20 letters, digits or dashes; students type it, not case sensitive)")), code, err,
    h("div", { class: "row" }, h("button", { class: "primary", type: "submit" }, "Create class"), h("button", { type: "button", onclick: () => form.remove() }, "Cancel")));
  list.prepend(form);
  name.focus();
}

async function classScreen(id) {
  const body = h("div", {});
  mount(h("section", { class: "card wide admin idash" }, instructorTabs("classes"), h("button", { class: "link", onclick: () => instructorScreen() }, "← All classes"), body));
  const draw = async () => {
    let c;
    try { c = await api(`/api/v1/instructor/classes/${id}`); } catch (e) { body.replaceChildren(h("div", { class: "err" }, e.message)); return; }
    const act = async (patch, ok) => { try { await api(`/api/v1/instructor/classes/${id}`, "PATCH", patch); if (ok) toast("good", ok); draw(); } catch (e) { toast("bad", e.message); } };
    body.replaceChildren(
      h("div", { class: "ihead" }, h("div", {}, h("h2", {}, c.name), h("p", { class: "muted" }, c.active ? "Open: students can join with the code." : "Closed: nobody new can join with the code. Current students stay.")),
        h("div", { class: "row" }, h("button", { onclick: () => { const n = prompt("New class name", c.name); if (n && n.trim()) act({ name: n.trim() }, "Renamed"); } }, "Rename"),
          h("button", { onclick: () => act({ active: !c.active }, c.active ? "Class closed" : "Class opened") }, c.active ? "Close the class" : "Open the class"))),
      h("section", { class: "joinbox" },
        h("div", { class: "codebig" }, h("small", {}, "Class code"), h("code", {}, c.code)),
        h("div", { class: "joinhow" }, h("b", {}, "How students join"),
          h("p", {}, "Give them this code. In the game they press “Class” and type it once, or they type it when they register. After that they are in your class automatically, and the game never asks again."),
          h("div", { class: "row" }, h("button", { class: "primary", onclick: () => copyText(c.code, "Class code copied") }, "Copy code"),
            h("button", { onclick: () => { const n = prompt("Type your own class code (4 to 20 letters, digits or dashes)", c.code); if (n && n.trim()) act({ code: n.trim() }, "Code changed"); } }, "Change code"),
            h("button", { onclick: () => { if (confirm("Make a new code? The old one stops working for new students. Students already in the class stay.")) act({ regenerate: true }, "New code made"); } }, "Generate new code")))),
      h("div", { class: "istats" }, tile(c.students, "students"), tile(c.started, "started playing"), tile(c.completed, "finished a project"), tile(c.avg_process == null ? "–" : c.avg_process, "average process score")),
      h("div", { class: "ihead" }, h("h3", {}, "Students"), c.students ? h("a", { class: "button-link", href: `/api/v1/instructor/classes/${id}/export.csv`, download: `class-${c.code}.csv` }, "Download progress (CSV)") : null),
      c.roster.length ? h("div", { class: "tablewrap" }, h("table", { class: "roster" },
        h("thead", {}, h("tr", {}, ["Student", "Progress", "Sprint", "Projects won", "Process score", "Rating", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, c.roster.map((r) => h("tr", {}, h("td", {}, r.name, r.locked ? h("span", { class: "badge-pill st-locked", title: "Locked by the head admin: this student cannot log in" }, "Locked") : null),
          h("td", {}, h("span", { class: "badge-pill st-" + String(r.status).replace(/\W+/g, "-") }, nice(r.status))),
          h("td", {}, r.sprint ? "Sprint " + r.sprint : "–"), h("td", {}, String(r.wins)), h("td", {}, r.process_score == null ? "–" : r.process_score), h("td", {}, r.rating == null ? "–" : r.rating),
          h("td", { class: "ractions" }, r.last_run_id ? h("button", { class: "mini", onclick: () => transcript(r.last_run_id, id) }, "Transcript") : null,
            h("button", { class: "mini danger", onclick: async () => { if (!confirm(`Remove ${r.name} from this class? Their account and progress stay; they can join again with the code.`)) return; try { await api(`/api/v1/instructor/classes/${id}/students/${r.id}`, "DELETE"); toast("good", "Removed"); draw(); } catch (e) { toast("bad", e.message); } } }, "Remove")))))))
        : h("div", { class: "emptyroster" }, h("b", {}, "Nobody has joined yet."), h("p", { class: "muted" }, "Share the code above. Students appear here the moment they join.")));
  };
  draw();
}

async function transcript(id, classId) {
  const t = await api(`/api/v1/instructor/runs/${id}/transcript`);
  mount(h("section", { class: "card wide admin idash" }, h("button", { class: "link", onclick: () => (classId ? classScreen(classId) : instructorScreen()) }, "← Back to the class"), h("h2", {}, "Transcript: " + t.student),
    h("h3", {}, "Dialogue"), t.lines.map((l) => h("div", { class: "msg" }, h("b", {}, l.speaker + " [" + l.source + ", " + l.latency_ms + " ms]: "), l.text)),
    h("h3", {}, "Events"), h("pre", { class: "code" }, t.events.map((e) => JSON.stringify(e)).join("\n"))));
}

// ------------------------------------------------------------ student: join a class once, it stays on the account
function classScreen_student() {
  const code = h("input", { type: "text", maxlength: "24", placeholder: "Class code", autocomplete: "off", autocapitalize: "characters", "aria-label": "Class code" });
  const err = h("div", { class: "err", role: "alert" });
  const inClass = me.class_name;
  const join = async (e) => {
    e.preventDefault(); err.textContent = "";
    if (!code.value.trim()) { err.textContent = "Type the class code from your instructor."; return; }
    try { const r = await api("/api/v1/me/class", "POST", { code: code.value.trim() }); me.class_name = r.class.name; toast("good", "You joined " + r.class.name); start(); }
    catch (x) { err.textContent = x.message; }
  };
  mount(h("section", { class: "card narrow" }, h("button", { class: "link", onclick: start }, "← Back to the game"), h("h2", {}, "Your class"),
    inClass ? h("div", { class: "joined" }, h("p", {}, "You are in ", h("b", {}, inClass), ". Your instructor can see your progress. You will not be asked for the code again."),
        h("button", { onclick: async () => { if (!confirm("Leave this class? Your instructor will stop seeing your progress.")) return; await api("/api/v1/me/class", "DELETE"); me.class_name = null; classScreen_student(); } }, "Leave class"))
      : h("form", { onsubmit: join }, h("p", { class: "muted" }, "Playing in a class is optional. If your instructor gave you a class code, type it once: you stay in the class automatically."), code, err,
        h("div", { class: "row" }, h("button", { class: "primary", type: "submit" }, "Join class"), h("button", { type: "button", onclick: start }, "Not now")))));
  code.focus();
}

// Boot: a valid session cookie means the player is still signed in after a refresh.
(async () => {
  const link = /^#(verify|reset)=([\w-]+)$/.exec(location.hash);
  if (link) return linkScreen(link[1], link[2]);
  try {
    await api("/api/v1/me");
    if (!csrf) saveCsrf((await api("/api/v1/auth/csrf")).csrf);
    await start();
  } catch (_) { authScreen(); }
})();
