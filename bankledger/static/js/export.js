// Export: choose rows and columns, preview as a sheet, download Excel/CSV or copy for pasting into Excel.
import { $, S, api, esc, inr, load, stats, toast, fail, download, copyText } from "./core.js";

const X = { scope: "new", include_unreviewed: false, date_from: "", date_to: "", account: "", fmt: "xlsx", mark: true };
let P = null, key = "", loading = false;

function q() { return { scope: X.scope, include_unreviewed: X.include_unreviewed, date_from: X.date_from, date_to: X.date_to, account: X.account }; }

async function refresh(force = false) {
  const k = JSON.stringify([q(), S.settings.columns, S.txns.length, S.undo]);
  if (!force && k === key) return;
  key = k; loading = true;
  try { P = await api("POST", "/api/export/preview", q()); } catch (e) { fail(e); }
  loading = false; window.BL.rerender();
}

export function enter() { key = ""; }

export function render() {
  queueMicrotask(() => refresh());
  const s = stats(), cols = S.settings.columns || [], all = S.settings.all_columns || [];
  const ordered = [...cols, ...all.filter(c => !cols.includes(c))];
  const accounts = [...new Set(S.txns.map(t => t.account))].sort();
  const n = P ? P.count : 0;
  const last = S.settings.last_export;
  return `<div class="wrap"><a class="back" href="#/review">← Back to review</a><div class="head"><div><div class="eyebrow">Review Bank Statement</div><h1>Export to your workbook</h1>
    <p class="lede">The same columns in the same order every time. <b>Amount</b> follows your convention: expenses (debits) positive, income (credits) negative.</p></div></div>
  <div class="kpis"><div><small>Rows selected</small><b class="num">${n}</b><em>${X.scope === "new" ? "not exported before" : "including exported"}</em></div>
    <div><small>Debits</small><b class="num">${inr(P ? P.debit : 0, { decimals: false })}</b><em>in this export</em></div>
    <div><small>Credits</small><b class="num pos">${inr(P ? P.credit : 0, { decimals: false })}</b><em>in this export</em></div>
    <div><small>Still to review</small><b class="num" style="color:${s.pending + s.auto ? "var(--warn)" : "var(--pos)"}">${s.pending + s.auto}</b><em>${s.pending + s.auto ? `<a class="link" href="#/review">review first</a>` : "all reviewed"}</em></div></div>
  <div class="exgrid">
    <div class="paper sheet">${!P ? `<div class="empty">Preparing preview…</div>` : n ? `<table><thead><tr><th class="rn"></th>${P.columns.map((c, i) => `<th>${colLetter(i)} · ${esc(c)}</th>`).join("")}</tr></thead><tbody>
      ${P.rows.map((r, i) => `<tr><td class="rn">${i + 2}</td>${r.map((v, j) => cell(P.columns[j], v)).join("")}</tr>`).join("")}
      ${n > P.rows.length ? `<tr><td class="rn">…</td><td colspan="${P.columns.length}" class="dim">${n - P.rows.length} more rows in the file</td></tr>` : ""}</tbody></table>`
      : `<div class="empty"><h2>Nothing to export</h2><p>${X.scope === "new" && s.reviewed ? "Everything reviewed has already been exported. Choose “All reviewed” to export again." : "Review transactions first, or tick Include unreviewed."}</p>${s.pending + s.auto ? `<p style="margin-top:14px"><a class="btn acc" href="#/review">Review ${s.pending + s.auto} transaction${s.pending + s.auto === 1 ? "" : "s"} →</a></p>` : ""}</div>`}</div>
    <div class="paper opts">
      <div class="exacts">
        <button class="btn acc" id="dl" ${n && !loading ? "" : "disabled"}>Download ${X.fmt === "xlsx" ? "Excel" : "CSV"} · ${n} row${n === 1 ? "" : "s"}</button>
        <button class="btn" id="copy" ${n && !loading ? "" : "disabled"}>Copy to clipboard</button>
        <label class="opt"><input type="checkbox" id="mark" ${X.mark ? "checked" : ""}>Mark these rows as exported</label>
        <p class="dim" style="font-size:12px">${last ? `Last export: ${esc(last.at)} · ${last.count} rows.` : "Nothing exported yet."} Copied rows paste straight into Excel with <kbd>Ctrl V</kbd>.</p>
      </div>
      <h4>Rows</h4>
      <label class="opt"><input type="radio" name="scope" value="new" ${X.scope === "new" ? "checked" : ""}>New since last export</label>
      <label class="opt"><input type="radio" name="scope" value="all" ${X.scope === "all" ? "checked" : ""}>All reviewed (re-export)</label>
      <label class="opt"><input type="checkbox" id="unrev" ${X.include_unreviewed ? "checked" : ""}>Include unreviewed<span class="n num">${s.pending + s.auto}</span></label>
      <h4>Filter</h4>
      <div class="dates"><div class="f" style="margin:0"><label for="df">From</label><input class="inp" type="date" id="df" value="${X.date_from}"></div><div class="f" style="margin:0"><label for="dt">To</label><input class="inp" type="date" id="dt" value="${X.date_to}"></div></div>
      <select class="inp" id="acc" style="margin-top:8px" aria-label="Account"><option value="">All accounts</option>${accounts.map(a => `<option ${a === X.account ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>
      <h4>Format</h4>
      <div class="segs"><button data-fmt="xlsx" aria-pressed="${X.fmt === "xlsx"}">Excel (.xlsx)</button><button data-fmt="csv" aria-pressed="${X.fmt === "csv"}">CSV</button></div>
      <h4>Columns <span style="text-transform:none;letter-spacing:0;font-weight:500">· order is saved</span></h4>
      ${ordered.map(c => { const on = cols.includes(c); return `<div class="colrow ${on ? "" : "off"}"><input type="checkbox" data-col="${esc(c)}" ${on ? "checked" : ""} id="col-${esc(c.replace(/\s/g, ""))}"><span><label for="col-${esc(c.replace(/\s/g, ""))}">${esc(c)}</label>${c === "Amount" ? ' <small class="dim">Dr + / Cr −</small>' : ""}</span>
        ${on ? `<button data-up="${esc(c)}" aria-label="Move ${esc(c)} up">↑</button><button data-down="${esc(c)}" aria-label="Move ${esc(c)} down">↓</button>` : ""}</div>`; }).join("")}
    </div></div></div>`;
}

const colLetter = i => (i >= 26 ? String.fromCharCode(64 + Math.floor(i / 26)) : "") + String.fromCharCode(65 + (i % 26));
function cell(col, v) {
  if (["Amount", "Debit", "Credit", "Balance"].includes(col)) return `<td class="n num" style="${col === "Amount" && v < 0 ? "color:var(--pos)" : ""}">${v == null ? "" : inr(v, { symbol: false })}</td>`;
  return `<td title="${esc(v)}">${esc(v)}</td>`;
}

async function saveColumns(cols) {
  try { const r = await api("PUT", "/api/settings", { columns: cols }); S.settings = r.settings; S.undo = r.undo; key = ""; window.BL.rerender(); }
  catch (e) { fail(e); }
}

export function bind(root) {
  root.onchange = e => {
    const t = e.target;
    if (t.name === "scope") X.scope = t.value;
    else if (t.id === "unrev") X.include_unreviewed = t.checked;
    else if (t.id === "df") X.date_from = t.value;
    else if (t.id === "dt") X.date_to = t.value;
    else if (t.id === "acc") X.account = t.value;
    else if (t.id === "mark") { X.mark = t.checked; return; }
    else if (t.dataset.col) {
      const c = t.dataset.col, cols = S.settings.columns.slice();
      saveColumns(t.checked ? [...cols, c] : cols.filter(x => x !== c)); return;
    } else return;
    refresh(true);
  };
  root.onclick = async e => {
    const b = e.target.closest("button"); if (!b) return;
    const d = b.dataset;
    if (d.fmt) { X.fmt = d.fmt; window.BL.rerender(); return; }
    if (d.up || d.down) {
      const c = d.up || d.down, cols = S.settings.columns.slice(), i = cols.indexOf(c), j = i + (d.up ? -1 : 1);
      if (j < 0 || j >= cols.length) return;
      [cols[i], cols[j]] = [cols[j], cols[i]]; saveColumns(cols); return;
    }
    if (b.id === "dl") {
      b.disabled = true;
      try {
        const res = await api("POST", "/api/export/file", { ...q(), format: X.fmt, mark: X.mark }, { raw: true });
        const name = (res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || `BankLedger.${X.fmt}`;
        download(await res.blob(), name);
        const rows = res.headers.get("X-Rows");
        await load(); key = "";
        toast(`Downloaded <b>${esc(name)}</b> · ${rows} rows${X.mark ? " marked as exported" : ""}`, { undo: X.mark });
      } catch (err) { fail(err); }
      return;
    }
    if (b.id === "copy") {
      b.disabled = true;
      try {
        const r = await api("POST", "/api/export/tsv", { ...q(), mark: false });
        const ok = await copyText(r.text);
        if (!ok) throw new Error("The clipboard isn't available. Use Download instead.");
        if (X.mark) await api("POST", "/api/export/mark", { ids: r.ids });
        await load(); key = "";
        toast(`Copied <b>${r.count} rows</b> with headers · paste into Excel with Ctrl+V`, { undo: X.mark });
      } catch (err) { fail(err); }
    }
  };
}
