"""Build the browser edition of BankLedger into dist/ (what Netlify publishes).

    python tools/build_web.py            # build dist/
    python tools/build_web.py --serve    # build, then serve it on http://localhost:8770 to try it

The same Python code runs in the browser through Pyodide (Python compiled to WebAssembly), inside a
Web Worker. Pyodide and every library are copied into dist/, so the site loads nothing from other
servers, and statements, passwords and the ledger never leave the visitor's browser.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import http.server
import importlib._bootstrap_external as _bx
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB, DIST, CACHE = ROOT / "web", ROOT / "dist", ROOT / "build"

PYODIDE = "314.0.8"
PYODIDE_URL = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/"
PYODIDE_CORE = {   # sha256 of the official release files
    "pyodide.mjs": "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70",
    "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
    "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
    "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}
PYODIDE_PACKAGES = ["pydantic", "pycryptodome", "charset-normalizer"]   # compiled ones, built by Pyodide
KEEP_SOURCE = {"anyio"}       # reads its own source at import (to set up lazy imports), so it can't go bytecode-only
LATER = ["pycryptodome"]      # only locked PDFs need it: loaded just after the page opens, not before

HEADERS = """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  X-Frame-Options: DENY
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  Content-Security-Policy: default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'
/pyodide/*
  Cache-Control: public, max-age=31536000, immutable
"""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(url: str, dest: Path, digest: str | None) -> bytes:
    """Download once into build/, checking the file's sha256."""
    if dest.exists() and (digest is None or sha256(dest.read_bytes()) == digest):
        return dest.read_bytes()
    print("  downloading", url.rsplit("/", 1)[-1])
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    if digest and sha256(data) != digest:
        raise SystemExit(f"Checksum mismatch for {url}; refusing to use it.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return data


def pyodide_files() -> tuple[list[str], list[Path]]:
    """Copy the Pyodide runtime and the packages BankLedger needs into dist/pyodide/.
    Returns the compiled packages the worker loads, and the pure-Python wheels, which go into app.zip
    precompiled instead (Pyodide's own copies carry no bytecode and would be recompiled on every visit)."""
    out, cache = DIST / "pyodide", CACHE / f"pyodide-{PYODIDE}"
    out.mkdir(parents=True)
    for name, digest in PYODIDE_CORE.items():
        (out / name).write_bytes(fetch(PYODIDE_URL + name, cache / name, digest))
    lock = json.loads((out / "pyodide-lock.json").read_text(encoding="utf-8"))["packages"]
    need, todo = set(), list(PYODIDE_PACKAGES)
    while todo:
        name = todo.pop().lower().replace("_", "-")
        if name in need:
            continue
        need.add(name)
        todo += lock[name]["depends"]
    compiled, pure = [], []
    for name in sorted(need):
        p = lock[name]
        (out / p["file_name"]).write_bytes(fetch(PYODIDE_URL + p["file_name"], cache / p["file_name"], p["sha256"]))
        if p["file_name"].endswith("-none-any.whl"):
            pure.append(cache / p["file_name"])
        else:
            compiled.append(name)
    print(f"  Pyodide {PYODIDE} with", ", ".join(sorted(need)))
    return compiled, pure


class Bundle:
    """Writes modules into the zip as ready-made bytecode when this Python matches Pyodide's, so the browser
    skips compiling ~600 modules on every visit. Libraries ship as bytecode only (half the download);
    BankLedger's own code keeps its source too, for readable error messages."""

    def __init__(self, z: zipfile.ZipFile, python: str):
        self.z, self.compile = z, sys.version_info[:2] == tuple(int(x) for x in python.split(".")[:2])
        self.compiled, self.names = 0, set()

    def add(self, arcname: str, data: bytes, source: bool = False) -> None:
        self.names.add(arcname)
        code = None
        if self.compile and arcname.endswith(".py"):
            try:
                code = compile(data, "/bl/" + arcname, "exec", dont_inherit=True)
            except (SyntaxError, ValueError):
                pass
        if code is None:
            self.z.writestr(arcname, data)
            return
        self.compiled += 1
        pyc = _bx._code_to_hash_pyc(code, importlib.util.source_hash(data), checked=False)
        if source:
            folder, _, name = arcname.rpartition("/")
            self.z.writestr(arcname, data)
            self.z.writestr(f"{folder}/__pycache__/{name[:-3]}.{sys.implementation.cache_tag}.pyc".lstrip("/"), pyc)
        else:
            self.z.writestr(arcname[:-3] + ".pyc", pyc)     # sourceless module


def app_zip(extra_wheels: list[Path]) -> list[str]:
    """app.zip: the bankledger package, the bridge, the AES stand-in and the pure-Python libraries."""
    python = json.loads((DIST / "pyodide" / "pyodide-lock.json").read_text(encoding="utf-8"))["info"]["python"]
    wheels = CACHE / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--no-deps", "--only-binary=:all:",
                    "--dest", str(wheels), "-r", str(WEB / "requirements-web.txt")], check=True)
    pins = {line.split("==")[0].lower().replace("-", "_").replace(".", "_"): line.split("==")[1]
            for line in (WEB / "requirements-web.txt").read_text().splitlines() if "==" in line}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        b = Bundle(z, python)
        for f in sorted((ROOT / "bankledger").rglob("*.py")):
            b.add(f.relative_to(ROOT).as_posix(), f.read_bytes(), source=True)
        z.writestr("bankledger/static/.keep", "")     # app.py mounts this folder; the site serves the real files
        b.add("bridge.py", (WEB / "bridge.py").read_bytes(), source=True)
        for f in sorted((WEB / "pyshim").rglob("*.py")):
            b.add("pyshim/" + f.relative_to(WEB / "pyshim").as_posix(), f.read_bytes(), source=True)
        used, cmaps = 0, []
        for whl in sorted(wheels.glob("*.whl")):
            name, version = whl.name.split("-")[:2]
            if pins.get(name.lower().replace(".", "_")) != version:
                continue          # an older pin left in the cache
            used += 1
            with zipfile.ZipFile(whl) as w:
                for item in w.infolist():
                    if item.is_dir() or any(x in item.filename for x in (".dist-info/", ".data/", "/.agents/")):
                        continue
                    if item.filename.startswith("pdfminer/cmap/"):
                        # 6 MB of Chinese/Japanese/Korean font maps: served as separate files that the worker
                        # fetches only if a PDF actually uses one
                        cmaps.append(item.filename.rsplit("/", 1)[1])
                        (DIST / "cmap").mkdir(exist_ok=True)
                        (DIST / "cmap" / cmaps[-1]).write_bytes(w.read(item))
                        continue
                    b.add("vendor/" + item.filename, w.read(item), source=item.filename.split("/")[0] in KEEP_SOURCE)
        ours = {n.split("/")[1] for n in b.names if n.startswith("vendor/")}
        for whl in extra_wheels:          # Pyodide's pure-Python packages, unless a pinned copy is already in
            with zipfile.ZipFile(whl) as w:
                items = [i for i in w.infolist() if not i.is_dir() and ".dist-info/" not in i.filename]
                if any(i.filename.split("/")[0] in ours for i in items):
                    continue
                for item in items:
                    b.add("vendor/" + item.filename, w.read(item))
    if used != len(pins):
        raise SystemExit(f"Expected {len(pins)} libraries, found {used} in {wheels}.")
    (DIST / "app.zip").write_bytes(buf.getvalue())
    print(f"  {used} libraries; " + (f"{b.compiled} modules precompiled for Python {python}" if b.compile else
          f"no precompiled bytecode (build with Python {python[:4]} for a faster start)"))
    return sorted(cmaps)


def initial_state() -> None:
    """initial-state.json: what /api/state returns for a brand-new ledger, so a first visit can draw the page
    before Python has started in the browser. Uses only the standard library (the PDF/Excel readers load lazily)."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        code = ("import json; from bankledger import db, services as S; db.init(); "
                "print(json.dumps({'txns': S.transactions(), 'categories': S.categories(), 'rules': S.rules(), "
                "'settings': S.settings(), 'imports': S.list_imports(), 'undo': db.can_undo()}, ensure_ascii=False))")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                             env={**os.environ, "BANKLEDGER_DATA": tmp, "PYTHONPATH": str(ROOT)}, check=True).stdout
    (DIST / "initial-state.json").write_text(out.strip(), encoding="utf-8")


def build() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    print("Building the browser edition into dist/")
    shutil.copytree(ROOT / "bankledger" / "static", DIST)
    compiled, pure = pyodide_files()
    cmaps = app_zip(pure)
    initial_state()
    build_id = sha256((DIST / "app.zip").read_bytes() + (WEB / "worker.js").read_bytes() + (WEB / "boot.js").read_bytes())[:12]
    # what a first visit actually transfers (compressed), leaving out files fetched only when needed
    later = {f.name for f in (DIST / "pyodide").glob("*.whl") if f.name.endswith("-none-any.whl") or f.name.split("-")[0] in LATER}
    size = sum(len(gzip.compress(f.read_bytes(), 6)) for f in DIST.rglob("*")
               if f.is_file() and f.parent.name != "cmap" and f.name not in later)
    worker = (WEB / "worker.js").read_text(encoding="utf-8")
    worker = (worker.replace("__PACKAGES__", json.dumps([p for p in compiled if p not in LATER]))
              .replace("__LATER__", json.dumps(LATER)).replace("__CMAPS__", json.dumps(cmaps)).replace("__BUILD__", build_id))
    (DIST / "worker.js").write_text(worker, encoding="utf-8")
    boot = (WEB / "boot.js").read_text(encoding="utf-8").replace("__BUILD__", build_id).replace("__SIZE__", str(round(size / 2**20)))
    (DIST / "boot.js").write_text(boot, encoding="utf-8")
    index = (DIST / "index.html").read_text(encoding="utf-8")
    tag = '<script type="module" src="/js/app.js"></script>'
    assert index.count(tag) == 1
    index = index.replace(tag, f'<script src="/boot.js?v={build_id}"></script>\n' + tag.replace("app.js", f"app.js?v={build_id}"))
    index = index.replace("</head>", "<style>.boot{text-align:center}.boot small{display:block;margin-top:8px;font-size:12px}</style>\n</head>")
    (DIST / "index.html").write_text(index, encoding="utf-8")
    (DIST / "_headers").write_text(HEADERS, encoding="utf-8")
    print(f"Done: dist/ (first visit downloads about {size / 2**20:.1f} MB, build {build_id})")


class Handler(http.server.SimpleHTTPRequestHandler):
    """Local preview with the same security headers Netlify sends."""
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript",
                      ".js": "text/javascript", ".wasm": "application/wasm"}

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(DIST), **k)

    def end_headers(self):
        for line in HEADERS.splitlines():
            if line.startswith("  ") and ":" in line and not line.strip().startswith("Cache-Control"):
                k, v = line.strip().split(":", 1)
                self.send_header(k, v.strip())
        # like Netlify: Pyodide is cached for good, everything else is checked each time
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if self.path.startswith("/pyodide/") else "no-cache")
        super().end_headers()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serve", action="store_true", help="serve dist/ on http://localhost:8770 after building")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8770)))
    args = ap.parse_args()
    build()
    if args.serve:
        print(f"Serving http://localhost:{args.port}  (Ctrl+C to stop)")
        http.server.ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
