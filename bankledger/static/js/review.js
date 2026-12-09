// Review: ledger table + category palette. Keyboard-first, bulk-friendly, every action undoable.
import { $, S, api, esc, inr, dmy, dm, mutate, load, stats, similar, flagInfo, suggestion, catName, catByKey, catGroups,
         NATURES, toast, fail, modal, promptDialog, typing, modalOpen, monthLabel } from "./core.js";
import { cheer } from "./vibes.js";

const V = { tab: "todo", cur: null, sel: new Set(), similar: true, find: "", q: "", account: "", month: "", limit: 250, anchor: null,
  mode: localStorage.getItem("bl.reviewMode") === "card" ? "card" : "table", hist: [], pin: null };
const TABS = [["todo", "To do"], ["pending", "Uncategorised"], ["auto", "Suggested"], ["flagged", "Flagged"], ["reviewed", "Reviewed"], ["excluded", "Excluded"], ["all", "All"]];
const byOrder = (a, b) => a.date.localeCompare(b.date) || a.account.localeCompare(b.account) || a.seq - b.seq || a.id - b.id;

function inTab(t, tab) {
  switch (tab) {
    case "todo": return !t.excluded && (t.status !== "reviewed" || t.flags.length > 0);
    case "pending": return !t.excluded && t.status === "pending";
    case "auto": return !t.excluded && t.status === "auto";
    case "flagged": return !t.excluded && t.flags.length > 0;
    case "reviewed": return !t.excluded && t.status === "reviewed";
    case "excluded": return t.excluded;
    default: return !t.excluded;
  }
}
function filtered() {
  const q = V.q.trim().toLowerCase();
  return S.txns.filter(t => {
    if (V.account && t.account !== V.account) return false;
    if (V.month && !t.date.startsWith(V.month)) return false;
    if (q) {
      const hay = `${t.payee} ${t.narration} ${t.ref} ${catName(t.category_id)} ${t.notes} ${t.debit || t.credit} ${t.tags.join(" ")}`.toLowerCase();
      if (!q.split(/\s+/).every(w => hay.includes(w))) return false;
    }
    return true;
  });
}
const list = () => filtered().filter(t => inTab(t, V.tab)).sort(byOrder);
function cur() {
  const l = list();
  let t = l.find(x => x.id === V.cur);
  // One by one: "Back" may revisit a transaction that has already left this tab
  if (!t && V.mode === "card" && V.pin != null && V.pin === V.cur && S.byId.has(V.cur)) t = S.byId.get(V.cur);
  if (!t) { t = l[0]; V.cur = t ? t.id : null; }
  return t;
}
const targets = () => V.sel.size ? [...V.sel] : (V.cur ? [V.cur] : []);

// ------------------------------------------------------------------ render
export function render() {
  if (!S.txns.length) return `<div class="wrap empty"><h2>Nothing to review yet</h2><p>Upload a bank statement to begin.</p><p style="margin-top:14px"><a class="btn ink" href="#/upload">Upload statements</a></p></div>`;
  const base = filtered(), s = stats(base), all = stats();
  const l = list(), t = cur();
  for (const id of V.sel) if (!S.byId.has(id)) V.sel.delete(id);
  const seg = (n, c) => `<i style="width:${s.total ? n / s.total * 100 : 0}%;background:${c}"></i>`;
  const accounts = [...new Set(S.txns.map(x => x.account))].sort();
  const months = [...new Set(S.txns.map(x => x.date.slice(0, 7)))].sort().reverse();
  const counts = Object.fromEntries(TABS.map(([id]) => [id, base.filter(x => inTab(x, id)).length]));
  const autoInView = l.filter(x => x.status === "auto").length;
  return `<div class="wrap" style="padding-bottom:210px">
  <div class="head"><div><div class="eyebrow">Review Bank Statement</div><h1>Categorise your transactions</h1>
    <p class="lede">${all.pending + all.auto
      ? `${[all.pending && `<b>${all.pending}</b> need a category`, all.auto && `<b>${all.auto}</b> suggested, press <kbd>Enter</kbd> to confirm`].filter(Boolean).join(" · ")} · <b>${all.pct}%</b> done.
         Click a category to apply it. Prefer one at a time? Switch to <b>One by one</b>.`
      : `<b>All ${all.total} transactions are reviewed.</b> ${all.toExport ? `${all.toExport} are ready to export.` : "Everything has been exported."}`}</p></div>
    <div class="row"><a class="btn" href="#/upload">+ Add statements</a><a class="btn ${all.toExport ? "acc" : ""}" href="#/export">Export${all.toExport ? ` · ${all.toExport} new` : ""} →</a></div></div>
  <div class="pbar" title="${s.reviewed} reviewed · ${s.auto} suggested · ${s.pending} uncategorised">${seg(s.reviewed, "var(--pos)")}${seg(s.auto, "#C4B5FD")}${seg(s.pending, "var(--warn)")}</div>
  <div class="toolbar">
    <input class="inp search" id="rq" type="search" placeholder="Search payee, narration, amount, note…" value="${esc(V.q)}" aria-label="Search transactions">
    <select class="inp" id="racc" aria-label="Account"><option value="">All accounts</option>${accounts.map(a => `<option ${a === V.account ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>
    <select class="inp" id="rmon" aria-label="Month"><option value="">All months</option>${months.map(m => `<option value="${m}" ${m === V.month ? "selected" : ""}>${monthLabel(m)}</option>`).join("")}</select>
    ${V.q || V.account || V.month ? `<button class="mini" id="rclear">Clear filters</button>` : ""}
    <div class="segs modesw" role="group" aria-label="How to review"><button data-mode="table" aria-pressed="${V.mode === "table"}">Table</button><button data-mode="card" aria-pressed="${V.mode === "card"}">One by one</button></div>
  </div>
  <div class="filters" role="tablist">${TABS.map(([id, n]) => `<button role="tab" data-tab="${id}" aria-selected="${V.tab === id}">${n}<span class="c num">${counts[id]}</span></button>`).join("")}
    <span class="push">${autoInView ? `<button class="mini" id="confirmView">Confirm ${autoInView} suggestion${autoInView > 1 ? "s" : ""} in view</button>` : ""}</span></div>
  <table class="ledger"><thead><tr><th style="width:34px"><input type="checkbox" id="selAll" aria-label="Select all in view" ${l.length && l.slice(0, V.limit).every(x => V.sel.has(x.id)) ? "checked" : ""}></th>
    <th style="width:76px">Date</th><th>Payee & narration</th><th>Category</th><th style="width:100px">Nature</th><th style="text-align:right;width:130px">Amount</th></tr></thead><tbody>
  ${l.slice(0, V.limit).map(x => row(x, t)).join("") || `<tr><td colspan="6"><div class="empty"><h2>${V.tab === "todo" ? "All clear" : "Nothing here"}</h2><p>${V.tab === "todo" ? "Every transaction in this view is reviewed." : "No transactions match this view."}</p>
    ${V.tab === "todo" ? `<div class="row" style="justify-content:center;margin-top:16px">${all.toExport ? `<a class="btn acc" href="#/export">Export ${all.toExport} to Excel →</a>` : ""}<a class="btn" href="#/analyse">See where the money went</a><a class="btn" href="#/upload">+ Add statements</a></div>` : ""}</div></td></tr>`}
  </tbody></table>
  ${l.length > V.limit ? `<div class="more"><button class="btn" id="moreRows">Show ${Math.min(250, l.length - V.limit)} more of ${l.length - V.limit}</button></div>` : ""}
  </div>`;
}

function row(x, t) {
  const isCur = t && x.id === t.id;
  const pill = x.status === "reviewed" ? `<span class="pill rev">${esc(catName(x.category_id))}</span>`
    : x.category_id ? `<span class="pill auto" title="Suggested. Press Enter to confirm">${esc(catName(x.category_id))}?</span>` : `<span class="pill none">—</span>`;
  const fl = x.flags.length ? `<span class="fl">⚑ ${x.flags.includes("duplicate") ? "Duplicate?" : "Balance"}</span>` : "";
  let h = `<tr class="r ${isCur ? "cur" : ""} ${V.sel.has(x.id) ? "sel" : ""} ${x.excluded ? "ex" : ""}" data-id="${x.id}" ${isCur ? 'aria-current="true"' : ""}>
    <td><input type="checkbox" data-sel="${x.id}" ${V.sel.has(x.id) ? "checked" : ""} aria-label="Select ${esc(x.payee)}"></td>
    <td class="num">${dm(x.date)}</td>
    <td class="pay"><b>${esc(x.payee)}</b>${fl}${x.exported_at ? `<span class="xp" title="Exported ${esc(x.exported_at)}">↗ exported</span>` : ""}<small>${esc(x.narration)}</small></td>
    <td>${pill}</td><td class="muted">${x.nature}</td>
    <td class="amt num ${x.credit ? "cr" : ""}">${x.credit ? "+" : ""}${inr(x.debit || x.credit)}</td></tr>`;
  if (isCur) h += detail(x);
  return h;
}

function detail(x) {
  const flags = flagInfo(x).map(f => `<div class="flag ${f.f === "duplicate" ? "dup" : ""}"><b>${f.title}</b><p>${esc(f.text)}</p><div class="a">${f.f === "duplicate"
    ? `<button class="mini" data-act="exclude">Exclude duplicate</button><button class="mini" data-resolve="duplicate">Not a duplicate</button>`
    : `<button class="mini" data-act="edit">Correct amounts (F2)</button><button class="mini" data-resolve="balance">Mark as checked</button>`}</div></div>`).join("");
  return `<tr class="detail"><td colspan="6"><div class="dgrid"><div>
    <div class="raw">${esc(x.narration)}</div>
    <div class="facts"><span>${esc(x.account)}</span>${x.ref ? `<span>Ref ${esc(x.ref)}</span>` : ""}${x.balance != null ? `<span>Balance ${inr(x.balance)}</span>` : ""}<span>${dmy(x.date)}</span><span>Exports as <b class="num">${(x.debit ? x.debit : -x.credit).toFixed(2)}</b></span></div>
    ${flags}
    <div class="dacts"><button class="mini" data-act="edit">Edit <kbd>F2</kbd></button><button class="mini" data-act="rule">Create rule…</button>
      ${x.category_id ? `<button class="mini" data-act="clear">Clear category</button>` : ""}
      <button class="mini" data-act="${x.excluded ? "include" : "exclude"}">${x.excluded ? "Include again" : "Exclude"} <kbd>Del</kbd></button></div>
  </div><div class="kv">
    <label>Nature</label><div class="chips">${NATURES.map((n, i) => `<button class="chip" data-nature="${n}" aria-pressed="${x.nature === n}" aria-keyshortcuts="${i + 1}">${n}</button>`).join("")}</div>
    <label for="note">Note</label><input class="inp" id="note" value="${esc(x.notes)}" placeholder="Optional note, saved when you press Enter or leave the field" maxlength="500">
  </div></div></td></tr>`;
}

function catBoxes(t, n) {
  return S.cats.map(c => {
    const hit = !V.find || c.name.toLowerCase().includes(V.find.toLowerCase());
    const st = !n && t && t.category_id === c.id ? (t.status === "reviewed" ? "on" : "sugg") : "";
    return `<button class="cat t-${c.type} ${st} ${hit ? "" : "dimmed"}" data-cat="${c.id}" title="${esc(c.name)}${c.key ? ` · key ${c.key}` : ""}">${esc(c.name)}</button>`;
  }).join("") + `<button class="cat new" id="newCat">+ New category</button>`;
}
const LEGEND = `<span><i style="background:#94A3B8"></i>Expense</span><span><i style="background:#F59E0B"></i>Investment</span><span><i style="background:#10B981"></i>Income</span><span><i style="background:#8B5CF6"></i>Transfer</span>`;

export function palette() {
  if (!S.txns.length) return "";
  if (V.mode === "card") return card();
  const t = cur(); if (!t && !V.sel.size) return "";
  const n = V.sel.size;
  const simN = t && !n ? similar(t).filter(x => x.status !== "reviewed").length : 0;
  const sg = t ? suggestion(t) : null;
  const target = n ? `<b>${n} selected</b> <button class="link" id="clearSel">clear</button>` : `<b>${esc(t.payee)}</b> · <span class="num">${inr(t.debit || t.credit)}</span>`;
  return `<div class="palette" aria-label="Categories"><div class="pal"><div class="palh"><span>Categorise ${target}</span>
    ${!n && sg.kind === "auto" ? `<span class="sug">Suggested <b>${esc(sg.text)}</b> · <button class="link" id="accept">Accept <kbd>Enter</kbd></button></span>` : ""}
    ${n ? `<button class="mini" id="accept">Confirm suggestions <kbd>Enter</kbd></button>` : ""}
    ${simN ? `<label title="Also apply to the other unreviewed transactions from this payee"><input type="checkbox" id="simTog" ${V.similar ? "checked" : ""}> + ${simN} similar from this payee</label>` : ""}
    <input class="inp" id="find" placeholder="Find a category  /" value="${esc(V.find)}" aria-label="Find a category" autocomplete="off"></div>
    <div class="cats">${catBoxes(t, n)}</div>
    <div class="legend">${LEGEND}<span class="r">Shift+click: this row only · <kbd>Ctrl Z</kbd> undo</span></div>
  </div></div>`;
}

// ------------------------------------------------------------------ one by one
function card() {
  const l = list(), t = cur();
  const tot = stats(filtered()), done = tot.total - l.length;
  const tabName = (TABS.find(x => x[0] === V.tab) || [, ""])[1];
  if (!t) return `<div class="scrim oscrim"><div class="ocard" role="dialog" aria-label="One by one"><div class="oc-done">
      <div class="eyebrow">${esc(tabName)}</div><h2>${esc(cheer({ id: "done-" + V.tab, left: 0, total: tot.total }))}</h2><p class="muted">Nothing left in this view.</p>
      <div class="oc-acts"><button class="btn" id="cardClose">Back to table</button><a class="btn ink" href="#/export">Continue to export →</a><a class="btn" href="#/analyse">See where the money went</a></div></div></div></div>`;
  const i = l.findIndex(x => x.id === t.id);
  const sg = suggestion(t);
  const simN = similar(t).filter(x => x.status !== "reviewed").length;
  const flags = flagInfo(t).map(f => `<div class="flag ${f.f === "duplicate" ? "dup" : ""}"><b>${f.title}</b><p>${esc(f.text)}</p><div class="a">${f.f === "duplicate"
    ? `<button class="mini" data-act="exclude">Exclude duplicate</button><button class="mini" data-resolve="duplicate">Not a duplicate</button>`
    : `<button class="mini" data-act="edit">Correct amounts</button><button class="mini" data-resolve="balance">Mark as checked</button>`}</div></div>`).join("");
  const d = new Date(t.date + "T00:00:00");
  const when = d.toLocaleDateString("en-IN", { weekday: "short", day: "2-digit", month: "short", year: "numeric" });
  const status = t.status === "reviewed" ? `<span class="badge b-ok">Done · ${esc(catName(t.category_id))}</span>` : t.excluded ? `<span class="badge b-dim">Excluded</span>` : "";
  return `<div class="scrim oscrim"><div class="ocard" role="dialog" aria-label="Categorise one by one">
    <div class="oc-top"><div class="oc-prog"><span>${i < 0 ? `<b>Revisiting</b> · <b class="num">${l.length}</b> left in ${esc(tabName)}` : `<b class="num">${i + 1}</b> of <b class="num">${l.length}</b> left in ${esc(tabName)}`}</span>
      <span class="oc-cheer">${esc(cheer({ id: t.id, left: l.length, total: tot.total, payee: t.payee, amt: inr(t.debit || t.credit), credit: !!t.credit }))}</span>
      <button class="mini" id="cardClose">Back to table <kbd>Esc</kbd></button></div>
      <div class="pbar"><i style="width:${tot.total ? done / tot.total * 100 : 0}%;background:var(--pos)"></i></div></div>
    <div class="oc-body">
      <div class="oc-meta"><span>${when}</span><span>${esc(t.account)}</span>${t.ref ? `<span>Ref ${esc(t.ref)}</span>` : ""}${t.balance != null ? `<span>Balance ${inr(t.balance)}</span>` : ""}${status}</div>
      <div class="oc-main"><div style="min-width:0"><h2 class="oc-payee">${esc(t.payee)}</h2><div class="raw">${esc(t.narration)}</div></div>
        <div class="oc-amt ${t.credit ? "pos" : "neg"}"><b class="num">${t.credit ? "+" : "−"}${inr(t.debit || t.credit)}</b><small>${t.credit ? "Received" : "Spent"}</small></div></div>
      ${flags}
      <div class="oc-grid">
        <div><div class="flabel">Nature</div><div class="chips">${NATURES.map((n, k) => `<button class="chip" data-nature="${n}" aria-pressed="${t.nature === n}" aria-keyshortcuts="${k + 1}">${n}</button>`).join("")}</div></div>
        <div class="oc-note"><label class="flabel" for="note">Note</label><input class="inp" id="note" value="${esc(t.notes)}" placeholder="Optional. Saved when you press Enter or leave the field" maxlength="500"></div>
      </div>
    </div>
    <div class="oc-cats">
      <div class="palh"><span>Pick a category</span>
        ${sg.kind === "auto" ? `<span class="sug">Suggested <b>${esc(sg.text)}</b> · <button class="link" id="accept">Accept <kbd>Enter</kbd></button></span>` : ""}
        ${simN ? `<label><input type="checkbox" id="simTog" ${V.similar ? "checked" : ""}> Also apply to the ${simN} other ${esc(t.payee)} transaction${simN > 1 ? "s" : ""}</label>` : ""}
        <input class="inp" id="find" placeholder="Find a category  /" value="${esc(V.find)}" aria-label="Find a category" autocomplete="off"></div>
      <div class="cats">${catBoxes(t, 0)}</div>
      <div class="legend">${LEGEND}</div>
    </div>
    <div class="oc-foot">
      <button class="btn sm" id="cardBack" ${V.hist.length ? "" : "disabled"}>← Back</button>
      <button class="btn sm" id="cardSkip">Skip →</button>
      <span class="oc-keys"><kbd>←</kbd> <kbd>→</kbd> move · <kbd>Enter</kbd> accept · <kbd>1–2</kbd> nature</span>
      <button class="btn sm" data-act="rule">Create rule…</button>
      <button class="btn sm" data-act="edit">Edit</button>
      <button class="btn sm danger" data-act="${t.excluded ? "include" : "exclude"}">${t.excluded ? "Include again" : "Exclude"}</button>
    </div>
  </div></div>`;
}

function setMode(m) {
  V.mode = m; localStorage.setItem("bl.reviewMode", m);
  V.sel.clear(); V.hist = []; V.pin = null; V.find = "";
  window.BL.rerender();
}
function skip() {
  const t = cur(); if (!t) return;
  const l = list(), i = l.findIndex(x => x.id === t.id);
  const next = i < 0 ? l[0] : l[i + 1];
  if (!next) { toast("That's the last one in this view"); return; }
  V.hist.push(t.id); V.pin = null; V.cur = next.id; V.find = "";
  window.BL.rerender();
}
function back() {
  const id = V.hist.pop(); if (id == null) return;
  V.cur = id; V.pin = id; V.find = "";
  window.BL.rerender();
}

// ------------------------------------------------------------------ actions
function stepAfter(fn) {
  return async () => {
    const t = cur(); const before = list().map(x => x.id), i = before.indexOf(t ? t.id : -1);
    await fn(t);
    if (V.mode === "card" && t) { V.hist.push(t.id); V.pin = null; }
    const after = list();
    V.cur = (after.find(x => before.indexOf(x.id) > i) || after[after.length - 1] || {}).id ?? null;
    V.find = "";
    window.BL.rerender(); ensureVisible();
  };
}

async function applyCat(catId, simOK = true) {
  try {
    if (V.sel.size) {
      const ids = [...V.sel];
      // Remember the payee only when every selected row is the same payee (and it wasn't a Shift "only these" press).
      const payees = new Set(S.txns.filter(t => V.sel.has(t.id)).map(t => t.payee || ""));
      const remember = simOK && payees.size === 1 && !payees.has("");
      const r = await mutate("POST", "/api/txns/categorise", { ids, category_id: catId, similar: false, remember });
      V.sel.clear(); V.find = "";
      toast(`<b>${esc(r.category)}</b> · ${r.count} transactions${r.rule_saved ? " · payee remembered" : ""}`, { undo: true });
      return;
    }
    if (!V.cur) return;
    await stepAfter(async t => {
      const r = await mutate("POST", "/api/txns/categorise", { ids: [t.id], category_id: catId, similar: simOK && V.similar, remember: simOK });
      toast(`<b>${esc(r.category)}</b> · ${r.count} transaction${r.count > 1 ? "s" : ""}${r.extra ? ` (incl. ${r.extra} similar)` : ""}${r.rule_saved ? " · payee remembered" : ""}`, { undo: true });
    })();
  } catch (e) { fail(e); }
}

async function accept() {
  try {
    if (V.sel.size) { const r = await mutate("POST", "/api/txns/confirm", { ids: [...V.sel] }); V.sel.clear(); toast(`Confirmed ${r.count}`, { undo: true }); return; }
    const t = cur(); if (!t) return;
    if (t.category_id && t.status !== "reviewed") await stepAfter(async t => { await mutate("POST", "/api/txns/confirm", { ids: [t.id] }); })();
    else if (t.flags.length && t.status === "reviewed") move(1);
    else move(1);
  } catch (e) { fail(e); }
}

const act = {
  async nature(n) { const ids = targets(); if (!ids.length) return; await mutate("POST", "/api/txns/nature", { ids, nature: n }); },
  async tag(tag) { const ids = targets(); if (!ids.length) return; await mutate("POST", "/api/txns/tag", { ids, tag }); },
  async newtag() { const n = await promptDialog({ title: "New tag", label: "Tag name", ok: "Add tag" }); if (n && n.trim()) await act.tag(n.trim()); },
  async exclude() { const ids = targets(); if (!ids.length) return; await stepAfter(async () => { await mutate("POST", "/api/txns/exclude", { ids, excluded: true }); })(); V.sel.clear(); toast(`Excluded ${ids.length}. Kept out of totals and exports`, { undo: true }); },
  async include() { const ids = targets(); await mutate("POST", "/api/txns/exclude", { ids, excluded: false }); toast("Included again", { undo: true }); },
  async clear() { await mutate("POST", "/api/txns/uncategorise", { ids: targets() }); toast("Category cleared", { undo: true }); },
  async resolve(flag) { await mutate("POST", `/api/txns/${V.cur}/resolve`, { flag }); toast("Flag cleared", { undo: true }); },
  edit() { editModal(V.cur); },
  rule() { ruleModal(S.byId.get(V.cur)); },
};

function move(d, extend = false) {
  const l = list(); if (!l.length) return;
  let i = l.findIndex(x => x.id === V.cur);
  i = Math.max(0, Math.min(Math.min(l.length, V.limit) - 1, i + d));
  if (extend) { V.sel.add(V.cur); V.sel.add(l[i].id); }
  V.cur = l[i].id;
  window.BL.rerender(); ensureVisible();
}
function ensureVisible() {
  requestAnimationFrame(() => {
    const el = document.querySelector("tr.r.cur"); if (!el) return;
    const r = el.getBoundingClientRect(), pal = document.querySelector(".palette"), bottom = innerHeight - (pal ? pal.offsetHeight : 0) - 20;
    const det = el.nextElementSibling && el.nextElementSibling.classList.contains("detail") ? el.nextElementSibling.getBoundingClientRect().bottom : r.bottom;
    if (r.top < 120) scrollBy({ top: r.top - 130 });
    else if (det > bottom) scrollBy({ top: Math.min(det - bottom, r.top - 130) });
  });
}

function editModal(id) {
  const t = S.byId.get(id); if (!t) return;
  const f = (k, l, v, type = "text") => `<div class="f"><label for="e_${k}">${l}</label><input class="inp" id="e_${k}" type="${type}" ${type === "number" ? 'step="0.01" min="0"' : ""} value="${esc(v ?? "")}"></div>`;
  const close = modal(`<form class="modal"><h3>Edit transaction</h3><p>Correct anything extracted wrongly. The balance check re-runs when you save.</p>
    <div class="g2">${f("date", "Date (DD-MM-YYYY)", dmy(t.date))}${f("ref", "Reference", t.ref)}</div>${f("payee", "Payee", t.payee)}${f("narration", "Narration", t.narration)}
    <div class="g2">${f("debit", "Debit (₹)", t.debit || "", "number")}${f("credit", "Credit (₹)", t.credit || "", "number")}</div>${f("balance", "Balance (₹)", t.balance ?? "", "number")}
    <div class="err" id="eerr"></div><div class="a"><button type="button" class="btn" data-no>Cancel</button><button class="btn ink">Save changes</button></div></form>`);
  $("#e_payee").focus();
  $("#modal [data-no]").onclick = close;
  $("#modal form").onsubmit = async e => {
    e.preventDefault();
    const g = k => $("#e_" + k).value.trim();
    const body = { date: g("date"), ref: g("ref"), payee: g("payee"), narration: g("narration"), debit: g("debit") || 0, credit: g("credit") || 0, balance: g("balance") };
    try { await mutate("PATCH", `/api/txns/${id}`, body); close(); toast("Transaction updated", { undo: true }); }
    catch (err) { $("#eerr").textContent = err.message; }
  };
}

function ruleModal(t) {
  if (!t) return;
  const opts = S.cats.map(c => `<option value="${c.id}" ${c.id === t.category_id ? "selected" : ""}>${esc(c.name)}</option>`).join("");
  const close = modal(`<form class="modal"><h3>Create a rule</h3><p>Rules categorise future uploads automatically, and are applied now to transactions you haven't reviewed yet.</p>
    <div class="f"><label for="rm">When</label><select class="inp" id="rm"><option value="keyword">Narration contains</option><option value="payee">Payee is exactly</option></select></div>
    <div class="f"><label for="rv">Text</label><input class="inp" id="rv" value="${esc(t.payee)}" autocomplete="off"></div>
    <div class="f"><label for="rc">Then categorise as</label><select class="inp" id="rc">${opts}</select></div>
    <div class="err" id="rerr"></div><div class="a"><button type="button" class="btn" data-no>Cancel</button><button class="btn ink">Save rule</button></div></form>`);
  $("#rv").focus(); $("#rv").select();
  $("#modal [data-no]").onclick = close;
  $("#modal form").onsubmit = async e => {
    e.preventDefault();
    try { const r = await api("POST", "/api/rules", { match: $("#rm").value, value: $("#rv").value, category_id: +$("#rc").value }); close(); await load(); toast(`Rule saved · applied to ${r.result.applied} unreviewed transaction${r.result.applied === 1 ? "" : "s"}`, { undo: true }); }
    catch (err) { $("#rerr").textContent = err.message; }
  };
}

async function newCategory() {
  const close = modal(`<form class="modal"><h3>New category</h3><p>${V.sel.size || V.cur ? "It will be applied straight away." : ""}</p>
    <div class="f"><label for="ncN">Name</label><input class="inp" id="ncN" autocomplete="off" maxlength="60"></div>
    <div class="g2"><div class="f"><label for="ncT">Type</label><select class="inp" id="ncT"><option value="expense">Expense</option><option value="income">Income</option><option value="investment">Investment</option><option value="transfer">Transfer</option></select></div>
    <div class="f"><label for="ncK">Shortcut letter</label><input class="inp" id="ncK" maxlength="1" style="text-transform:uppercase" placeholder="optional"></div></div>
    <div class="err" id="ncE"></div><div class="a"><button type="button" class="btn" data-no>Cancel</button><button class="btn ink">Create & apply</button></div></form>`);
  $("#ncN").focus();
  $("#modal [data-no]").onclick = close;
  $("#modal form").onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await api("POST", "/api/categories", { name: $("#ncN").value, type: $("#ncT").value, key: $("#ncK").value });
      close(); await load(); await applyCat(r.category.id);
    } catch (err) { $("#ncE").textContent = err.message; }
  };
}

// ------------------------------------------------------------------ events
export function bind(root) {
  root.onclick = async e => {
    const el = e.target;
    if (el.matches("input[type=checkbox]")) return;
    const b = el.closest("button, tr.r");
    if (!b) return;
    const d = b.dataset;
    try {
      if (d.tab) { V.tab = d.tab; V.cur = null; V.limit = 250; V.hist = []; V.pin = null; window.BL.rerender(); return; }
      if (d.mode) { setMode(d.mode); return; }
      if (b.id === "moreRows") { V.limit += 250; window.BL.rerender(); return; }
      if (b.id === "rclear") { V.q = V.account = V.month = ""; window.BL.rerender(); return; }
      if (b.id === "confirmView") { const ids = list().filter(x => x.status === "auto").map(x => x.id); const r = await mutate("POST", "/api/txns/confirm", { ids }); toast(`Confirmed ${r.count} suggestions`, { undo: true }); return; }
      if (d.nature) { await act.nature(d.nature); return; }
      if (d.tag) { await act.tag(d.tag); return; }
      if (d.resolve) { await act.resolve(d.resolve); return; }
      if (d.act) { await act[d.act](); return; }
      if (b.matches("tr.r")) {
        const id = +d.id;
        if (e.shiftKey && V.cur) { // range select
          const l = list(), a = l.findIndex(x => x.id === (V.anchor ?? V.cur)), z = l.findIndex(x => x.id === id);
          l.slice(Math.min(a, z), Math.max(a, z) + 1).forEach(x => V.sel.add(x.id));
        } else if (e.ctrlKey || e.metaKey) { V.sel.has(id) ? V.sel.delete(id) : V.sel.add(id); }
        else V.anchor = id;
        V.cur = id; window.BL.rerender();
      }
    } catch (err) { fail(err); }
  };
  root.onchange = async e => {
    const t = e.target, d = t.dataset;
    if (d.sel) { const id = +d.sel; t.checked ? V.sel.add(id) : V.sel.delete(id); V.anchor = id; window.BL.rerender(); return; }
    if (t.id === "selAll") { list().slice(0, V.limit).forEach(x => t.checked ? V.sel.add(x.id) : V.sel.delete(x.id)); window.BL.rerender(); return; }
    if (t.id === "racc") { V.account = t.value; V.cur = null; window.BL.rerender(); return; }
    if (t.id === "rmon") { V.month = t.value; V.cur = null; window.BL.rerender(); return; }
    if (t.id === "note") { try { await mutate("PATCH", `/api/txns/${V.cur}`, { notes: t.value }); } catch (err) { fail(err); } }
  };
  root.oninput = e => { if (e.target.id === "rq") { V.q = e.target.value; V.cur = null; V.limit = 250; window.BL.rerender(); } };
  root.onkeydown = e => { if (e.target.id === "note" && e.key === "Enter") { e.preventDefault(); e.target.blur(); } };

  const pal = $("#pal");
  pal.onclick = async e => {
    const b = e.target.closest("button"); if (!b || b.disabled) return;
    const d = b.dataset;
    try {
      if (d.cat) { applyCat(+d.cat, !e.shiftKey); return; }
      if (b.id === "accept") { accept(); return; }
      if (b.id === "clearSel") { V.sel.clear(); window.BL.rerender(); return; }
      if (b.id === "newCat") { newCategory(); return; }
      if (b.id === "cardClose") { setMode("table"); return; }
      if (b.id === "cardSkip") { skip(); return; }
      if (b.id === "cardBack") { back(); return; }
      if (d.nature) { await act.nature(d.nature); return; }
      if (d.tag) { await act.tag(d.tag); return; }
      if (d.resolve) { await act.resolve(d.resolve); return; }
      if (d.act) { await act[d.act](); return; }
    } catch (err) { fail(err); }
  };
  pal.onchange = async e => {
    if (e.target.id === "simTog") V.similar = e.target.checked;
    if (e.target.id === "note") { try { await mutate("PATCH", `/api/txns/${V.cur}`, { notes: e.target.value }); } catch (err) { fail(err); } }
  };
  pal.oninput = e => { if (e.target.id === "find") { V.find = e.target.value; window.BL.rerender(); } };
  pal.onkeydown = e => {
    if (e.target.id === "note" && e.key === "Enter") { e.preventDefault(); e.target.blur(); return; }
    if (e.target.id !== "find") return;
    if (e.key === "Enter") { e.preventDefault(); const q = V.find.toLowerCase(); const c = S.cats.find(c => c.name.toLowerCase().startsWith(q)) || S.cats.find(c => c.name.toLowerCase().includes(q)); if (c && q) { e.target.blur(); applyCat(c.id); } }
    if (e.key === "Escape") { V.find = ""; e.target.blur(); window.BL.rerender(); }
  };
}

export function onKey(e) {
  if (modalOpen() || typing(e) || e.altKey) return;
  const k = e.key;
  if (V.mode === "card" && !e.ctrlKey && !e.metaKey) {
    if (k === "Escape") { e.preventDefault(); setMode("table"); return; }
    if (k === "ArrowRight" || k === "ArrowDown" || k === "PageDown") { e.preventDefault(); skip(); return; }
    if (k === "ArrowLeft" || k === "ArrowUp" || k === "PageUp") { e.preventDefault(); back(); return; }
    if (k === " " || k === "Home" || k === "End") { e.preventDefault(); return; }
  }
  if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === "a" && V.mode !== "card") { e.preventDefault(); list().slice(0, V.limit).forEach(x => V.sel.add(x.id)); window.BL.rerender(); return; }
  if (e.ctrlKey || e.metaKey) return;
  if (k === "ArrowDown") { e.preventDefault(); move(1, e.shiftKey); return; }
  if (k === "ArrowUp") { e.preventDefault(); move(-1, e.shiftKey); return; }
  if (k === "PageDown") { e.preventDefault(); move(10); return; }
  if (k === "PageUp") { e.preventDefault(); move(-10); return; }
  if (k === "Home") { e.preventDefault(); move(-1e6); return; }
  if (k === "End") { e.preventDefault(); move(1e6); return; }
  if (k === "Enter") { e.preventDefault(); accept(); return; }
  if (k === " ") { e.preventDefault(); if (V.cur) { V.sel.has(V.cur) ? V.sel.delete(V.cur) : V.sel.add(V.cur); move(1); } return; }
  if (k === "Escape") { if (V.sel.size) { V.sel.clear(); window.BL.rerender(); } return; }
  if (k === "Delete") { e.preventDefault(); const t = S.byId.get(V.cur); (t && t.excluded ? act.include() : act.exclude()).catch(fail); return; }
  if (k === "F2") { e.preventDefault(); act.edit(); return; }
  if (k === "/") { e.preventDefault(); $("#find")?.focus(); return; }
  if (/^[12]$/.test(k)) { e.preventDefault(); act.nature(NATURES[+k - 1]).catch(fail); return; }
  if (/^[a-zA-Z]$/.test(k)) { const c = catByKey(k); if (c) { e.preventDefault(); applyCat(c.id, !e.shiftKey); } }
}

export function after() {}
