// Browser edition: BankLedger's server runs inside this tab (worker.js), so the page's
// fetch("/api/...") calls are answered by it instead of the network. Nothing is uploaded anywhere.
(() => {
  const realFetch = window.fetch.bind(window);
  const pending = new Map();
  let seq = 0, worker = null, failed = null;

  const status = (html) => { const v = document.querySelector("#view .boot"); if (v) v.innerHTML = html; };

  const ready = new Promise((resolve, reject) => {
    const begin = () => {
      worker = new Worker("/worker.js?v=__BUILD__", { type: "module" });
      worker.onmessage = ({ data: m }) => {
        if (m.type === "progress") status(`<div>${m.stage}…<small>The first visit downloads about __SIZE__ MB; after that it opens from your browser's cache.</small></div>`);
        else if (m.type === "ready") resolve();
        else if (m.type === "failed") { failed = m.error; reject(new Error(m.error)); }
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
    // replace the whole page so the app's own "couldn't load" message can't cover this one
    document.body.innerHTML = `<div class="wrap empty" style="padding-top:18vh">
      <h2>${other ? "BankLedger is open in another tab" : "BankLedger couldn't start"}</h2>
      <p>${other ? "Use that tab, or close it and reload this one." : `Your browser said: ${String(failed || e.message).replace(/</g, "&lt;")}. Try the latest Chrome, Edge, Firefox or Safari.`}</p>
      <p><button class="btn acc" id="bootReload">Reload</button></p></div>`;
    document.querySelector("#bootReload").addEventListener("click", () => location.reload());
  });

  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});

  window.fetch = async (input, init) => {
    const req = new Request(input, init);
    const url = new URL(req.url);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return realFetch(input, init);
    // Desktop-only actions: there is no program to close or restart here.
    if (url.pathname === "/api/shutdown") return Response.json({ ok: true });
    if (url.pathname === "/api/restart") { setTimeout(() => location.reload(), 300); return Response.json({ ok: true }); }
    await ready;
    const body = req.method === "GET" || req.method === "HEAD" ? null : await req.arrayBuffer();
    const id = ++seq;
    return new Promise((resolve) => {
      pending.set(id, resolve);
      worker.postMessage({ type: "request", id, method: req.method, url: url.pathname + url.search, headers: [...req.headers], body }, body ? [body] : []);
    });
  };
})();
