// Head admin: make 6-digit instructor codes and email invite links. The admin key is kept for this tab only.
const root = document.getElementById("root");
let key = "";
try { key = sessionStorage.getItem("adminKey") || ""; } catch (_) { /* private window: the key is just asked again */ }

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
  const opt = { method, headers: { "Content-Type": "application/json", "X-Admin-Key": key } };
  if (body !== undefined) opt.body = JSON.stringify(body);
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(r.status === 429 ? "Too many tries: wait a minute." : data.detail || data.code || r.statusText), { status: r.status });
  return data;
}

const when = (t) => new Date(t * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
const forget = () => { key = ""; try { sessionStorage.removeItem("adminKey"); } catch (_) { /* fine */ } };

function login(note = "") {
  const input = h("input", { type: "password", id: "akey", autocomplete: "off" }), err = h("div", { class: "err", role: "alert" }, note);
  const go = async (e) => {
    e.preventDefault();
    key = input.value;
    try { await api("/api/v1/admin/invites"); } catch (x) { err.textContent = x.message; return; }
    try { sessionStorage.setItem("adminKey", key); } catch (_) { /* fine */ }
    dash();
  };
  root.replaceChildren(h("section", { class: "card narrow" }, h("h2", {}, "Head admin"), h("p", { class: "muted" }, "Make instructor codes and send invitations."),
    h("form", { onsubmit: go }, h("label", { for: "akey" }, "Admin key"), input, err, h("div", { class: "row" }, h("button", { class: "primary", type: "submit" }, "Open")))));
  input.focus();
}

async function dash() {
  let mode = "code";
  const out = h("div", {}), list = h("div", {}), stats = h("div", { class: "a-stats" }), err = h("div", { class: "err", role: "alert" });
  const email = h("input", { type: "email", id: "iemail", placeholder: "teacher@school.edu", autocomplete: "off" });
  const days = h("select", { id: "idays" }, [1, 3, 7, 14, 30].map((d) => h("option", { value: d, selected: d === 7 }, `${d} day${d > 1 ? "s" : ""}`)));
  const go = h("button", { class: "primary", type: "submit" }, "Generate code");
  const emailField = h("label", { class: "a-field grow", for: "iemail", hidden: true }, h("span", {}, "Instructor's email"), email);
  const seg = ["code", "email"].map((m) => h("button", { type: "button", role: "tab", class: "a-seg", onclick: () => pick(m) }, m === "code" ? "6-digit code" : "Email invitation"));
  const pick = (m) => {
    mode = m;
    emailField.hidden = m === "code";
    go.textContent = m === "code" ? "Generate code" : "Send invitation";
    seg.forEach((b, i) => { const on = (i === 0) === (m === "code"); b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); });
  };
  const fail = (x) => { if (x.status === 401) { forget(); login("Signed out: enter the key again."); } else err.textContent = x.message; };

  const show = (r) => {
    const copy = h("button", { type: "button", class: "a-ghost", onclick: () => navigator.clipboard?.writeText(r.code).then(() => { copy.textContent = "Copied"; }) }, "Copy code");
    out.replaceChildren(h("div", { class: "a-result" },
      h("div", {}, h("div", { class: "a-eyebrow" }, r.mailed ? `Invitation sent to ${r.email}` : "New instructor code"),
        h("div", { class: "a-digits", "aria-label": "code " + r.code.split("").join(" ") }, r.code.split("").map((d) => h("span", {}, d))),
        h("div", { class: "a-note" }, `Works once. Valid until ${when(r.expires_at)}.${r.email ? " Only for that address." : " Anyone with the code can use it."}`)),
      copy));
  };
  const submit = async (e) => {
    e.preventDefault();
    err.textContent = "";
    if (mode === "email" && !email.value.trim()) { err.textContent = "Type the instructor's email."; return; }
    try {
      show(await api("/api/v1/admin/invites", "POST", { email: mode === "email" ? email.value.trim() : null, days: Number(days.value) }));
      if (mode === "email") email.value = "";
      refresh();
    } catch (x) { fail(x); }
  };
  const refresh = async () => {
    try {
      const { invites } = await api("/api/v1/admin/invites");
      const n = (s) => invites.filter((i) => i.status === s).length;
      stats.replaceChildren(...[["Open", "open"], ["Used", "used"], ["Expired", "expired"]].map(([l, c]) => h("div", { class: "a-stat" }, h("span", { class: "a-num st-" + c }, n(c)), h("span", {}, l))));
      list.replaceChildren(invites.length ? h("table", { class: "a-table" }, h("thead", {}, h("tr", {}, ["Sent to", "Status", "Created", "Expires", ""].map((c) => h("th", {}, c)))),
        h("tbody", {}, invites.map((i) => h("tr", {}, h("td", { class: "mail" }, i.email || h("span", { class: "dim" }, "Code only")), h("td", {}, h("span", { class: "a-badge st-" + i.status }, i.status)), h("td", {}, when(i.created_at)),
          h("td", {}, i.status === "used" ? "Used " + when(i.used_at) : when(i.expires_at)),
          h("td", { class: "end" }, h("button", { class: "a-ghost small", onclick: async () => { await api(`/api/v1/admin/invites/${i.id}`, "DELETE").catch(fail); refresh(); } }, i.status === "open" ? "Cancel" : "Remove")))))) : h("p", { class: "dim" }, "No invitations yet."));
    } catch (x) { fail(x); }
  };

  // accounts: lock (signs the person out and blocks login; the instructor sees "Locked" next to the student), unlock, delete
  const people = h("div", {}), find = h("input", { type: "search", placeholder: "Search name or email", "aria-label": "Search accounts" });
  let all = [];
  const paint = () => {
    const q = find.value.trim().toLowerCase(), rows = all.filter((a) => !q || (a.name + " " + a.email + " " + a.role).toLowerCase().includes(q));
    people.replaceChildren(rows.length ? h("table", { class: "a-table" }, h("thead", {}, h("tr", {}, ["Name", "Email", "Role", "Status", "Last login", ""].map((c) => h("th", {}, c)))),
      h("tbody", {}, rows.map((a) => h("tr", {}, h("td", {}, a.name), h("td", { class: "mail" }, a.email), h("td", {}, a.role),
        h("td", {}, h("span", { class: "a-badge " + (a.locked ? "st-expired" : "st-open") }, a.locked ? "Locked" : "Active")), h("td", {}, a.last_login_at ? when(a.last_login_at) : "never"),
        h("td", { class: "end" },
          h("button", { class: "a-ghost small", onclick: async () => { await api(`/api/v1/admin/accounts/${a.id}/lock`, "POST", { locked: !a.locked }).catch(fail); loadPeople(); } }, a.locked ? "Unlock" : "Lock"),
          h("button", { class: "a-ghost small", onclick: async () => { if (!confirm(`Delete ${a.name} (${a.email})? Their name, email, password and chat text are erased. This cannot be undone.`)) return; await api(`/api/v1/admin/accounts/${a.id}`, "DELETE").catch(fail); loadPeople(); } }, "Delete")))))) : h("p", { class: "dim" }, "No accounts match."));
  };
  const loadPeople = async () => { try { all = (await api("/api/v1/admin/accounts")).accounts; paint(); } catch (x) { fail(x); } };
  find.addEventListener("input", paint);

  root.replaceChildren(h("div", { class: "admin2" },
    h("header", { class: "a-head" }, h("div", {}, h("h2", {}, "Instructor invitations"), h("p", {}, "Codes are 6 digits from the game's own random source. Each works once and is stored only as a keyed hash.")),
      h("div", { class: "row" }, h("a", { class: "button-link", href: "/sim/" }, "Simulation lab"), h("a", { class: "button-link", href: "/engines/" }, "Engines"), h("button", { class: "a-ghost", onclick: () => { forget(); login(); } }, "Lock"))),
    stats,
    h("section", { class: "a-panel" }, h("div", { class: "a-tabs", role: "tablist" }, seg),
      h("form", { class: "a-form", onsubmit: submit }, emailField, h("label", { class: "a-field", for: "idays" }, h("span", {}, "Valid for"), days), go), err, out),
    h("section", { class: "a-panel flush" }, h("h3", {}, "All invitations"), list),
    h("section", { class: "a-panel flush" }, h("h3", {}, "Accounts"), h("p", { class: "a-note" }, "Lock signs the person out and stops them logging in; their instructor sees \"Locked\" next to the student. Delete erases the account."), find, people)));
  pick("code");
  refresh();
  loadPeople();
}

key ? dash() : login();
