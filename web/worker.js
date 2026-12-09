// BankLedger's Python, running in this browser tab (Pyodide in a Web Worker).
// Requests come from boot.js; the database is kept in the browser's own storage (IndexedDB),
// so statements and passwords never leave this computer.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const PACKAGES = __PACKAGES__;          // filled in by tools/build_web.py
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

const ready = start();
ready.then(() => postMessage({ type: "ready" }), e => postMessage({ type: "failed", error: String(e && e.message || e) }));

onmessage = async ({ data: m }) => {
  if (m.type !== "request") return;
  try {
    await ready;
    const body = m.body ? py.toPy(new Uint8Array(m.body)) : null;
    const out = await bridge.handle(m.method, m.url, py.toPy(m.headers), body);
    body && body.destroy();
    const [status, headers, bytes] = out.toJs();
    out.destroy();
    const buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    if (m.method !== "GET") await persist();
    postMessage({ type: "response", id: m.id, status, headers, body: buf }, [buf]);
  } catch (e) {
    const buf = new TextEncoder().encode(JSON.stringify({ error: "Something went wrong inside BankLedger: " + String(e && e.message || e).split("\n").filter(Boolean).pop() })).buffer;
    postMessage({ type: "response", id: m.id, status: 500, headers: [["content-type", "application/json"]], body: buf }, [buf]);
  }
};
