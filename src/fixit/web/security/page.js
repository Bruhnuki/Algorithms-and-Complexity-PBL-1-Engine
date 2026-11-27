// The security monitor. Every number, row and result on this page comes from the running server: /api/v1/security/*.
const root = document.getElementById("root");

const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) if (kid != null) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
};

async function api(path, method = "GET", body) {
  const opt = { method, headers: { "Content-Type": "application/json" }, credentials: "same-origin" };
  if (body !== undefined) opt.body = JSON.stringify(body);
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(r.status === 429 ? "Too many requests: wait a moment." : data.detail || data.code || r.statusText);
  return data;
}

let tab = "overview";
let timers = [];
const stop = () => { timers.forEach(clearInterval); timers = []; };
const every = (ms, fn) => { fn(); timers.push(setInterval(fn, ms)); };
const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour12: false });
const err = (box) => (e) => box.replaceChildren(h("div", { class: "err" }, e.message));

const TABS = [["overview", "Overview"], ["log", "Live activity"], ["stream", "Live encryption"], ["db", "Database"], ["lab", "Encryption lab"]];
function shell(body) {
  root.replaceChildren(h("section", { class: "card wide sec" },
    h("div", { class: "sec-head" }, h("div", {}, h("h2", {}, "Security monitor"), h("p", { class: "muted" }, "Real data from this running server: nothing here is made up or replayed.")),
      h("span", { class: "livepill" }, h("i", {}), "Live")),
    h("div", { class: "admintabs", role: "tablist" }, TABS.map(([id, label]) => h("button", { role: "tab", class: tab === id ? "on" : "", "aria-selected": String(tab === id), onclick: () => go(id) }, label))),
    body));
}
function go(id) { tab = id; stop(); ({ overview, log, stream, db, lab })[id](); }

// ---------------------------------------------------------------- overview
function overview() {
  const box = h("div", {});
  shell(box);
  const draw = async () => {
    let o;
    try { o = await api("/api/v1/security/overview"); } catch (e) { return err(box)(e); }
    const c = o.checks, cfg = o.config;
    const check = (label, n, why) => h("div", { class: "chk " + (n === 0 ? "good" : "bad") }, h("b", {}, n === 0 ? "✓" : "✗"), h("div", {}, h("span", {}, label), h("small", {}, why)), h("code", {}, String(n)));
    const LABEL = { memory_kib: "Memory", hsts: "HSTS", csp: "Content policy", csrf: "CSRF", salt_bytes: "Salt", hash_bytes: "Hash length", idle_seconds: "Idle timeout", absolute_seconds: "Maximum session",
      valid_seconds: "Code valid for", resend_wait_seconds: "Resend wait", max_wrong_tries: "Wrong tries allowed", mail_configured: "Email sending", public_mode: "Public mode", pii_fields: "Encrypted fields" };
    const dur = (n) => (n >= 3600 ? `${n / 3600} h` : n >= 60 ? `${n / 60} min` : `${n} s`);
    const val = (k, v) => v === true ? "On" : v === false ? "Off" : k === "memory_kib" ? `${(v / 1024).toFixed(0)} MiB` : /_seconds$/.test(k) ? dur(Number(v)) : /_bytes$/.test(k) ? `${v} bytes` : k === "digits" ? `${v} digits` : String(v).replace(/,/g, ", ");
    const lab = (k) => LABEL[k] || (k.charAt(0).toUpperCase() + k.slice(1).replace(/_/g, " "));
    const kv = (title, obj) => h("div", { class: "cfg" }, h("h4", {}, title), h("dl", {}, Object.entries(obj).map(([k, v]) => h("div", { class: "row2" }, h("dt", {}, lab(k)), h("dd", { class: v === true ? "on" : v === false ? "off" : "" }, val(k, v))))));
    box.replaceChildren(
      h("div", { class: "istats" },
        ...[["accounts", o.database.accounts], ["active sessions", o.database.active_sessions], ["sign-ups waiting for a code", o.database.pending_registrations], ["events logged", o.database.events_total], ["random pool samples", cfg.randomness.samples]]
          .map(([l, n]) => h("div", { class: "itile" }, h("b", {}, String(n)), h("small", {}, l)))),
      h("h3", {}, "What the database holds right now"), h("p", { class: "muted" }, `Counted from the real tables across ${c.accounts} account(s). Zero means nothing sensitive is stored in the clear.`),
      h("div", { class: "chks" },
        check("Emails stored as plain text", c.emails_in_plain_text, "Emails are sealed with AES (Fernet)."),
        check("Names stored as plain text", c.names_in_plain_text, "Display names are sealed the same way."),
        check("Passwords that are not Argon2id hashes", c.passwords_not_argon2id, "Passwords are hashed, never stored or encrypted."),
        check("Authenticator secrets in plain text", c.authenticator_secrets_in_plain_text, "Encrypted with a key kept outside the database."),
        check("Accounts without a lookup key", c.accounts_without_lookup_key, "Login finds the account through a keyed hash of the email.")),
      h("h3", {}, "How it is configured"),
      h("div", { class: "cfggrid" }, kv("Password hashing", cfg.password_hash), kv("Personal data", cfg.personal_data), kv("Sessions", cfg.sessions), kv("Email OTP at registration", cfg.email_otp), kv("Transport", cfg.transport),
        kv("Randomness", { source: cfg.randomness.source, samples: cfg.randomness.samples, requests: cfg.randomness.requests })),
      h("h3", {}, "Last 24 hours"),
      Object.keys(o.last_24h).length ? h("div", { class: "kinds" }, Object.entries(o.last_24h).sort((a, b) => b[1] - a[1]).map(([k, n]) => h("span", { class: "kindchip" }, k.replace(/_/g, " "), h("b", {}, String(n))))) : h("p", { class: "muted" }, "No activity yet."));
  };
  every(4000, draw);
}

// ---------------------------------------------------------------- live log
function log() {
  const list = h("div", { class: "logbox", role: "log", "aria-live": "off" });
  const counts = h("div", { class: "kinds" });
  let last = 0, filter = "all", all = [];
  const chip = (id, label) => h("button", { class: "mini" + (filter === id ? " on" : ""), onclick: () => { filter = id; draw(true); } }, label);
  const filters = h("div", { class: "logbar" });
  const paintFilters = () => filters.replaceChildren(...[["all", "All"], ["ok", "Success"], ["info", "Info"], ["warn", "Warnings"], ["bad", "Failures"]].map(([i, l]) => chip(i, l)));
  const row = (e) => h("div", { class: "logrow sev-" + e.severity },
    h("time", {}, clock(e.at)), h("span", { class: "sevdot" }), h("b", {}, e.kind.replace(/_/g, " ")), h("span", { class: "who" }, e.user || "no account"), h("span", { class: "src" }, "from " + (e.source || "?")), h("em", {}, e.detail || ""));
  const draw = (rebuild) => {
    paintFilters();
    const shown = all.filter((e) => filter === "all" || e.severity === filter);
    if (rebuild || !list.children.length) list.replaceChildren(...shown.slice(-200).reverse().map(row));
    if (!shown.length) list.replaceChildren(h("p", { class: "muted" }, "Nothing here yet. Register or log in to the game and it appears within two seconds."));
  };
  shell(h("div", {}, h("p", { class: "muted" }, "Registrations, logins, failures, email codes and the encryption work done for each, in the order they happened. Updates every 2 seconds."), filters, counts, list));
  every(2000, async () => {
    try {
      const r = await api(`/api/v1/security/events?since=${last}&limit=100`);
      if (r.events.length) {
        last = r.events[r.events.length - 1].id;
        all = all.concat(r.events).slice(-600);
        draw(true);
      } else if (!all.length) draw(true);
      const o = await api("/api/v1/security/overview");
      counts.replaceChildren(h("span", { class: "muted" }, "Last 24 hours: "), ...Object.entries(o.last_24h).sort((a, b) => b[1] - a[1]).map(([k, n]) => h("span", { class: "kindchip" }, k.replace(/_/g, " "), h("b", {}, String(n)))));
    } catch (e) { list.replaceChildren(h("div", { class: "err" }, e.message)); }
  });
}

// ---------------------------------------------------------------- live encryption
function stream() {
  const lines = h("div", { class: "streambox", role: "log", "aria-live": "off" });
  const big = h("div", { class: "bigstream" });
  const stats = h("div", { class: "istats" });
  const typed = h("input", { type: "text", maxlength: "120", placeholder: "Type here: every keystroke is encrypted for real", "aria-label": "Text to encrypt live", autocomplete: "off" });
  const typedOut = h("div", { class: "labout" });
  let n = 0, paused = false, total = 0, lastIv = "";
  const short = (s, k = 40) => (s.length > k ? s.slice(0, k) + "…" : s);
  const part = (label, v, cls = "") => h("div", { class: "part " + cls }, h("small", {}, label), h("code", {}, v));
  const pause = h("button", { class: "mini", onclick: () => { paused = !paused; pause.textContent = paused ? "Resume" : "Pause"; } }, "Pause");

  every(1000, async () => {
    if (paused) return;
    try {
      const r = await api("/api/v1/security/demo/stream");
      n += 1; total += r.ms;
      big.replaceChildren(h("h3", {}, "Encryption #" + n, h("small", {}, " " + clock(r.at))),
        part("plaintext (a new value every second)", r.plaintext), part("random IV (16 bytes, new each time)", r.iv, "flash"), part("ciphertext (AES-128-CBC)", r.ciphertext, "flash"), part("HMAC-SHA256 tag", r.hmac, "flash"),
        part("token from OS random + timing jitter", r.token, "flash"), part("OS random bytes", r.os_random), part("timing jitter just measured (ns)", r.jitter));
      lines.prepend(h("div", { class: "sline" }, h("time", {}, clock(r.at)), h("b", {}, "#" + n), h("code", {}, short(r.iv, 10)), h("code", {}, short(r.ciphertext, 40)), h("span", { class: "took" }, r.ms + " ms")));
      while (lines.children.length > 14) lines.lastChild.remove();
      stats.replaceChildren(...[["encryptions this visit", n], ["average time", (total / n).toFixed(2) + " ms"], ["random pool samples", r.pool_samples], ["IV repeated?", r.iv === lastIv ? "yes (bad)" : "never"]].map(([l, v]) => h("div", { class: "itile" }, h("b", {}, String(v)), h("small", {}, l))));
      lastIv = r.iv;
    } catch (e) { lines.prepend(h("div", { class: "err" }, e.message)); }
  });

  let timer = null;
  typed.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!typed.value) { typedOut.replaceChildren(); return; }
      try {
        const r = await api("/api/v1/security/demo/encrypt", "POST", { text: typed.value });
        typedOut.replaceChildren(part("IV", r.parts.iv_random_16_bytes, "flash"), part("ciphertext", r.parts.ciphertext_aes_cbc, "flash"), part("HMAC tag", r.parts.hmac_sha256_tag, "flash"), h("p", { class: "muted" }, `${r.plaintext_bytes} bytes in, ${r.ms} ms. Add or delete one letter and the whole result changes.`));
      } catch (e) { typedOut.replaceChildren(h("p", { class: "muted" }, e.message)); }
    }, 150);
  });

  shell(h("div", {}, h("div", { class: "ihead" }, h("p", { class: "muted" }, "A real encryption on the server every second, with a fresh random IV and token each time. Nothing is stored."), pause), stats,
    h("div", { class: "streamgrid" }, h("section", { class: "labcard" }, h("h3", {}, "Now"), big),
      h("section", { class: "labcard" }, h("h3", {}, "Type and watch it change"), typed, typedOut, h("h3", {}, "Last 14 encryptions"), h("div", { class: "shead" }, h("span", {}, "time"), h("span", {}, "#"), h("span", {}, "IV"), h("span", {}, "ciphertext"), h("span", { class: "took" }, "took")), lines))));
}

// ---------------------------------------------------------------- database
const KIND_LABEL = { encrypted: "Encrypted (AES)", argon2id: "Argon2id hash", hashed: "Hashed (one-way)", plain: "PLAIN TEXT", empty: "Empty", value: "" };
const FIELD_NAME = { id: "ID", role: "Role", email: "Email", display_name: "Display name", email_hash: "Email lookup key", password_hash: "Password", totp_secret: "Authenticator secret",
  totp_recovery: "Recovery codes", email_verified_at: "Email verified", user_id: "Account", code_hash: "Email code", expires_at: "Expires", attempts: "Wrong tries", id_hash: "Session token",
  csrf_hash: "CSRF token", token_hash: "Link token", purpose: "Purpose", kind: "Event", ip_hash: "Source", detail: "Detail", created_at: "Time" };
const SHORT = { email_hash: "Lookup key", password_hash: "Password", totp_secret: "Auth app", totp_recovery: "Recovery", email_verified_at: "Verified", display_name: "Name", user_id: "Account" };
const SENSITIVE = ["email", "display_name", "password_hash", "email_hash", "totp_secret", "totp_recovery"];
const stamp = (name, v) => (/_at$/.test(name) && Number(v) > 1e9 ? new Date(Number(v) * 1000).toLocaleString() : v);

function userCard(t, r) {
  const c = r.cells;
  const sens = SENSITIVE.filter((k) => c[k]);
  return h("article", { class: "rec" },
    h("header", { class: "rec-head" }, h("b", {}, "Account #" + c.id.stored), h("span", { class: "badge-pill" }, c.role.stored), h("span", { class: "badge-pill " + (c.email_verified_at.stored ? "on" : "off") }, c.email_verified_at.stored ? "Email verified" : "Not verified")),
    h("div", { class: "rec-fields" }, sens.map((k) => h("div", { class: "field k-" + c[k].kind },
      h("div", { class: "fl" }, h("b", {}, FIELD_NAME[k]), h("small", {}, t.columns.find((x) => x.name === k).holds || "")),
      h("span", { class: "tag tag-" + c[k].kind }, KIND_LABEL[c[k].kind]),
      h("code", { class: "fv", title: "Stored value, shortened" }, c[k].stored == null ? "nothing stored" : c[k].stored), c[k].length ? h("span", { class: "len" }, c[k].length + " chars") : null))),
    r.seen_by_the_app ? h("footer", { class: "rec-seen" }, h("span", { "aria-hidden": "true" }, "🔓"), h("span", {}, "After decrypting, the app sees: ", h("b", {}, r.seen_by_the_app.email), " · ", h("b", {}, r.seen_by_the_app.display_name), h("small", {}, " (masked on this page)"))) : null);
}

function compactTable(t) {
  const users = t.table === "users";
  const cols = t.columns.filter((c) => c.name !== "id" || t.table === "auth_events" || users);
  return h("div", { class: "tablewrap" }, h("table", { class: "roster dbt compact t-" + t.table },
    h("thead", {}, h("tr", {}, cols.map((c) => h("th", { class: "c-" + c.name }, SHORT[c.name] || FIELD_NAME[c.name] || c.name)), users ? h("th", { class: "c-seen" }, "App sees") : null)),
    h("tbody", {}, t.latest.map((r) => h("tr", {}, cols.map((c) => {
      const cell = r.cells[c.name], v = cell.stored == null ? "–" : stamp(c.name, cell.stored);
      const tip = cell.kind !== "value" && cell.kind !== "empty" ? `${KIND_LABEL[cell.kind]}: ${v} (${cell.length} characters)` : String(v);
      return h("td", { class: "c-" + c.name + " k-" + cell.kind, title: tip }, cell.kind !== "value" && cell.kind !== "empty" ? h("span", { class: "dot dot-" + cell.kind }) : null, h("code", {}, c.name === "email_verified_at" ? (cell.stored ? "✓" : "–") : String(v)));
    }), users && r.seen_by_the_app ? h("td", { class: "c-seen", title: "What the app sees after decrypting (masked on this page)" }, h("code", {}, r.seen_by_the_app.email + " · " + r.seen_by_the_app.display_name)) : null)))));
}

const TABLE_INFO = { users: "Every account. Sensitive fields are shown as stored: the coloured dot says whether each is encrypted or hashed. Hover a cell for details.", email_otps: "Codes waiting to be entered. Only a keyed hash is kept, never the code.", sessions: "Signed-in sessions. Only a hash of each token is kept.",
  pending_registrations: "Sign-ups that have not entered their emailed code. They are NOT accounts yet: they appear in users only after the right code.", auth_tokens: "Password-reset links waiting to be used. Only a hash is kept.", auth_events: "The activity log, newest first: the same rows as the Live activity tab." };

function db() {
  const box = h("div", {});
  shell(box);
  const draw = async () => {
    let d;
    try { d = await api("/api/v1/security/db"); } catch (e) { return err(box)(e); }
    box.replaceChildren(h("div", { class: "legend" }, h("span", { class: "tag tag-encrypted" }, "Encrypted (AES)"), "can be decrypted only with the key", h("span", { class: "tag tag-argon2id" }, "Argon2id / hashed"), "one-way: cannot be turned back", h("span", { class: "tag tag-plain" }, "PLAIN TEXT"), "would appear here in red"),
      ...d.tables.map((t) => h("section", { class: "dbtable" },
        h("div", { class: "ihead" }, h("div", {}, h("h3", {}, t.table), h("p", { class: "muted" }, TABLE_INFO[t.table] || "")), h("span", { class: "badge-pill" }, `${t.rows} row${t.rows === 1 ? "" : "s"}`)),
        !t.latest.length ? h("p", { class: "muted emptyrows" }, "No rows right now.") : compactTable(t))),
      h("p", { class: "muted" }, d.note, " Showing the latest 8 rows of each table."));
  };
  every(5000, draw);
}

// ---------------------------------------------------------------- encryption lab
function lab() {
  const out = (id) => h("div", { class: "labout", id });
  const field = (ph, val = "") => h("input", { type: "text", placeholder: ph, value: val, maxlength: "200", autocomplete: "off" });
  const mono = (label, v) => h("div", { class: "part" }, h("small", {}, label), h("code", {}, v));
  const busy = async (btn, fn) => { btn.disabled = true; try { await fn(); } catch (e) { toast(e.message); } btn.disabled = false; };

  // 1. encrypt / decrypt
  const plain = field("Type anything", "my secret message"), token = h("textarea", { rows: "3", "aria-label": "Encrypted token", placeholder: "The encrypted token appears here" });
  const encOut = out(), decOut = out();
  const doEnc = h("button", { class: "primary", onclick: () => busy(doEnc, async () => {
    const r = await api("/api/v1/security/demo/encrypt", "POST", { text: plain.value });
    token.value = r.token; decOut.replaceChildren();
    encOut.replaceChildren(mono("algorithm", r.algorithm), mono("version", r.parts.version), mono("timestamp", String(r.parts.timestamp)), mono("random IV (16 bytes)", r.parts.iv_random_16_bytes), mono("ciphertext (AES-CBC)", r.parts.ciphertext_aes_cbc), mono("HMAC-SHA256 tag", r.parts.hmac_sha256_tag), h("p", { class: "muted" }, `Done in ${r.ms} ms. Encrypt the same text again and everything changes, because the IV is new each time.`));
  }) }, "Encrypt");
  const doDec = h("button", { onclick: () => busy(doDec, async () => { const r = await api("/api/v1/security/demo/decrypt", "POST", { token: token.value }); decOut.replaceChildren(h("div", { class: r.ok ? "okbox" : "err" }, r.ok ? ["Decrypted: ", h("b", {}, r.plaintext)] : "", h("p", {}, r.message))); }) }, "Decrypt");
  const doTamper = h("button", { onclick: () => { const t = token.value; if (t.length < 60) return; const i = Math.floor(t.length / 2); token.value = t.slice(0, i) + (t[i] === "A" ? "B" : "A") + t.slice(i + 1); decOut.replaceChildren(h("p", { class: "muted" }, "One character was changed. Press Decrypt.")); } }, "Change one character");

  // 2. hashing
  const pw = field("Try a made-up password, not a real one", "correct-horse-battery"), hashOut = out();
  const doHash = h("button", { class: "primary", onclick: () => busy(doHash, async () => {
    const a = await api("/api/v1/security/demo/hash", "POST", { password: pw.value }), b = await api("/api/v1/security/demo/hash", "POST", { password: pw.value });
    const ok = await api("/api/v1/security/demo/verify", "POST", { password: pw.value, hash: a.hash }), no = await api("/api/v1/security/demo/verify", "POST", { password: pw.value + "x", hash: a.hash });
    hashOut.replaceChildren(mono("hash #1", a.hash), mono("hash #2 (same password)", b.hash), mono("parameters", a.parameters), mono("random salt", a.salt_base64),
      h("p", {}, `Same password, two different hashes (different salts). Each took about ${a.ms} ms on purpose: guessing is slow for an attacker.`),
      h("div", { class: ok.match ? "okbox" : "err" }, `Right password checked against hash #1: ${ok.match ? "match" : "no match"}`), h("div", { class: no.match ? "err" : "okbox" }, `Wrong password (one extra letter): ${no.match ? "match" : "no match"}`),
      h("p", { class: "muted" }, "Nothing is stored or logged. A hash is one-way: there is no key that turns it back into the password."));
  }) }, "Hash it");

  // 3. randomness
  const rndOut = out();
  const doRnd = h("button", { class: "primary", onclick: () => busy(doRnd, async () => {
    const r = await api("/api/v1/security/demo/random");
    rndOut.replaceChildren(mono("1. from the operating system", r.os_random), mono("2. our timing-jitter pool (SHA3-512 state)", r.pool_digest), mono("3. request counter", String(r.counter)), mono("4. clock (ns)", String(r.time_ns)),
      mono("mixed with SHA3-512 → the token", r.result), mono("jitter measured just now (ns)", r.jitter_now), h("p", { class: "muted" }, `The pool has ${r.samples_in_pool} timing samples. Remove any one ingredient and the result is still unpredictable, because the OS bytes are always inside the hash.`));
  }) }, "Make a token now");

  shell(h("div", { class: "labgrid" },
    h("section", { class: "labcard" }, h("h3", {}, "1. Encrypt and decrypt"), h("p", { class: "muted" }, "The same Fernet code that protects emails and names, with a separate demo key so it can never read real data."), plain, doEnc, encOut,
      h("label", {}, "Encrypted token (you can edit it)"), token, h("div", { class: "row" }, doDec, doTamper), decOut),
    h("section", { class: "labcard" }, h("h3", {}, "2. Hash a password"), h("p", { class: "muted" }, "The same Argon2id settings used for every account."), pw, doHash, hashOut),
    h("section", { class: "labcard" }, h("h3", {}, "3. Where tokens come from"), h("p", { class: "muted" }, "Session, CSRF and email codes use the OS secure random source mixed with timing jitter measured on this PC."), doRnd, rndOut)));
}

const toasts = document.getElementById("toasts");
function toast(msg) { const t = h("div", { class: "toast bad", role: "alert" }, h("span", {}, msg)); toasts.append(t); setTimeout(() => t.remove(), 4500); }

go("overview");
