import io

import openpyxl

import statements as S


def upload(client, name, data, **form):
    return client.post("/api/import", files={"file": (name, data)}, data={k: str(v).lower() if isinstance(v, bool) else v for k, v in form.items()})


def test_full_workflow_over_http(client):
    assert client.get("/api/ping").status_code == 200
    r = upload(client, "hdfc.csv", S.hdfc_csv()).json()
    assert r["status"] == "ok" and r["added"] == 8
    assert upload(client, "hdfc.csv", S.hdfc_csv()).json()["status"] == "already"

    st = client.get("/api/state").json()
    assert len(st["txns"]) == 8 and st["undo"].startswith("import")
    cats = {c["slug"]: c["id"] for c in st["categories"]}
    bb = next(t for t in st["txns"] if t["payee"] == "BIG BAZAAR MUMBAI")

    r = client.post("/api/txns/categorise", json={"ids": [bb["id"]], "category_id": cats["shopping"]}).json()
    assert r["txns"][0]["status"] == "reviewed" and r["undo"] == "categorise as Shopping"
    auto = [t["id"] for t in st["txns"] if t["status"] == "auto"]
    client.post("/api/txns/confirm", json={"ids": auto})

    prev = client.post("/api/export/preview", json={"scope": "new"}).json()
    assert prev["count"] == len(auto) + 1

    f = client.post("/api/export/file", json={"scope": "new", "format": "xlsx"})
    assert f.status_code == 200 and f.headers["x-rows"] == str(prev["count"])
    ws = openpyxl.load_workbook(io.BytesIO(f.content)).active
    assert ws.max_row == prev["count"] + 1
    assert client.post("/api/export/preview", json={"scope": "new"}).json()["count"] == 0   # marked as exported

    # undo the export marking, then the export is available again
    assert client.post("/api/undo").json()["undone"] == "export"
    assert client.post("/api/export/preview", json={"scope": "new"}).json()["count"] == prev["count"]

    tsv = client.post("/api/export/tsv", json={"scope": "all", "mark": False}).json()
    assert tsv["count"] == prev["count"] and "\t" in tsv["text"]

    an = client.get("/api/analyse?source=ledger&view=all").json()
    assert an["figures"]["received"] == 85_210.00 and an["figures"]["spent"] + an["figures"]["invested"] == 12_444.50


def test_errors_are_friendly(client):
    r = upload(client, "notes.txt", b"hello")
    assert r.status_code in (400, 422) and "supported" in r.json()["error"]
    r = upload(client, "scan.pdf", S.blank_pdf())
    assert r.status_code in (400, 422) and "scanned" in r.json()["error"]
    r = client.post("/api/txns/categorise", json={"ids": [1], "category_id": 99999})
    assert r.status_code in (400, 422)


def test_foreign_host_is_refused(client):
    assert client.get("/api/state", headers={"host": "evil.example.com"}).status_code == 403


def test_backup_and_restore(client):
    upload(client, "hdfc.csv", S.hdfc_csv())
    backup = client.get("/api/backup")
    assert backup.content.startswith(b"SQLite format 3")
    ids = [t["id"] for t in client.get("/api/state").json()["txns"]]
    client.post("/api/txns/exclude", json={"ids": ids})
    r = client.post("/api/restore", files={"file": ("b.db", backup.content)})
    assert r.json()["ok"]
    assert not any(t["excluded"] for t in client.get("/api/state").json()["txns"])
    assert client.post("/api/restore", files={"file": ("x.db", b"not a db")}).status_code in (400, 422)
