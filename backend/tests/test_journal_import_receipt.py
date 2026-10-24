# Iteration 3: Journal Excel import (/api/journals/import, import-template), Receipt scan AI (/api/receipts/scan),
# attachments (/api/attachments/{id}) and RBAC for these endpoints. Real AI calls: 2 (jpg + pdf).
import os
import io
import uuid
import pytest
import requests
from openpyxl import Workbook, load_workbook
from PIL import Image

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}
FIX = "/app/tests/fixtures"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CLEAN = {"journals": [], "users": []}
S = {}


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def adm():
    s = login(ADMIN["email"], ADMIN["password"])
    yield s
    lu = s.get(f"{API}/period-lock").json()["locked_until"]
    if lu and lu >= "2026-01-01":
        s.post(f"{API}/period-lock/reopen", json={"period": "2026-01", "notes": "TEST_cleanup"})
    for jid in CLEAN["journals"]:
        s.delete(f"{API}/journals/{jid}")
    for uid in CLEAN["users"]:
        s.delete(f"{API}/users/{uid}")


def make_xlsx(rows):
    wb = Workbook()
    ws = wb.active
    ws.append(["No Jurnal", "Tanggal", "Keterangan", "Kode Akun", "Memo", "Debit", "Kredit"])
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def imp(s, content, jtype="general", commit=False, name="t.xlsx", ct=XLSX):
    return s.post(f"{API}/journals/import", params={"type": jtype, "commit": str(commit).lower()},
                  files={"file": (name, content, ct)})


# ---- Template ----
def test_template_download(adm):
    r = adm.get(f"{API}/journals/import-template")
    assert r.status_code == 200
    assert "Template_Impor_Jurnal.xlsx" in r.headers.get("content-disposition", "")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Jurnal", "Daftar Akun"]
    assert wb["Jurnal"]["A1"].value == "No Jurnal"
    assert wb["Daftar Akun"].max_row > 10


# ---- Import preview & validation ----
def test_import_preview_valid(adm):
    content = open(f"{FIX}/tpl.xlsx", "rb").read()
    r = imp(adm, content)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["valid"] is True
    assert [g["ref"] for g in d["journals"]] == ["J1", "J2"]
    assert d["journals"][0]["total_debit"] == 1500000 and d["journals"][0]["date"] == "2026-10-01"


@pytest.mark.parametrize("rows,needle", [
    ([("X1", "2026-10-03", "a", "9-9999", "", 100, 0), ("X1", "2026-10-03", "", "1-1100", "", 0, 100)], "tidak ditemukan"),
    ([("X1", "2026-10-03", "a", "6-1400", "", 100, 0), ("X1", "2026-10-03", "", "1-1100", "", 0, 90)], "tidak seimbang"),
    ([("X1", "2026-10-03", "a", "6-1400", "", 100, 100), ("X1", "2026-10-03", "", "1-1100", "", 0, 0)], "salah satu"),
    ([("X1", None, "a", "6-1400", "", 100, 0), ("X1", None, "", "1-1100", "", 0, 100)], "Tanggal wajib"),
    ([("X1", "bukan-tgl", "a", "6-1400", "", 100, 0), ("X1", "", "", "1-1100", "", 0, 100)], "tanggal tidak valid"),
    ([("X1", "2026-10-03", "a", "6-1400", "", -5, 0), ("X1", "2026-10-03", "", "1-1100", "", 0, -5)], "tidak valid"),
])
def test_import_invalid(adm, rows, needle):
    r = imp(adm, make_xlsx(rows))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["valid"] is False
    assert any(needle.lower() in e.lower() for e in d["journals"][0]["errors"]), d["journals"][0]["errors"]
    # commit must be refused
    c = imp(adm, make_xlsx(rows), commit=True)
    assert c.status_code == 400


def test_import_non_xlsx(adm):
    r = imp(adm, b"hello world", name="a.txt", ct="text/plain")
    assert r.status_code == 400
    assert "xlsx" in r.json().get("detail", "").lower()


def test_import_no_header(adm):
    wb = Workbook(); wb.active.append(["foo", "bar"]); b = io.BytesIO(); wb.save(b)
    r = imp(adm, b.getvalue())
    assert r.status_code == 400


def test_import_invalid_type(adm):
    r = imp(adm, open(f"{FIX}/tpl.xlsx", "rb").read(), jtype="auto")
    assert r.status_code == 400


def test_import_closed_period(adm):
    lu = adm.get(f"{API}/period-lock").json()["locked_until"]
    if lu and lu >= "2026-01-31":
        pytest.skip("lock already >= 2026-01")
    assert adm.post(f"{API}/period-lock/close", json={"period": "2026-01", "notes": "TEST"}).status_code == 200
    try:
        rows = [("C1", "2026-01-10", "a", "6-1400", "", 100, 0), ("C1", "2026-01-10", "", "1-1100", "", 0, 100)]
        d = imp(adm, make_xlsx(rows)).json()
        assert d["valid"] is False
        assert any("tutup buku" in e for e in d["journals"][0]["errors"])
    finally:
        assert adm.post(f"{API}/period-lock/reopen", json={"period": "2026-01", "notes": "TEST"}).status_code == 200


def test_import_commit_adjustment(adm):
    tag = uuid.uuid4().hex[:6]
    rows = [(f"T{tag}", "2026-10-05", f"TEST_imp {tag}", "6-1400", "m", 12345, 0),
            (f"T{tag}", "05/10/2026", "", "1-1100", "", 0, "12.345"),
            (f"U{tag}", "2026-10-06", f"TEST_imp2 {tag}", "6-1400", "", 1000, 0),
            (f"U{tag}", "", "", "1-1100", "", 0, 1000)]
    r = imp(adm, make_xlsx(rows), jtype="adjustment", commit=True)
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 2
    js = adm.get(f"{API}/journals", params={"type": "adjustment"}).json()
    mine = [j for j in js if tag in j["description"]]
    CLEAN["journals"] += [j["id"] for j in mine]
    assert len(mine) == 2
    j1 = next(j for j in mine if j["description"] == f"TEST_imp {tag}")
    assert j1["source_type"] == "import" and j1["source_number"] == f"T{tag}"
    assert j1["date"] == "2026-10-05" and j1["total"] == 12345


# ---- RBAC ----
def test_rbac_kasir_viewer_forbidden(adm):
    content = open(f"{FIX}/tpl.xlsx", "rb").read()
    for role in ("kasir", "viewer"):
        email = f"test_{role}_{uuid.uuid4().hex[:6]}@example.com"
        u = adm.post(f"{API}/users", json={"email": email, "name": f"TEST_{role}", "password": "Passw0rd!x", "role": role})
        assert u.status_code == 200, u.text
        CLEAN["users"].append(u.json()["id"])
        s = login(email, "Passw0rd!x")
        assert imp(s, content).status_code == 403
        r = s.post(f"{API}/receipts/scan", files={"file": ("n.jpg", open(f"{FIX}/nota.jpg", "rb").read(), "image/jpeg")})
        assert r.status_code == 403
        assert s.get(f"{API}/journals/import-template").status_code == 200


# ---- Receipt validation ----
def test_receipt_txt_rejected(adm):
    r = adm.post(f"{API}/receipts/scan", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_receipt_too_large(adm):
    r = adm.post(f"{API}/receipts/scan", files={"file": ("big.jpg", b"\xff" * (10 * 1024 * 1024 + 10), "image/jpeg")})
    assert r.status_code == 400
    assert "10 MB" in r.json()["detail"]


def test_receipt_corrupt_image(adm):
    r = adm.post(f"{API}/receipts/scan", files={"file": ("bad.jpg", b"notanimage", "image/jpeg")})
    assert r.status_code == 400


# ---- Receipt scan (real AI) ----
def test_receipt_scan_jpg_and_save(adm):
    r = adm.post(f"{API}/receipts/scan", files={"file": ("nota.jpg", open(f"{FIX}/nota.jpg", "rb").read(), "image/jpeg")},
                 timeout=180)
    assert r.status_code == 200, r.text
    d = r.json()
    print("SCAN:", d)
    S["scan"] = d
    assert d["date"] == "2026-10-21"
    got = {(l["account_code"], l["debit"] or 0, l["credit"] or 0) for l in d["lines"]}
    assert ("6-1400", 550000, 0) in got and ("1-1500", 60500, 0) in got and ("1-1100", 0, 610500) in got, got
    aid = d["attachment"]["id"]
    # not auto-posted
    js = adm.get(f"{API}/journals").json()
    assert not any(a["id"] == aid for j in js for a in (j.get("attachments") or []))
    # attachment retrievable before save
    a = adm.get(f"{API}/attachments/{aid}")
    assert a.status_code == 200 and a.headers["content-type"].startswith("image/jpeg")
    # save
    body = {"date": d["date"], "description": "TEST_receipt " + d["description"], "lines": d["lines"],
            "type": "general", "attachment_ids": [aid]}
    j = adm.post(f"{API}/journals", json=body)
    assert j.status_code == 200, j.text
    j = j.json()
    CLEAN["journals"].append(j["id"])
    assert j["source_type"] == "receipt" and j["attachments"][0]["id"] == aid
    listed = next(x for x in adm.get(f"{API}/journals?type=general").json() if x["id"] == j["id"])
    assert listed["attachments"][0]["filename"] == "nota.jpg"
    # reuse of same attachment on another journal must not link
    j2 = adm.post(f"{API}/journals", json={**body, "description": "TEST_reuse"}).json()
    CLEAN["journals"].append(j2["id"])
    assert not j2.get("attachments") and j2["source_type"] == "manual"
    # delete -> attachment soft deleted
    assert adm.delete(f"{API}/journals/{j['id']}").status_code == 200
    assert adm.get(f"{API}/attachments/{aid}").status_code == 404


def test_receipt_scan_pdf(adm):
    img = Image.open(f"{FIX}/nota.jpg").convert("RGB")
    b = io.BytesIO(); img.save(b, "PDF")
    r = adm.post(f"{API}/receipts/scan", files={"file": ("nota.pdf", b.getvalue(), "application/pdf")}, timeout=180)
    assert r.status_code == 200, r.text
    d = r.json()
    print("PDF SCAN:", d)
    assert d["attachment"]["content_type"] == "application/pdf"
    assert len(d["lines"]) >= 2
    a = adm.get(f"{API}/attachments/{d['attachment']['id']}")
    assert a.status_code == 200 and a.content[:4] == b"%PDF"


def test_attachment_404(adm):
    assert adm.get(f"{API}/attachments/doesnotexist").status_code == 404


# ---- Regression: manual journal ----
def test_manual_journal(adm):
    body = {"date": "2026-10-07", "description": "TEST_manual", "type": "reclass",
            "lines": [{"account_code": "6-1400", "debit": 500, "credit": ""}, {"account_code": "1-1100", "debit": "", "credit": 500}]}
    r = adm.post(f"{API}/journals", json=body)
    assert r.status_code == 200, r.text
    j = r.json()
    CLEAN["journals"].append(j["id"])
    assert j["source_type"] == "manual" and j["total"] == 500 and j["type"] == "reclass"
    bad = adm.post(f"{API}/journals", json={**body, "lines": [{"account_code": "6-1400", "debit": 500}, {"account_code": "1-1100", "credit": 400}]})
    assert bad.status_code == 400
    assert adm.delete(f"{API}/journals/{j['id']}").status_code == 200
