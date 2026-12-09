// Settings: backup & restore, keyboard reference, quit.
import { $, S, api, esc, load, toast, fail, confirmDialog, download } from "./core.js";
import { newSession } from "./session.js";

export function render() {
  return `<div class="wrap"><div class="eyebrow">Settings</div><h1>Settings & data</h1>
  <p class="lede">All your data lives in one file on this computer: <code>data\\bankledger.db</code> inside the BankLedger folder. Nothing is sent anywhere.</p>
  <div class="setgrid"><div class="setcol">
    <div class="paper card"><h3>Backup & restore</h3><p class="muted" style="font-size:12.5px">A backup is a single file with every transaction, category, rule and setting. Keep a copy on a pen drive or cloud folder of your choice.</p>
      <div class="row" style="margin-top:14px"><button class="btn ink" id="backup">Download backup</button><button class="btn" id="restoreBtn">Restore from backup…</button><input type="file" id="restoreIn" accept=".db" hidden></div>
      <p class="dim" style="font-size:12px;margin-top:10px">Restoring replaces your current data. A safety copy of the current data is saved first as <code>data\\before-restore.db</code>.</p></div>
    <div class="paper card"><h3>New session</h3><p class="muted" style="font-size:12.5px">Start with an empty ledger. You can save the current session to a file first and open it again later with Restore. Your categories and rules stay.</p>
      <div class="row" style="margin-top:14px"><button class="btn" id="newSess">＋ Start a new session</button></div></div>
    <div class="paper card"><h3>Close BankLedger</h3><p class="muted" style="font-size:12.5px">BankLedger runs quietly in the background while you use it. Close it here when you're done. Open it again any time from the desktop shortcut.</p>
      <div class="row" style="margin-top:14px"><button class="btn" id="quit">Close BankLedger</button></div></div></div>
    <div class="paper card"><h3>Keyboard shortcuts</h3><div class="keys">
      <kbd>A–Z</kbd><span>Apply a category by its key (set on the Categories page) to this and similar transactions</span>
      <kbd>Shift</kbd><span>+ letter: apply to this row only, without remembering the payee</span>
      <kbd>Enter</kbd><span>Accept the suggested category / confirm selection</span>
      <kbd>↑ ↓</kbd><span>Move between transactions (<kbd>Shift</kbd> extends selection)</span>
      <kbd>Space</kbd><span>Select / unselect and move down</span>
      <kbd>Ctrl A</kbd><span>Select everything in the current view</span>
      <kbd>1–2</kbd><span>Nature: Regular or Exceptional</span>
      <kbd>/</kbd><span>Filter categories by name, <kbd>Enter</kbd> applies the first match</span>
      <kbd>F2</kbd><span>Edit the transaction</span>
      <kbd>Del</kbd><span>Exclude / include (e.g. duplicates)</span>
      <kbd>Ctrl Z</kbd><span>Undo the last action (any action, repeatedly)</span>
      <kbd>← →</kbd><span>One by one: back / skip · Analyse: previous / next period</span>
      <kbd>Esc</kbd><span>Close a dialog, or go from One by one back to the table</span>
      <kbd>Alt 1–4</kbd><span>Review Bank Statement, Analyse, Categories, Settings</span></div></div>
  </div></div>`;
}

export function bind(root) {
  root.onclick = async e => {
    const b = e.target.closest("button"); if (!b) return;
    try {
      if (b.id === "backup") {
        const res = await api("GET", "/api/backup", undefined, { raw: true });
        const name = (res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || "BankLedger-backup.db";
        download(await res.blob(), name); toast(`Backup saved as <b>${esc(name)}</b> in your Downloads folder`); return;
      }
      if (b.id === "restoreBtn") { $("#restoreIn").click(); return; }
      if (b.id === "newSess") { newSession(); return; }
      if (b.id === "quit") {
        if (!await confirmDialog({ title: "Close BankLedger?", text: "Your work is already saved. Open it again from the desktop shortcut.", yes: "Close BankLedger", no: "Keep open" })) return;
        await api("POST", "/api/shutdown");
        document.body.innerHTML = `<div class="wrap empty" style="padding-top:20vh"><h2>BankLedger is closed</h2><p>Your data is saved. You can close this tab.</p></div>`;
      }
    } catch (err) { fail(err); }
  };
  root.onchange = async e => {
    if (e.target.id !== "restoreIn" || !e.target.files.length) return;
    const f = e.target.files[0];
    if (!await confirmDialog({ title: "Restore this backup?", text: `Your current data is replaced with <b>${esc(f.name)}</b>. A safety copy of the current data is kept as data\\before-restore.db.`, yes: "Restore backup", no: "Cancel", danger: true })) { e.target.value = ""; return; }
    const fd = new FormData(); fd.append("file", f);
    try { await api("POST", "/api/restore", fd); await load(); toast("Backup restored"); } catch (err) { fail(err); }
    e.target.value = "";
  };
}
