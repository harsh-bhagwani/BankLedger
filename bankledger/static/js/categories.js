// Categories & rules: create, rename, shortcut, type, merge, delete; manage remembered rules.
import { $, S, api, esc, load, catCounts, catGroups, catName, toast, fail, confirmDialog, modal } from "./core.js";

const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

const V = { sel: null, rq: "" };

export function render() {
  const counts = catCounts();
  const c = V.sel && S.cats.find(x => x.id === V.sel);
  const rq = V.rq.toLowerCase();
  const rules = S.rules.filter(r => !rq || r.value.toLowerCase().includes(rq) || r.category.toLowerCase().includes(rq));
  return `<div class="wrap"><div class="eyebrow">Your setup</div><h1>Categories & rules</h1>
  <p class="lede">One level of categories. Select a category to rename it, change its type or optional keyboard key, merge it into another, or see the rules that feed it.</p>
  <div class="cgrid"><div>
    ${catGroups().map(g => `<div class="sect"><h3>${g.label}<small>${g.cats.length}</small></h3><div class="tiles">
      ${g.cats.map(x => `<button class="tile" data-csel="${x.id}" aria-pressed="${V.sel === x.id}"><b>${esc(x.name)}</b><small>${plural(counts.get(x.id) || 0, "transaction")} · ${plural(S.rules.filter(r => r.category_id === x.id).length, "rule")}</small></button>`).join("")}
      ${g.type === "expense" ? `<button class="tile add" data-add="expense">+ New category</button>` : ""}</div></div>`).join("")}
    ${!S.cats.some(x => x.type === "transfer") ? `<button class="tile add" data-add="transfer" style="width:200px">+ New category</button>` : ""}
    <div class="head" style="margin-top:34px"><h2 class="sec" style="margin:0">Rules <span class="dim" style="font:500 13px var(--fb)">${S.rules.length}</span></h2>
      <div class="row"><input class="inp" id="rq" type="search" placeholder="Search rules" value="${esc(V.rq)}" style="width:200px" aria-label="Search rules"><button class="btn sm" id="addRule">+ Keyword rule</button><button class="btn sm" id="reapply" title="Re-categorise unreviewed transactions using the current rules">Re-apply to unreviewed</button></div></div>
    <p class="muted" style="margin:8px 0 12px;font-size:12.5px">A <b>payee rule</b> is saved automatically every time you categorise a payee. <b>Keyword rules</b> match any narration containing the text. Payee rules are checked first.</p>
    <div class="paper" style="overflow:hidden">${rules.length ? `<table class="plain"><thead><tr><th>When</th><th>Text</th><th>Category</th><th style="text-align:right">Used</th><th></th></tr></thead><tbody>
      ${rules.map(r => `<tr><td class="dim">${r.match === "payee" ? "Payee is" : "Narration contains"}</td><td><b>${esc(r.value)}</b></td>
        <td><select class="inp" data-rulecat="${r.id}" style="padding:4px 8px;width:auto" aria-label="Category for rule ${esc(r.value)}">${S.cats.map(c => `<option value="${c.id}" ${c.id === r.category_id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></td>
        <td class="num dim" style="text-align:right">${r.hits}</td><td style="text-align:right"><button class="mini danger" data-delrule="${r.id}">Remove</button></td></tr>`).join("")}
    </tbody></table>` : `<div class="empty" style="padding:30px"><p>${S.rules.length ? "No rules match your search." : "No rules yet. They're created as you categorise in Review."}</p></div>`}</div>
  </div>
  <div class="paper drawer">${c ? drawer(c, counts.get(c.id) || 0) : `<div class="eyebrow">Details</div><h3>Select a category</h3><p class="muted" style="margin-top:8px">Choose a tile to edit it. Shortcut letters work in Review: press the letter to apply the category.</p>`}</div>
  </div></div>`;
}

function drawer(c, n) {
  const rules = S.rules.filter(r => r.category_id === c.id);
  return `<div class="eyebrow">${c.type}</div><h3>${esc(c.name)}</h3><p class="dim" style="font-size:12.5px;margin-top:4px">${plural(n, "transaction")} · ${plural(rules.length, "rule")}</p>
  <form id="catForm">
  <div class="f"><label for="cName">Name</label><input class="inp" id="cName" value="${esc(c.name)}" maxlength="60"></div>
  <div class="f"><label for="cKey">Shortcut letter & type</label><div class="row"><input class="inp" id="cKey" maxlength="1" value="${esc(c.key)}" style="width:64px;text-align:center;text-transform:uppercase" aria-label="Shortcut letter">
    <select class="inp" id="cType" aria-label="Type">${["expense", "income", "investment", "transfer"].map(t => `<option value="${t}" ${t === c.type ? "selected" : ""}>${t[0].toUpperCase() + t.slice(1)}</option>`).join("")}</select></div></div>
  <div class="f"><button class="btn ink">Save changes</button></div></form>
  <div class="f"><label for="cMerge">Merge into another category</label><div class="row"><select class="inp" id="cMerge"><option value="">Choose…</option>${S.cats.filter(x => x.id !== c.id).map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join("")}</select><button class="btn" id="doMerge">Merge</button></div></div>
  <div class="f">${n ? `<p class="dim" style="font-size:12px">In use, so it can't be deleted. Merge it instead.</p>` : `<button class="btn danger" id="delCat">Delete “${esc(c.name)}”</button>`}</div>
  <div class="rules"><div class="ri" style="border:0;padding-top:14px"><b style="font:700 14px var(--fh)">Rules for this category</b></div>
    ${rules.map(r => `<div class="ri"><span><small>${r.match === "payee" ? "Payee is" : "Narration contains"}</small>${esc(r.value)}</span><button class="mini danger" data-delrule="${r.id}">Remove</button></div>`).join("") || `<div class="ri dim">No rules yet.</div>`}</div>`;
}

export function bind(root) {
  root.onclick = async e => {
    const b = e.target.closest("button"); if (!b) return;
    const d = b.dataset;
    try {
      if (d.csel) { V.sel = +d.csel; window.BL.rerender(); return; }
      if (d.add) { addModal(d.add); return; }
      if (d.delrule) { await api("DELETE", `/api/rules/${d.delrule}`); await load(); toast("Rule removed", { undo: true }); return; }
      if (b.id === "addRule") { ruleModal(); return; }
      if (b.id === "reapply") { const r = await api("POST", "/api/rules/reapply"); await load(); toast(`Re-applied rules · ${r.result.applied} transaction${r.result.applied === 1 ? "" : "s"} updated`, { undo: r.result.applied > 0 }); return; }
      if (b.id === "doMerge") { e.preventDefault(); await merge(); return; }
      if (b.id === "delCat") {
        const c = S.cats.find(x => x.id === V.sel);
        if (!await confirmDialog({ title: `Delete “${esc(c.name)}”?`, text: "It has no transactions. Its rules are removed too. You can undo this.", yes: "Delete category", no: "Keep", danger: true })) return;
        await api("DELETE", `/api/categories/${V.sel}`); V.sel = null; await load(); toast(`Deleted “${esc(c.name)}”`, { undo: true });
      }
    } catch (err) { fail(err); }
  };
  root.onsubmit = async e => {
    if (e.target.id !== "catForm") return;
    e.preventDefault();
    try {
      await api("PATCH", `/api/categories/${V.sel}`, { name: $("#cName").value, key: $("#cKey").value, type: $("#cType").value });
      await load(); toast("Category saved", { undo: true });
    } catch (err) { fail(err); }
  };
  root.onchange = async e => {
    const id = e.target.dataset.rulecat;
    if (!id) return;
    const r = S.rules.find(x => x.id === +id);
    try { await api("POST", "/api/rules", { match: r.match, value: r.value, category_id: +e.target.value }); await load(); toast(`Rule now categorises as ${esc(catName(+e.target.value))}`, { undo: true }); }
    catch (err) { fail(err); }
  };
  root.oninput = e => { if (e.target.id === "rq") { V.rq = e.target.value; window.BL.rerender(); } };
}

async function merge() {
  const to = +$("#cMerge").value; if (!to) { toast("Choose the category to merge into.", { error: true }); return; }
  const from = S.cats.find(x => x.id === V.sel), n = catCounts().get(from.id) || 0;
  const ok = await confirmDialog({ title: `Merge “${esc(from.name)}” into “${esc(catName(to))}”?`,
    text: `${plural(n, "transaction")} and ${plural(S.rules.filter(r => r.category_id === from.id).length, "rule")} move to “${esc(catName(to))}”, and “${esc(from.name)}” is removed. You can undo this.`, yes: `Merge into ${esc(catName(to))}`, no: "Keep separate" });
  if (!ok) return;
  const r = await api("POST", `/api/categories/${from.id}/merge`, { into: to });
  V.sel = to; await load(); toast(`Merged · ${plural(r.result.moved, "transaction")} moved`, { undo: true });
}

function addModal(type) {
  const close = modal(`<form class="modal"><h3>New category</h3>
    <div class="f"><label for="ncN">Name</label><input class="inp" id="ncN" autocomplete="off" maxlength="60"></div>
    <div class="g2"><div class="f"><label for="ncT">Type</label><select class="inp" id="ncT">${["expense", "income", "investment", "transfer"].map(t => `<option value="${t}" ${t === type ? "selected" : ""}>${t[0].toUpperCase() + t.slice(1)}</option>`).join("")}</select></div>
    <div class="f"><label for="ncK">Shortcut letter</label><input class="inp" id="ncK" maxlength="1" style="text-transform:uppercase" placeholder="optional"></div></div>
    <div class="err" id="ncE"></div><div class="a"><button type="button" class="btn" data-no>Cancel</button><button class="btn ink">Create</button></div></form>`);
  $("#ncN").focus();
  $("#modal [data-no]").onclick = close;
  $("#modal form").onsubmit = async e => {
    e.preventDefault();
    try { const r = await api("POST", "/api/categories", { name: $("#ncN").value, type: $("#ncT").value, key: $("#ncK").value }); close(); V.sel = r.category.id; await load(); toast(`Added “${esc(r.category.name)}”`, { undo: true }); }
    catch (err) { $("#ncE").textContent = err.message; }
  };
}

function ruleModal() {
  const close = modal(`<form class="modal"><h3>New keyword rule</h3><p>Any narration containing this text gets the category, on future uploads and on transactions you haven't reviewed yet.</p>
    <div class="f"><label for="kw">Narration contains</label><input class="inp" id="kw" placeholder="e.g. PHARMA or SALARY" autocomplete="off"></div>
    <div class="f"><label for="kc">Categorise as</label><select class="inp" id="kc">${S.cats.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></div>
    <div class="err" id="kE"></div><div class="a"><button type="button" class="btn" data-no>Cancel</button><button class="btn ink">Save rule</button></div></form>`);
  $("#kw").focus();
  $("#modal [data-no]").onclick = close;
  $("#modal form").onsubmit = async e => {
    e.preventDefault();
    try { const r = await api("POST", "/api/rules", { match: "keyword", value: $("#kw").value, category_id: +$("#kc").value }); close(); await load(); toast(`Rule saved · applied to ${r.result.applied} transaction${r.result.applied === 1 ? "" : "s"}`, { undo: true }); }
    catch (err) { $("#kE").textContent = err.message; }
  };
}
