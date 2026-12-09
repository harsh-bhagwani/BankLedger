"""Start BankLedger and open it in the browser. If it is already running, just open the browser.

If the running copy is older than the code on disk, it is asked to close and this one takes over,
so double-clicking the shortcut always gives the latest version.

Run with:  pythonw -m bankledger      (no console window)
"""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

HOST, PORT = "127.0.0.1", int(os.environ.get("BANKLEDGER_PORT", "8765"))
URL = f"http://{HOST}:{PORT}/"


def running_info() -> dict | None:
    try:
        with urllib.request.urlopen(URL + "api/ping", timeout=1.5) as r:
            d = json.loads(r.read())
            return d if str(d.get("app", "")).startswith("bankledger") else None
    except Exception:
        return None


def already_running() -> bool:
    return running_info() is not None


def wait_port_free(seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if port_free():
            return True
        time.sleep(0.25)
    return port_free()


def replace_outdated(info: dict) -> None:
    """Ask an older running copy to close so this one can start."""
    try:
        req = urllib.request.Request(URL + "api/shutdown", data=b"", method="POST")
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass
    wait_port_free(10)


def port_free() -> bool:
    with socket.socket() as s:
        return s.connect_ex((HOST, PORT)) != 0


def open_when_ready():
    for _ in range(60):
        if already_running():
            webbrowser.open(URL)
            return
        time.sleep(0.25)


def _quiet_streams():
    """pythonw has no console: send any output to a small log file instead of crashing."""
    if sys.stdout is None or sys.stderr is None:
        from .db import DATA_DIR
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        log = open(DATA_DIR / "bankledger.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


def main():
    _quiet_streams()
    from .updates import code_hash
    info = running_info()
    if info:
        if info.get("code") == code_hash():
            if "--no-browser" not in sys.argv:
                webbrowser.open(URL)
            return
        replace_outdated(info)
    if "--wait-port" in sys.argv:
        wait_port_free(20)
    if not port_free():
        msg = (f"BankLedger couldn't start: port {PORT} on this computer is being used by another program.\n\n"
               "Close that program (or restart the computer) and open BankLedger again.")
        print(msg, file=sys.stderr)
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "BankLedger", 0x30)
        sys.exit(1)
    import uvicorn
    from .app import app
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, daemon=True).start()
    # log_config=None: pythonw has no console, so uvicorn must not touch stdout/stderr
    uvicorn.run(app, host=HOST, port=PORT, log_config=None, access_log=False)


if __name__ == "__main__":
    main()
