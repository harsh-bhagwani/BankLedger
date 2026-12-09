// BankLedger's Python, running in this browser tab (Pyodide in a Web Worker).
// Requests come from boot.js; the database is kept in the browser's own storage (IndexedDB),
// so statements and passwords never leave this computer.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const PACKAGES = __PACKAGES__;          // filled in by tools/build_web.py
const LATER = __LATER__;                // needed only for locked PDFs: loaded right after the page opens
const CMAPS = __CMAPS__;                // CJK font maps for pdfminer, fetched only if a PDF uses one
const BUILD = "__BUILD__";

const say = (stage) => postMessage({ type: "progress", stage });
let py, bridge, saving = Promise.resolve();

const sync = (populate) => new Promise((res, rej) => py.FS.syncfs(populate, e => e ? rej(e) : res()));

async function start() {
  say("Starting Python");
  const zip = fetch(new URL(`./app.zip?v=${BUILD}`, import.meta.url)).then(r => r.ok ? r.arrayBuffer() : Promise.reject(new Error(`app.zip: ${r.status}`)));
  py = await loadPyodide({ indexURL: new URL("./pyodide/", import.meta.url).href });

  say("Opening your saved ledger");
  py.FS.mkdirTree("/data");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
  await sync(true);
  py.FS.mkdirTree("/usr/share/pdfminer");          // pdfminer looks here first (its CMAP_PATH default)
  for (const n of CMAPS) py.FS.createLazyFile("/usr/share/pdfminer", n, new URL(`./cmap/${n}`, import.meta.url).href, true, false);

  say("Loading the statement readers");
  await py.loadPackage(PACKAGES, { messageCallback: () => {} });
  py.unpackArchive(await zip, "zip", { extractDir: "/bl" });
  py.runPython("import sys; sys.path[:0] = ['/bl/pyshim', '/bl/vendor', '/bl']");

  say("Getting your ledger ready");
  bridge = py.pyimport("bridge");
  await persist();                     // first visit: keep the new database
}

function persist() {
  // one save at a time, in order
  saving = saving.then(async () => { bridge.checkpoint(); await sync(false); }).catch(e => console.error("Saving failed", e));
  return saving;
}

// After changes, hand the page a fresh copy of the ledger state; boot.js keeps it so the next visit can
// show the app at once, before Python has started.
let snapTimer = null;
function snapshot() {
  clearTimeout(snapTimer);
  snapTimer = setTimeout(async () => {
    try {
      const out = await bridge.handle("GET", "/api/state", py.toPy([]), null);
      const [status, , bytes] = out.toJs();
      out.destroy();
      if (status === 200) postMessage({ type: "state", text: new TextDecoder().decode(bytes) });
    } catch (e) { console.warn("Couldn't save the start-up copy", e); }
  }, 300);
}

const ready = start();
ready.then(() => postMessage({ type: "ready" }), e => postMessage({ type: "failed", error: String(e && e.message || e) }));

// Once the page is up, get the PDF reader ready in the background so the first PDF import doesn't wait for it.
const pdfReady = ready.then(() => new Promise(r => setTimeout(r, 1000)))
  .then(() => py.loadPackage(LATER, { messageCallback: () => {} }))
  .then(() => py.runPythonAsync("import pdfplumber, pdfminer.pdfdocument"))
  .catch(e => console.warn("PDF reader warm-up failed; it loads on first use instead", e));

onmessage = async ({ data: m }) => {
  if (m.type !== "request") return;
  try {
    await ready;
    if (m.url.startsWith("/api/import")) await pdfReady;
    const body = m.body ? py.toPy(new Uint8Array(m.body)) : null;
    const out = await bridge.handle(m.method, m.url, py.toPy(m.headers), body);
    body && body.destroy();
    const [status, headers, bytes] = out.toJs();
    out.destroy();
    const buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    if (m.method !== "GET") await persist();
    postMessage({ type: "response", id: m.id, status, headers, body: buf }, [buf]);
    if (m.method !== "GET") snapshot();
  } catch (e) {
    const buf = new TextEncoder().encode(JSON.stringify({ error: "Something went wrong inside BankLedger: " + String(e && e.message || e).split("\n").filter(Boolean).pop() })).buffer;
    postMessage({ type: "response", id: m.id, status: 500, headers: [["content-type", "application/json"]], body: buf }, [buf]);
  }
};
