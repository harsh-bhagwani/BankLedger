// Upload: drag-and-drop or browse, password prompt, reconciliation report, import history.
import { $, S, api, esc, inr, dmy, load, stats, toast, fail, modal, confirmDialog } from "./core.js";

const jobs = [];       // {id, file, name, state, result, error}
let busy = false, seq = 0;
const ACCEPT = ".pdf,.csv,.xls,.xlsx";

export function render() {
  const s = stats();
  return `<div class="wrap">
  ${S.txns.length ? `<a class="back" href="#/review">← Back to review</a>` : ""}
  <div class="eyebrow">Review Bank Statement</div><h1>${S.txns.length ? "Add statements" : "Bring in your bank statements"}</h1>
  <p class="lede">Drop one or many PDF, Excel or CSV statements. Every file is checked row by row against its running balance, and against your history for duplicates, before it reaches your ledger.</p>
  <div class="up">
    <div class="drop" id="drop" tabindex="0" role="button" aria-label="Choose statement files">
      <h2>Drop statements here</h2><p>or click to choose files · <kbd>Enter</kbd></p><div class="fm">PDF · XLSX · XLS · CSV</div>
      <input type="file" id="fileIn" multiple accept="${ACCEPT}" hidden>
    </div>
    <div class="side paper" style="padding:20px 22px"><h3>What happens</h3><ul>
      <li><span>1</span><div><b>Extraction</b>Date, narration, reference, debit, credit and balance for every row.</div></li>
      <li><span>2</span><div><b>Reconciliation</b>Running balance checked row by row; opening and closing balances tied out.</div></li>
      <li><span>3</span><div><b>Duplicates</b>Rows already in your ledger from overlapping statements are skipped automatically.</div></li>
      <li><span>4</span><div><b>Auto-categorisation</b>Your saved rules first, then the built-in merchant list.</div></li>
      <li><span>🔒</span><div><b>Private</b>Passwords are used once and never stored. Nothing leaves this computer.</div></li></ul></div>
  </div>
  ${jobs.length ? jobList() : ""}
  ${s.pending + s.auto && !busy ? `<div class="ready"><div><h3>${s.pending + s.auto} transactions waiting for review</h3><p>${[s.auto && `${s.auto} already have a suggested category (one key confirms)`, s.pending && `${s.pending} need a category`, s.flagged && `${s.flagged} flagged for a check`].filter(Boolean).join(" · ")}</p></div><a class="btn acc" href="#/review">Begin review →</a></div>` : ""}
  ${history()}
  </div>`;
}

function jobList() {
  return `<div class="paper flist"><div class="frow h"><span></span><span>File</span><span>Account</span><span>New rows</span><span>Opening → Closing</span><span style="text-align:right">Status</span></div>
  ${jobs.map(j => {
    const r = j.result || {}, c = r.checks || {};
    const ext = (j.name.split(".").pop() || "").toUpperCase().slice(0, 4);
    let status = "", acts = "", detail = "";
    if (j.state === "queued") status = `<span class="badge b-dim">Queued</span>`;
    else if (j.state === "working") status = `<span class="badge b-dim"><span class="spin"></span> Extracting…</span>`;
    else if (j.state === "password") status = `<span class="badge b-warn">🔒 Password needed</span>`;
    else if (j.state === "skipped") status = `<span class="badge b-dim">Skipped</span>`;
    else if (j.state === "error") { status = `<span class="badge b-err">Couldn't read</span>`; detail = `<div class="fdetail">${esc(j.error)}</div>`; }
    else if (j.state === "already") { status = `<span class="badge b-plum">Already imported</span>`; acts = `<button class="mini" data-force="${j.id}">Import anyway</button>`;
      detail = `<div class="fdetail">This exact file was imported on ${esc(j.result.imported_at)}. Importing again only adds rows that aren't in your ledger yet.</div>`; }
    else if (j.state === "done") {
      if (r.status === "all_duplicates") status = `<span class="badge b-plum">Nothing new · ${c.skipped_dups} already in ledger</span>`;
      else if (c.row_mismatches) status = `<span class="badge b-warn">⚠ ${c.row_mismatches} balance mismatch${c.row_mismatches > 1 ? "es" : ""}</span>`;
      else if (c.total_ok === false) status = `<span class="badge b-warn">⚠ Totals don't tie</span>`;
      else if (!c.has_balance) status = `<span class="badge b-dim">✓ Imported · no balance column</span>`;
      else status = `<span class="badge b-ok">✓ Reconciled</span>`;
      const notes = [];
      if (c.skipped_dups && r.status !== "all_duplicates") notes.push(`${c.skipped_dups} row${c.skipped_dups > 1 ? "s were" : " was"} already in your ledger (overlapping statement) and skipped.`);
      if (c.near_dups) notes.push(`${c.near_dups} possible duplicate${c.near_dups > 1 ? "s" : ""} flagged for review.`);
      if (c.row_mismatches) notes.push(`Running balance breaks at: ${c.mismatch_rows.map(m => `${dmy(m.date)} “${esc(m.narration)}”`).join("; ")}. These rows are flagged in Review so you can correct them.`);
      if (c.total_ok === false) notes.push(`Opening ${inr(r.opening)} − debits ${inr(r.debits)} + credits ${inr(r.credits)} doesn't equal closing ${inr(r.closing)}. Some rows may be missing.`);
      if (c.rejected && c.rejected.length) notes.push(`${c.rejected.length} row${c.rejected.length > 1 ? "s" : ""} couldn't be read:<ul>${c.rejected.map(x => `<li>${esc(x.reason)}: <span class="dim">${esc(x.text.slice(0, 120))}</span></li>`).join("")}</ul>`);
      if (r.added) notes.unshift(`${r.auto} auto-categorised · ${r.pending} need a category.`);
      detail = notes.length ? `<div class="fdetail">${notes.join("<br>")}</div>` : "";
    }
    const done = j.state === "done" && r.status !== "all_duplicates";
    return `<div class="frow"><span class="ext">${esc(ext)}</span>
      <div><b>${esc(j.name)}</b><small>${r.period_from ? `${dmy(r.period_from)} – ${dmy(r.period_to)}` : "&nbsp;"}</small></div>
      <div>${esc(r.bank || "")}<small>${esc(r.account || "")}</small></div>
      <div class="num">${done ? r.added : "—"}</div>
      <div class="num">${done && r.opening != null ? `${inr(r.opening)} → ${inr(r.closing)}` : "—"}</div>
      <div class="acts">${status}${acts}</div>${detail}</div>`;
  }).join("")}</div>`;
}

function history() {
  if (!S.imports.length) return "";
  return `<h2 class="sec">Imported statements</h2><div class="paper" style="overflow:hidden"><table class="plain"><thead><tr><th>Imported</th><th>File</th><th>Account</th><th>Period</th><th style="text-align:right">Rows</th><th>Checks</th><th></th></tr></thead><tbody>
  ${S.imports.map(i => { const c = i.checks || {};
    const chk = c.row_mismatches ? `<span class="badge b-warn">${c.row_mismatches} mismatch</span>` : c.total_ok === false ? `<span class="badge b-warn">Totals off</span>` : c.has_balance === false ? `<span class="badge b-dim">No balance</span>` : `<span class="badge b-ok">Reconciled</span>`;
    return `<tr><td class="dim">${esc(i.created_at)}</td><td>${esc(i.file_name)}</td><td>${esc(i.account || "")}</td><td class="num">${dmy(i.period_from)} – ${dmy(i.period_to)}</td><td class="num" style="text-align:right">${i.n}</td><td>${chk}</td>
      <td style="text-align:right"><button class="mini danger" data-rmimp="${i.id}">Remove</button></td></tr>`; }).join("")}
  </tbody></table></div>`;
}

export function bind(root) {
  const drop = $("#drop", root), input = $("#fileIn", root);
  drop.addEventListener("click", () => input.click());
  drop.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
  input.addEventListener("change", () => { add([...input.files]); input.value = ""; });
  ["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("drag"); }));
  ["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("drag"); }));
  drop.addEventListener("drop", e => add([...e.dataTransfer.files]));
  root.querySelectorAll("[data-force]").forEach(b => b.onclick = () => { const j = jobs.find(x => x.id === +b.dataset.force); j.force = true; j.state = "queued"; run(); });
  root.querySelectorAll("[data-rmimp]").forEach(b => b.onclick = () => removeImport(+b.dataset.rmimp));
}

// Whole-page drop: files dropped anywhere on the Upload page are accepted.
export function enter() { addEventListener("dragover", prevent); addEventListener("drop", pageDrop); }
export function leave() { removeEventListener("dragover", prevent); removeEventListener("drop", pageDrop); }
const prevent = e => e.preventDefault();
const pageDrop = e => { e.preventDefault(); if (!e.target.closest("#drop") && e.dataTransfer?.files?.length) add([...e.dataTransfer.files]); };

function add(files) {
  const ok = files.filter(f => /\.(pdf|csv|xlsx?)$/i.test(f.name));
  const bad = files.length - ok.length;
  if (bad) toast(`${bad} file${bad > 1 ? "s" : ""} skipped: only PDF, Excel and CSV are supported.`, { error: true });
  ok.forEach(f => jobs.unshift({ id: ++seq, file: f, name: f.name, state: "queued" }));
  window.BL.rerender();
  run();
}

async function run() {
  if (busy) return;
  busy = true;
  try {
    let j;
    while ((j = jobs.slice().reverse().find(x => x.state === "queued"))) await process(j);
    await load();
  } finally { busy = false; window.BL.rerender(); }
}

async function process(j, password = "", retry = false) {
  j.state = "working"; window.BL.rerender();
  const fd = new FormData();
  fd.append("file", j.file, j.name);
  if (password) fd.append("password", password);
  if (j.force) fd.append("force", "true");
  try {
    const r = await api("POST", "/api/import", fd);
    if (r.status === "password") {
      j.state = "password"; window.BL.rerender();
      const pw = await askPassword(j.name, r.reason === "wrong" && retry);
      if (pw === null) { j.state = "skipped"; return; }
      return process(j, pw, true);
    }
    j.result = r;
    j.state = r.status === "already" ? "already" : "done";
    if (r.status === "ok") toast(`<b>${esc(j.name)}</b>: ${r.added} transactions added`);
  } catch (e) { j.state = "error"; j.error = e.message; }
}

function askPassword(name, wrong) {
  return new Promise(res => {
    const close = modal(`<form class="modal" autocomplete="off"><h3>This statement is locked</h3>
      <p>Enter the password for <b>${esc(name)}</b>. It is used once, in memory, and never saved.</p>
      <div class="f"><label for="pwi">Password</label><input class="inp" id="pwi" type="password" autocomplete="off" autofocus></div>
      ${wrong ? `<div class="err">That password didn't work. Try again.</div>` : ""}
      <div class="a"><button type="button" class="btn" data-skip>Skip this file</button><button class="btn ink">Unlock</button></div></form>`);
    $("#modal form").onsubmit = e => { e.preventDefault(); const v = $("#pwi").value; close(); res(v); };
    $("#modal [data-skip]").onclick = () => { close(); res(null); };
    // Escape closes the dialog: treat as skip
    const obs = new MutationObserver(() => { if (!$("#modal").innerHTML) { obs.disconnect(); res(null); } });
    obs.observe($("#modal"), { childList: true });
  });
}

async function removeImport(id) {
  const imp = S.imports.find(i => i.id === id);
  const ok = await confirmDialog({ title: `Remove “${esc(imp.file_name)}”?`, text: `Its ${imp.n} transactions (and your categorisation of them) are removed from the ledger. Your rules stay. You can undo this.`, yes: "Remove statement", no: "Keep", danger: true });
  if (!ok) return;
  try { const r = await api("DELETE", `/api/imports/${id}`); await load(); toast(`Removed ${r.removed} transactions`, { undo: true }); }
  catch (e) { fail(e); }
}
