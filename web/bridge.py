"""Runs the BankLedger FastAPI app inside the browser (Pyodide, in a Web Worker).

The page's fetch("/api/...") calls are handed to `handle()` here, which feeds them to the same ASGI app
the desktop version serves, so both versions share every line of the Python code.
The database lives in /data, which the worker keeps in the browser's own storage (IndexedDB).
"""
import asyncio
import os

os.environ.setdefault("BANKLEDGER_DATA", "/data")

# Pyodide has no threads. FastAPI runs plain `def` endpoints through anyio's thread pool: run them inline.
import anyio.to_thread  # noqa: E402


async def _run_inline(func, *args, abandon_on_cancel=False, cancellable=None, limiter=None):
    return func(*args)


anyio.to_thread.run_sync = _run_inline

from bankledger import db  # noqa: E402
from bankledger.app import app  # noqa: E402

db.init()


async def handle(method: str, url: str, headers: list, body: bytes):
    """One HTTP request through the ASGI app. Returns (status, [[name, value], ...], body bytes)."""
    path, _, query = url.partition("?")
    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
        "method": method.upper(), "scheme": "http", "path": path, "raw_path": path.encode(),
        "query_string": query.encode(), "root_path": "",
        "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in headers if k.lower() != "host"]
        + [(b"host", b"127.0.0.1")],
        "client": ("127.0.0.1", 0), "server": ("127.0.0.1", 80),
    }
    done = asyncio.Event()
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": bytes(body or b""), "more_body": False}
        await done.wait()
        return {"type": "http.disconnect"}

    status, out_headers, chunks = 500, [], []

    async def send(msg):
        nonlocal status
        if msg["type"] == "http.response.start":
            status = msg["status"]
            out_headers.extend([k.decode("latin-1"), v.decode("latin-1")] for k, v in msg.get("headers", []))
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))
            if not msg.get("more_body"):
                done.set()

    await app(scope, receive, send)
    done.set()
    return status, out_headers, b"".join(chunks)


def checkpoint():
    """Fold the write-ahead log into the database file before the worker copies /data to browser storage."""
    try:
        db.connect().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        pass
