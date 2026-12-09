"""Notice when BankLedger's code changed on disk while an older copy is still running."""
from __future__ import annotations

import hashlib
from pathlib import Path

PKG = Path(__file__).resolve().parent


def code_hash() -> str:
    """Fingerprint of the Python code, so a running copy can tell it is out of date."""
    h = hashlib.sha1()
    for p in sorted(PKG.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        h.update(p.relative_to(PKG).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:12]
