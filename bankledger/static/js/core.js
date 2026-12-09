// BankLedger frontend core: API client, local state, formatting, toasts and dialogs.

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ------------------------------------------------------------------ API
export async function api(method, url, body, { raw = false } = {}) {
  const opt = { method, headers: {} };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  let res;
  try { res = await fetch(url, opt); }
  catch (e) { throw new Error("BankLedger isn't responding. Start it again from the desktop shortcut."); }
  if (raw && res.ok) return res;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.detail || `Something went wrong (${res.status}).`);
  return data;
}

// ------------------------------------------------------------------ state
export const S = { txns: [], byId: new Map(), cats: [], rules: [], settings: {}, imports: [], undo: null, loaded: false };
const listeners = new Set();
export const onChange = fn => listeners.add(fn);
export const emit = () => listeners.forEach(fn => fn());

export async function load() {
  const d = await api("GET", "/api/state");
  S.txns = d.txns; S.byId = new Map(d.txns.map(t => [t.id, t]));
  S.cats = d.categories; S.rules = d.rules; S.settings = d.settings; S.imports = d.imports; S.undo = d.undo; S.loaded = true;
  emit();
}

// Merge a mutation response (changed rows) into local state.
export function merge(resp) {
  for (const t of resp.txns || []) {
    const old = S.byId.get(t.id);
    if (old) Object.assign(old, t); else { S.txns.push(t); S.byId.set(t.id, t); }
  }
  if ("undo" in resp) S.undo = resp.undo;
  emit();
  return resp.result;
}

export async function mutate(method, url, body) { return merge(await api(method, url, body)); }

export async function undo() {
  const r = await api("POST", "/api/undo");
  if (!r.undone) { toast("Nothing to undo"); return; }
  await load();
  toast(`Undone: ${esc(r.undone)}`);
}

// ------------------------------------------------------------------ helpers
export const catById = id => S.cats.find(c => c.id === id);
export const catName = id => (catById(id) || {}).name || "";
export const catByKey = k => S.cats.find(c => c.key && c.key === k.toUpperCase());
export const NATURES = ["Regular", "Exceptional"];
export const TYPE_LABEL = { expense: "Expenses", investment: "Investments", income: "Income", transfer: "Transfers" };

export function inr(n, { symbol = true, decimals = true } = {}) {
  if (n == null || n === "" || isNaN(n)) return "";
  const neg = n < 0; n = Math.abs(+n);
  let [i, d] = n.toFixed(2).split(".");
  const last3 = i.slice(-3), rest = i.slice(0, -3);
  i = (rest ? rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," : "") + last3;
  return (neg ? "−" : "") + (symbol ? "₹" : "") + i + (decimals ? "." + d : "");
}
export const dmy = iso => iso ? `${iso.slice(8, 10)}-${iso.slice(5, 7)}-${iso.slice(0, 4)}` : "";
export const dm = iso => iso ? `${iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]}` : "";
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const monthLabel = ym => ym ? `${MONTHS[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}` : "";

export function catCounts() {
  const m = new Map();
  for (const t of S.txns) if (t.category_id) m.set(t.category_id, (m.get(t.category_id) || 0) + 1);
  return m;
}

export function stats(list = S.txns) {
  const live = list.filter(t => !t.excluded);
  const c = s => live.filter(t => t.status === s).length;
  const reviewed = c("reviewed");
  return {
    total: live.length, pending: c("pending"), auto: c("auto"), reviewed,
    pct: live.length ? Math.floor(reviewed / live.length * 100) : 0,
    flagged: live.filter(t => t.flags.length).length,
    excluded: list.length - live.length,
    toExport: live.filter(t => t.status === "reviewed" && !t.exported_at).length,
  };
}

export const similar = t => S.txns.filter(x => x.id !== t.id && x.payee === t.payee && !x.excluded);

export function prevInStatement(t) {
  const same = S.txns.filter(x => x.import_id === t.import_id && x.seq < t.seq).sort((a, b) => b.seq - a.seq);
  return same[0];
}

export function flagInfo(t) {
  return t.flags.map(f => {
    if (f === "duplicate") {
      const twin = S.txns.find(x => x.id !== t.id && x.date === t.date && x.debit === t.debit && x.credit === t.credit && x.payee === t.payee && x.account === t.account);
      return { f, title: "Possible duplicate", text: twin ? `Same date, amount, payee and reference as the transaction on ${dmy(twin.date)} (${twin.narration.slice(0, 40)}…). Exclude it if it was counted twice.` : "Same date, amount and payee as another transaction." };
    }
    const p = prevInStatement(t);
    const imp = S.imports.find(i => i.id === t.import_id);
    const prev = p ? p.balance : imp ? imp.opening : null;
    const exp = prev != null ? +(prev - t.debit + t.credit).toFixed(2) : null;
    return { f, title: "Balance doesn't reconcile", text: exp != null
      ? `Previous balance ${inr(prev)} − ${inr(t.debit)} + ${inr(t.credit)} should give ${inr(exp)}, but the statement shows ${inr(t.balance)} (difference ${inr(+(t.balance - exp).toFixed(2))}). Check the amounts for this row or the one before it.`
      : "The running balance doesn't match the amounts. Check this row." };
  });
}

export function suggestion(t) {
  const src = { rule: "your saved rule", keyword: "your keyword rule", dictionary: "built-in merchant list", you: "you" };
  if (t.status === "reviewed") return { kind: "done", text: catName(t.category_id) };
  if (t.category_id) return { kind: "auto", text: catName(t.category_id), why: `from ${src[t.source] || "rules"}` };
  const n = similar(t).filter(x => x.status !== "reviewed").length;
  return { kind: "none", text: n ? `${n + 1} transactions from this payee` : "New payee" };
}

export function catGroups() {
  return ["expense", "investment", "income", "transfer"].map(type => ({ type, label: TYPE_LABEL[type], cats: S.cats.filter(c => c.type === type) })).filter(g => g.cats.length);
}

// ------------------------------------------------------------------ toast
export function toast(msg, { undo: canUndo = false, error = false, ms = error ? 7000 : 4500 } = {}) {
  let host = $("#toasts");
  const el = document.createElement("div");
  el.className = "toast" + (error ? " err" : "");
  el.setAttribute("role", error ? "alert" : "status");
  el.innerHTML = `<span>${msg}</span>` + (canUndo ? `<button type="button" class="toast-undo">Undo <kbd>Ctrl Z</kbd></button>` : "");
  host.appendChild(el);
  while (host.children.length > 3) host.firstElementChild.remove();
  const kill = () => { el.classList.add("out"); setTimeout(() => el.remove(), 220); };
  if (canUndo) el.querySelector("button").onclick = () => { kill(); undo().catch(e => toast(esc(e.message), { error: true })); };
  setTimeout(kill, ms);
}
export const fail = e => toast(esc(e.message || e), { error: true });

// ------------------------------------------------------------------ modal
export function modal(html, { onOpen } = {}) {
  const host = $("#modal");
  host.innerHTML = `<div class="scrim" role="dialog" aria-modal="true">${html}</div>`;
  const prevFocus = document.activeElement;
  const close = () => { host.innerHTML = ""; if (prevFocus && prevFocus.focus) prevFocus.focus(); };
  host.querySelector(".scrim").addEventListener("mousedown", e => { if (e.target.classList.contains("scrim")) close(); });
  const first = host.querySelector("[autofocus], input, select, textarea, button.ink, button");
  if (first) first.focus();
  onOpen && onOpen(host, close);
  return close;
}
export const modalOpen = () => !!$("#modal").innerHTML;

export function confirmDialog({ title, text, yes, no = "Cancel", danger = false }) {
  return new Promise(res => {
    const close = modal(`<div class="modal"><h3>${title}</h3><p>${text}</p><div class="a"><button class="btn" data-no>${no}</button><button class="btn ${danger ? "danger" : "ink"}" data-yes>${yes}</button></div></div>`);
    $("#modal [data-yes]").focus();
    $("#modal [data-yes]").onclick = () => { close(); res(true); };
    $("#modal [data-no]").onclick = () => { close(); res(false); };
  });
}

export function promptDialog({ title, text = "", label, value = "", ok = "Save", type = "text" }) {
  return new Promise(res => {
    const close = modal(`<form class="modal"><h3>${title}</h3>${text ? `<p>${text}</p>` : ""}<div class="f"><label for="pd">${label}</label><input class="inp" id="pd" type="${type}" value="${esc(value)}" autocomplete="off" autofocus></div><div class="a"><button type="button" class="btn" data-no>Cancel</button><button class="btn ink">${ok}</button></div></form>`);
    const f = $("#modal form");
    $("#pd").select();
    f.onsubmit = e => { e.preventDefault(); const v = $("#pd").value; close(); res(v); };
    $("#modal [data-no]").onclick = () => { close(); res(null); };
  });
}

export const typing = e => { const el = e.target; return el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable); };

export function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch (e) {
    const ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select(); const ok = document.execCommand("copy"); ta.remove(); return ok;
  }
}
