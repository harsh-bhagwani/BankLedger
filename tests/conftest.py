import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("BANKLEDGER_DATA", tempfile.mkdtemp(prefix="bankledger-test-"))   # never the real data folder

from bankledger import db  # noqa: E402


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    """A brand-new database for each test."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "bankledger.db")
    db.init()
    yield tmp_path
    db.close()


@pytest.fixture
def client(fresh_db):
    from fastapi.testclient import TestClient
    from bankledger.app import app
    with TestClient(app) as c:
        yield c
