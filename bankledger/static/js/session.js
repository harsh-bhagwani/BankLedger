// New session: offer to save the current session to a file, warn before skipping, then start empty.
// Categories and rules stay; transactions, statements, Analyse uploads, export history and undo steps go.
import { $, S, api, esc, load, toast, fail, modal, download } from "./core.js";

// A dialog whose buttons carry data-v; resolves with the clicked value, or "cancel" on Esc.
function ask(html) {
  return new Promise(res => {
    let done = false;
    const finish = v => { if (done) return; done = true; obs.disconnect(); close(); res(v); };
    const close = modal(html);
    const obs = new MutationObserver(() => { if (!$("#modal").innerHTML && !done) { done = true; obs.disconnect(); res("cancel"); } });
    obs.observe($("#modal"), { childList: true });
    $("#modal").querySelectorAll("[data-v]").forEach(b => b.onclick = () => finish(b.dataset.v));
    $("#modal [data-first]")?.focus();
  });
}

const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

export async function newSession() {
  const n = S.txns.length, f = S.imports.length;
  const what = n ? `${plural(n, "transaction")} from ${plural(f, "statement")}` : "no transactions";
  for (;;) {
    const v = await ask(`<div class="modal nsess"><h3>Start a new session?</h3>
      <p>The current session has <b>${what}</b>. Save it first, so you can open it again any time with <b>Settings → Restore from backup</b>.</p>
      <p class="dim">The new session starts empty: no transactions, statements, Analyse uploads, export history or undo steps. Your categories and rules stay, so suggestions keep working.</p>
      <div class="a"><button class="btn" data-v="cancel">Cancel</button><button class="btn danger" data-v="skip">Skip saving</button><button class="btn acc" data-v="save" data-first>Save and start new</button></div></div>`);
    if (v === "cancel") return;
    if (v === "save") return saveThenStart();
    const w = await ask(`<div class="modal nsess"><h3>⚠ Start without saving?</h3>
      <p class="warnbox">${n ? `Your <b>${what}</b>, all your review work on them` : "Everything in the current session"} and any files uploaded to Analyse will be <b>erased permanently</b>. No backup is kept and this can't be undone.</p>
      <div class="a"><button class="btn" data-v="back" data-first>Go back</button><button class="btn danger" data-v="erase">Erase and start new</button></div></div>`);
    if (w === "erase") return start();
    if (w === "cancel") return;
  }
}

async function saveThenStart() {
  try {
    const res = await api("GET", "/api/backup", undefined, { raw: true });
    const d = new Date(), p = x => String(x).padStart(2, "0");
    const name = `BankLedger-session-${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}.db`;
    download(await res.blob(), name);
    await start(`Saved <b>${esc(name)}</b> in your Downloads folder.`);
  } catch (e) { fail(e); }   // nothing is erased if saving failed
}

async function start(saved = "") {
  try {
    await api("POST", "/api/session/new");
    await load();
    window.BL.go("upload");
    toast(`${saved} New session started. Add a bank statement to begin.`.trim());
  } catch (e) { fail(e); }
}
