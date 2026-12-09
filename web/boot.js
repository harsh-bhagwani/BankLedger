// Browser edition: BankLedger's server runs inside this tab (worker.js), so the page's
// fetch("/api/...") calls are answered by it instead of the network. Nothing is uploaded anywhere.
//
// Opening is instant: while Python starts (a few seconds), the page is drawn from the copy of the ledger
// saved at the end of the last visit (or, on a first visit, the empty starting ledger). Looking around
// works straight away; anything that changes data waits for Python, then the page checks it is current.
(() => {
  const BUILD = "__BUILD__";
  const realFetch = window.fetch.bind(window);
  const pending = new Map();
  let seq = 0, worker = null, failed = null, isReady = false, early = null, waiting = 0;

  // ---------------------------------------------------------------- start-up copy (IndexedDB)
  const kv = (mode, fn) => new Promise((res) => {
    const open = indexedDB.open("bankledger-boot", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("kv");
    open.onerror = () => res(null);
    open.onsuccess = () => {
      const tx = open.result.transaction("kv", mode), req = fn(tx.objectStore("kv"));
      tx.oncomplete = () => { res(req && req.result); open.result.close(); };
      tx.onerror = () => { res(null); open.result.close(); };
    };
  });
  const saveCopy = (text) => kv("readwrite", (s) => s.put({ build: BUILD, text }, "state"));
  // A copy from an older version of the site may not match the new code: then wait for Python instead.
  const copy = kv("readonly", (s) => s.get("state"))
    .then((c) => c ? (c.build === BUILD ? c.text : null) : realFetch(`/initial-state.json?v=${BUILD}`).then((r) => r.ok ? r.text() : null))
    .catch(() => null);

  // ---------------------------------------------------------------- "starting" chip
  const chip = document.createElement("div");
  chip.className = "bootchip";
  chip.setAttribute("role", "status");
  const showChip = () => {
    if (isReady || failed) return chip.remove();
    chip.innerHTML = waiting ? `<span class="spin"></span> One moment, finishing start-up…` : `<span class="spin"></span> Starting up · you can look around`;
    if (!chip.isConnected) document.body.appendChild(chip);
  };
  const style = document.createElement("style");
  style.textContent = `.bootchip{position:fixed;left:16px;bottom:16px;z-index:60;background:#0F172A;color:#fff;font-size:12.5px;padding:8px 14px;border-radius:999px;display:flex;gap:8px;align-items:center;box-shadow:0 8px 24px -8px rgba(15,23,42,.5)}
.bootchip .spin{width:12px;height:12px;border:2px solid rgba(255,255,255,.35);border-top-color:#fff;border-radius:50%;animation:bootspin .8s linear infinite}
@keyframes bootspin{to{transform:rotate(360deg)}}`;
  document.head.appendChild(style);

  const status = (html) => { const v = document.querySelector("#view .boot"); if (v) v.innerHTML = html; };

  // ---------------------------------------------------------------- the worker
  const ready = new Promise((resolve, reject) => {
    const begin = () => {
      worker = new Worker(`/worker.js?v=${BUILD}`, { type: "module" });
      worker.onmessage = ({ data: m }) => {
        if (m.type === "progress") status(`<div>${m.stage}…<small>The first visit downloads about __SIZE__ MB; after that it opens from your browser's cache.</small></div>`);
        else if (m.type === "ready") resolve();
        else if (m.type === "failed") { failed = m.error; reject(new Error(m.error)); }
        else if (m.type === "state") saveCopy(m.text);
        else if (m.type === "response") {
          const p = pending.get(m.id); pending.delete(m.id);
          p && p(new Response(m.status === 204 ? null : m.body, { status: m.status, headers: m.headers }));
        }
      };
      worker.onerror = (e) => { failed = e.message || "BankLedger couldn't start in this browser."; reject(new Error(failed)); };
    };
    // One tab at a time: two copies would overwrite each other's saved ledger.
    if (navigator.locks) {
      navigator.locks.request("bankledger", { ifAvailable: true }, (lock) => {
        if (!lock) { reject(new Error("other-tab")); return; }
        begin();
        return new Promise(() => {});      // hold the lock while this tab is open
      });
    } else begin();
  });

  ready.catch((e) => {
    const other = e.message === "other-tab";
    chip.remove();
    // replace the whole page so the app's own "couldn't load" message can't cover this one
    document.body.innerHTML = `<div class="wrap empty" style="padding-top:18vh">
      <h2>${other ? "BankLedger is open in another tab" : "BankLedger couldn't start"}</h2>
      <p>${other ? "Use that tab, or close it and reload this one." : `Your browser said: ${String(failed || e.message).replace(/</g, "&lt;")}. Try the latest Chrome, Edge, Firefox or Safari.`}</p>
      <p><button class="btn acc" id="bootReload">Reload</button></p></div>`;
    document.querySelector("#bootReload").addEventListener("click", () => location.reload());
  });

  ready.then(async () => {
    isReady = true;
    chip.remove();
    if (early === null) return;
    // The page was drawn from the saved copy: if the real ledger differs in any way, redraw from it.
    const fresh = await (await window.fetch("/api/state")).text();
    const same = (() => { try { return JSON.stringify(JSON.parse(fresh)) === JSON.stringify(JSON.parse(early)); } catch (e) { return false; } })();
    if (!same && window.BL && window.BL.refresh) window.BL.refresh().catch(() => location.reload());
  });

  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});

  const send = (req, url, body) => new Promise((resolve) => {
    const id = ++seq;
    pending.set(id, resolve);
    worker.postMessage({ type: "request", id, method: req.method, url: url.pathname + url.search, headers: [...req.headers], body }, body ? [body] : []);
  });

  window.fetch = async (input, init) => {
    const req = new Request(input, init);
    const url = new URL(req.url);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return realFetch(input, init);
    // Desktop-only actions: there is no program to close or restart here.
    if (url.pathname === "/api/shutdown") return Response.json({ ok: true });
    if (url.pathname === "/api/restart") { setTimeout(() => location.reload(), 300); return Response.json({ ok: true }); }
    if (!isReady) {
      // the site and its Python always come from the same build, so there is never an "update" to offer
      if (url.pathname === "/api/ping") return Response.json({ app: "bankledger-1", code: BUILD, current: BUILD });
      if (url.pathname === "/api/state" && req.method === "GET" && early === null) {
        const text = await copy;
        if (text !== null && !isReady) { early = text; showChip(); return new Response(text, { headers: { "content-type": "application/json" } }); }
      }
      waiting++; showChip();
      try { await ready; } finally { waiting--; }
    }
    const body = req.method === "GET" || req.method === "HEAD" ? null : await req.arrayBuffer();
    const res = await send(req, url, body);
    if (url.pathname === "/api/state" && req.method === "GET" && res.ok) res.clone().text().then(saveCopy);
    return res;
  };
})();
