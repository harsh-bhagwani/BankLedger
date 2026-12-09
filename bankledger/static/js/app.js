// BankLedger app shell: routing, header, global shortcuts, and a check that the running server is up to date.
import { $, S, esc, load, onChange, stats, undo, fail, modalOpen, typing } from "./core.js";
import * as upload from "./upload.js";
import * as review from "./review.js";
import * as categories from "./categories.js";
import * as exporter from "./export.js";
import * as analyse from "./analyse.js";
import * as settings from "./settings.js";
import { newSession } from "./session.js";

const VIEWS = { review, upload, export: exporter, analyse, categories, settings };
// Header: one entry for the whole statement workflow (add statements → categorise → export)
const NAV = [["review", "Review Bank Statement", ["review", "upload", "export"]], ["analyse", "Analyse"], ["categories", "Categories"], ["settings", "Settings"]];
const TITLES = { review: "Review", upload: "Add statements", export: "Export", analyse: "Analyse", categories: "Categories", settings: "Settings" };
let current = null;

function route() {
  const name = (location.hash.slice(2) || "").split("?")[0];
  if (VIEWS[name] && !(name === "review" && !S.txns.length)) return name;
  const to = S.txns.length ? "review" : "upload";
  // pin the address, so the upload results stay on screen after the first import instead of jumping away
  if (location.hash !== "#/" + to) history.replaceState(null, "", "#/" + to);
  return to;
}

export function go(name) {
  if (location.hash !== "#/" + name) location.hash = "#/" + name; else render();
}

function header() {
  const s = stats(), v = route();
  const todo = s.pending + s.auto;
  $("#toplinks").innerHTML = NAV.map(([id, l, also]) => {
    const on = (also || [id]).includes(v);
    const badge = id === "review" && todo ? `<span class="tbadge num" title="${todo} to review">${todo}</span>` : "";
    return `<a href="#/${id}" class="toplink" ${on ? 'aria-current="page"' : ""}>${l}${badge}</a>`;
  }).join("");
  const u = $("#undoBtn");
  u.disabled = !S.undo;
  u.title = S.undo ? `Undo: ${S.undo} (Ctrl+Z)` : "Nothing to undo";
  u.textContent = S.undo ? `↶ Undo ${S.undo.length > 22 ? S.undo.slice(0, 22) + "…" : S.undo}` : "↶ Undo";
}

function render() {
  if (!S.loaded) return;
  const name = route();
  const view = VIEWS[name];
  if (current !== name) { VIEWS[current]?.leave?.(); current = name; scrollTo(0, 0); view.enter?.(); }
  header();
  document.title = `BankLedger · ${TITLES[name]}`;
  const ae = document.activeElement;
  const keep = ae && ae.id && ae.closest("#view, #pal") ? { id: ae.id, start: ae.selectionStart, end: ae.selectionEnd } : null;
  $("#view").innerHTML = view.render();
  $("#pal").innerHTML = view.palette ? view.palette() : "";
  view.bind?.($("#view"));
  if (keep) {
    const el = document.getElementById(keep.id);
    if (el) { el.focus(); try { if (keep.start != null) el.setSelectionRange(keep.start, keep.end); } catch (e) {} }
  }
  view.after?.();
}

let pending = false;
export function rerender() { if (pending) return; pending = true; requestAnimationFrame(() => { pending = false; render(); }); }
onChange(rerender);
addEventListener("hashchange", render);

document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z" && !typing(e) && !modalOpen()) {
    e.preventDefault(); undo().catch(fail); return;
  }
  if (e.key === "Escape" && modalOpen()) { $("#modal").innerHTML = ""; return; }
  if (e.altKey && !e.ctrlKey && /^[1-4]$/.test(e.key)) {
    e.preventDefault(); go(["review", "analyse", "categories", "settings"][+e.key - 1]); return;
  }
  VIEWS[route()].onKey?.(e);
});
$("#undoBtn").addEventListener("click", () => undo().catch(fail));
$("#newSessBtn").addEventListener("click", () => newSession());

// Hand the router to views without circular-import timing issues.
window.BL = { go, rerender, refresh: () => load() };   // refresh: the browser edition reloads data once it is ready

// ------------------------------------------------------------------ out-of-date server
// The pages load fresh from disk, but a BankLedger started before an update still runs the old code.
async function outdated() {
  try {
    const p = await fetch("/api/ping", { cache: "no-store" }).then(r => r.json());
    return !p.code || p.code !== p.current;
  } catch (e) { return false; }
}
function showUpdate() {
  S.loaded = false;
  $("#pal").innerHTML = "";
  $("#toplinks").innerHTML = "";
  $(".hbtns").hidden = true;
  $("#view").innerHTML = `<div class="wrap empty upd"><h2>BankLedger was updated</h2>
    <p>Restart it once to use the new version. Your data is safe and nothing is lost.</p>
    <p style="margin-top:18px"><button class="btn acc" id="restartBtn">Restart BankLedger</button></p><p class="dim" id="updMsg" style="margin-top:12px"></p></div>`;
  $("#restartBtn").onclick = restart;
}
async function restart() {
  const btn = $("#restartBtn"), msg = $("#updMsg");
  btn.disabled = true; msg.textContent = "Restarting…";
  let r = null;
  try { r = await fetch("/api/restart", { method: "POST" }); } catch (e) {}
  if (!r || !r.ok) {
    // a copy from before self-restart existed: close it; the desktop shortcut starts the new one
    try { await fetch("/api/shutdown", { method: "POST" }); } catch (e) {}
    msg.innerHTML = "Almost done: double-click <b>BankLedger</b> on your desktop to open the new version.";
    return;
  }
  for (let i = 0; i < 80; i++) {
    await new Promise(res => setTimeout(res, 400));
    try {
      const p = await fetch("/api/ping", { cache: "no-store" }).then(x => x.json());
      if (p.code && p.code === p.current) { location.reload(); return; }
    } catch (e) {}
  }
  msg.innerHTML = "It is taking a while. Double-click <b>BankLedger</b> on your desktop to open it.";
  btn.disabled = false;
}
addEventListener("visibilitychange", async () => { if (document.visibilityState === "visible" && S.loaded && await outdated()) showUpdate(); });

outdated().then(old => old ? showUpdate() : load().then(render))
  .catch(e => { $("#view").innerHTML = `<div class="wrap empty"><h2>Couldn't load your data</h2><p>${esc(e.message)}</p></div>`; });
