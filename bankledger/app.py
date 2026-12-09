"""FastAPI app: JSON API + the static single-page frontend. Listens on 127.0.0.1 only."""
from __future__ import annotations

import io
import os
import sqlite3
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import analysis as A, db, services as S
from .updates import code_hash
from .parsers import ParseError, PasswordRequired

STATIC = Path(__file__).parent / "static"
APP_ID = "bankledger-1"
CODE = code_hash()          # the code this process started with
MAX_UPLOAD = 40 * 1024 * 1024

@asynccontextmanager
async def lifespan(_app):
    db.init()
    yield


app = FastAPI(title="BankLedger", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def local_only(request: Request, call_next):
    # Refuse requests whose Host isn't this machine (blocks DNS-rebinding from web pages).
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ("127.0.0.1", "localhost", "testserver"):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.exception_handler(S.UserError)
async def _user_error(_, e):
    return JSONResponse({"error": str(e)}, status_code=400)


@app.exception_handler(ParseError)
async def _parse_error(_, e):
    return JSONResponse({"error": str(e)}, status_code=422)


def changed(result: dict) -> dict:
    """Mutation response: the result, the rows that changed and the label Undo would reverse."""
    return {"result": result, "txns": S.get_txns(result.get("changed", [])), "undo": db.can_undo()}


# ------------------------------------------------------------------ state
@app.get("/api/ping")
def ping():
    return {"app": APP_ID, "code": CODE, "current": code_hash()}


@app.get("/api/state")
def state():
    return {"txns": S.transactions(), "categories": S.categories(), "rules": S.rules(), "settings": S.settings(),
            "imports": S.list_imports(), "undo": db.can_undo()}


@app.post("/api/undo")
def undo():
    label = db.undo()
    return {"undone": label, "undo": db.can_undo()}


# ------------------------------------------------------------------ import
@app.post("/api/import")
async def import_file(file: UploadFile = File(...), password: str = Form(""), force: bool = Form(False)):
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise S.UserError("File is larger than 40 MB.")
    if not data:
        raise S.UserError("File is empty.")
    try:
        return S.import_file(file.filename or "statement", data, password or None, force)
    except PasswordRequired as e:
        return {"status": "password", "reason": str(e), "file": file.filename}
    finally:
        password = None  # never kept


@app.delete("/api/imports/{import_id}")
def delete_import(import_id: int):
    return {"removed": S.delete_import(import_id), "undo": db.can_undo()}


# ------------------------------------------------------------------ transactions
@app.post("/api/txns/categorise")
def categorise(body: dict):
    return changed(S.categorise(body["ids"], int(body["category_id"]), body.get("similar", True), body.get("remember", True)))


@app.post("/api/txns/confirm")
def confirm(body: dict):
    return changed(S.confirm(body["ids"]))


@app.post("/api/txns/uncategorise")
def uncategorise(body: dict):
    return changed(S.uncategorise(body["ids"]))


@app.post("/api/txns/nature")
def nature(body: dict):
    return changed(S.set_nature(body["ids"], body["nature"]))


@app.post("/api/txns/tag")
def tag(body: dict):
    return changed(S.toggle_tag(body["ids"], body["tag"]))


@app.post("/api/txns/exclude")
def exclude(body: dict):
    return changed(S.set_excluded(body["ids"], bool(body.get("excluded", True))))


@app.patch("/api/txns/{txn_id}")
def edit(txn_id: int, body: dict):
    return changed(S.edit(txn_id, body))


@app.post("/api/txns/{txn_id}/resolve")
def resolve(txn_id: int, body: dict):
    return changed(S.resolve_flag(txn_id, body["flag"]))


# ------------------------------------------------------------------ categories & rules
@app.post("/api/categories")
def add_category(body: dict):
    return {"category": S.add_category(body.get("name", ""), body.get("type", "expense"), body.get("key", "")), "undo": db.can_undo()}


@app.patch("/api/categories/{cid}")
def update_category(cid: int, body: dict):
    S.update_category(cid, body.get("name"), body.get("type"), body.get("key"))
    return {"ok": True, "undo": db.can_undo()}


@app.post("/api/categories/{cid}/merge")
def merge(cid: int, body: dict):
    return {"result": S.merge_categories(cid, int(body["into"])), "undo": db.can_undo()}


@app.delete("/api/categories/{cid}")
def delete_category(cid: int):
    S.delete_category(cid)
    return {"ok": True, "undo": db.can_undo()}


@app.post("/api/rules")
def add_rule(body: dict):
    return {"result": S.add_rule(body.get("match", "keyword"), body.get("value", ""), int(body["category_id"])), "undo": db.can_undo()}


@app.delete("/api/rules/{rid}")
def delete_rule(rid: int):
    S.delete_rule(rid)
    return {"ok": True, "undo": db.can_undo()}


@app.post("/api/rules/reapply")
def reapply():
    return {"result": S.reapply_rules(), "undo": db.can_undo()}


@app.put("/api/settings")
def save_settings(body: dict):
    S.save_settings(body.get("columns"), body.get("tags"))
    return {"settings": S.settings(), "undo": db.can_undo()}


# ------------------------------------------------------------------ export
def _rows(q: dict):
    return S.export_rows(q.get("scope", "new"), bool(q.get("include_unreviewed")), q.get("date_from") or None,
                         q.get("date_to") or None, q.get("account") or None)


@app.post("/api/export/preview")
def export_preview(body: dict):
    rows, cols = _rows(body), S.settings()["columns"]
    return {"columns": cols, "rows": S.public_rows(rows[:300], cols), "count": len(rows),
            "debit": round(sum(r["Debit"] or 0 for r in rows), 2), "credit": round(sum(r["Credit"] or 0 for r in rows), 2)}


@app.post("/api/export/file")
def export_file(body: dict):
    rows, cols = _rows(body), S.settings()["columns"]
    fmt = body.get("format", "xlsx")
    data = S.to_xlsx(rows, cols) if fmt == "xlsx" else S.to_csv(rows, cols)
    if body.get("mark", True):
        S.mark_exported([r["_id"] for r in rows], len(rows))
    import datetime as dt
    name = f"BankLedger_{dt.date.today():%Y-%m-%d}.{fmt}"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if fmt == "xlsx" else "text/csv"
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Rows": str(len(rows))})


@app.post("/api/export/tsv")
def export_tsv(body: dict):
    rows, cols = _rows(body), S.settings()["columns"]
    if body.get("mark", True):
        S.mark_exported([r["_id"] for r in rows], len(rows))
    return {"text": S.to_tsv(rows, cols), "count": len(rows), "ids": [r["_id"] for r in rows], "undo": db.can_undo()}


@app.post("/api/export/mark")
def export_mark(body: dict):
    ids = [int(i) for i in body.get("ids", [])]
    S.mark_exported(ids, len(ids))
    return {"ok": True, "undo": db.can_undo()}


# ------------------------------------------------------------------ analyse (kept apart from the ledger)
@app.get("/api/analyse")
def analyse(source: str = "auto", view: str = "month", period: str = ""):
    return A.analyse(source, view, period or None)


@app.post("/api/analyse/upload")
async def analyse_upload(file: UploadFile = File(...)):
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise S.UserError("File is larger than 40 MB.")
    return A.upload(file.filename or "export.xlsx", data)


@app.delete("/api/analyse")
def analyse_clear():
    A.clear()
    return {"ok": True}


# ------------------------------------------------------------------ backup, quit

@app.get("/api/backup")
def backup():
    import datetime as dt
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    dest = sqlite3.connect(tmp)
    db.connect().backup(dest)
    dest.close()
    data = Path(tmp).read_bytes()
    os.remove(tmp)
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="BankLedger-backup-{dt.date.today():%Y-%m-%d}.db"'})


@app.post("/api/restore")
async def restore(file: UploadFile = File(...)):
    data = await file.read()
    if not data.startswith(b"SQLite format 3"):
        raise S.UserError("That isn't a BankLedger backup file.")
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.write(fd, data)
    os.close(fd)
    src = sqlite3.connect(tmp)
    try:
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"transactions", "categories", "rules"} <= tables:
            raise S.UserError("That isn't a BankLedger backup file.")
        # keep a safety copy of the current data first
        safety = db.DATA_DIR / "before-restore.db"
        cur = sqlite3.connect(safety)
        db.connect().backup(cur)
        cur.close()
        src.backup(db.connect())
    finally:
        src.close()
        os.remove(tmp)
    db.init()
    return {"ok": True}


@app.post("/api/session/new")
def new_session():
    return S.new_session()


@app.post("/api/shutdown")
def shutdown():
    threading.Timer(0.4, lambda: os._exit(0)).start()
    return {"ok": True}


@app.post("/api/restart")
def restart():
    """Start a fresh copy (it waits for this one to let go of the port), then close this one."""
    import subprocess
    import sys
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0     # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([sys.executable, "-m", "bankledger", "--no-browser", "--wait-port"], cwd=str(Path(__file__).resolve().parents[1]),
                     creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Timer(0.6, lambda: os._exit(0)).start()
    return {"ok": True}


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
