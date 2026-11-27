// The simulation lab: part of the head admin (staff server only). It opens with the admin key typed on /admin/, and only talks to /api/v1/sim/*, which holds no player data.
import { simulationTab } from "/sim.js";

const root = document.getElementById("root");
const toasts = document.getElementById("toasts");
let key = "";
try { key = sessionStorage.getItem("adminKey") || ""; } catch (_) { /* private window */ }
if (!key) location.replace("/admin/");   // no key yet: sign in on the admin page first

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
  const opt = { method, headers: { "Content-Type": "application/json", "X-Admin-Key": key }, credentials: "same-origin" };
  if (body !== undefined) opt.body = JSON.stringify(body);
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (r.status === 401) { try { sessionStorage.removeItem("adminKey"); } catch (_) { /* fine */ } location.replace("/admin/"); }
  if (!r.ok) throw Object.assign(new Error(r.status === 429 ? "Too many requests: wait a minute and try again." : data.detail || data.code || r.statusText), { status: r.status });
  return data;
}

function toast(kind, msg) {
  if (kind === "info") return;
  const t = h("div", { class: "toast " + kind, role: "alert" }, h("span", {}, msg));
  toasts.append(t);
  setTimeout(() => t.remove(), 5000);
}

root.replaceChildren(h("section", { class: "card wide admin" },
  h("h2", {}, "Simulation lab"),
  h("p", { class: "muted" }, "Model how many students the platform can serve at once: try the launch-day load, change the resources, and compare the options. Nothing here touches the game or any student."),
  simulationTab({ h, api, toast })));
