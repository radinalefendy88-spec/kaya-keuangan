# Iteration 5: Scan Nota Biaya Kas (/api/receipts/scan-expense) + Galeri Bukti (/api/attachment-gallery, /zip).
# Real AI calls: 1 (scan-expense with kasir). Cleans up all created cash/docs/journals/users.
import io
import os
import csv
import uuid
import zipfile
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}
FIX = "/app/tests/fixtures"
CLEAN = {"docs": [], "cash": [], "journals": [], "users": []}
S = {}
PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF")


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def jpg(name="nota.jpg"):
    return open(f"{FIX}/{name}", "rb").read()


@pytest.fixture(scope="module")
def adm():
    s = login(ADMIN["email"], ADMIN["password"])
    yield s
    for dt, did in CLEAN["docs"]:
        s.delete(f"{API}/docs/{dt}/{did}")
    for cid in CLEAN["cash"]:
        s.delete(f"{API}/cash/{cid}")
    for jid in CLEAN["journals"]:
        s.delete(f"{API}/journals/{jid}")
    for uid in CLEAN["users"]:
        s.delete(f"{API}/users/{uid}")


def role_session(adm, role):
    if role in S:
        return S[role]
    email = f"test_{role}_{uuid.uuid4().hex[:6]}@example.com"
    r = adm.post(f"{API}/users", json={"email": email, "name": f"TEST_{role}", "password": "Passw0rd!x", "role": role})
    assert r.status_code == 200, r.text
    CLEAN["users"].append(r.json()["id"])
    S[role] = login(email, "Passw0rd!x")
    return S[role]


def upload(s, name="bukti.jpg", ct="image/jpeg", data=None):
    r = s.post(f"{API}/attachments", files={"file": (name, data or jpg(), ct)})
    assert r.status_code == 200, r.text
    return r.json()


# ---- scan-expense RBAC / validation ----
def test_scan_expense_viewer_forbidden(adm):
    v = role_session(adm, "viewer")
    r = v.post(f"{API}/receipts/scan-expense", files={"file": ("nota.jpg", jpg(), "image/jpeg")})
    assert r.status_code == 403, r.text


def test_scan_expense_invalid_type(adm):
    r = adm.post(f"{API}/receipts/scan-expense", files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 400, r.text


def test_scan_expense_unauth():
    r = requests.post(f"{API}/receipts/scan-expense", files={"file": ("nota.jpg", jpg(), "image/jpeg")})
    assert r.status_code in (401, 403)


# ---- scan-expense real AI (kasir) ----
def test_scan_expense_kasir_real_ai(adm):
    k = role_session(adm, "kasir")
    r = k.post(f"{API}/receipts/scan-expense", files={"file": ("nota.jpg", jpg(), "image/jpeg")}, timeout=120)
    assert r.status_code == 200, r.text
    d = r.json()
    print("SCAN:", d)
    assert d["date"] == "2026-10-21"
    assert d["cash_account"] == "1-1100"
    codes = {l["account_code"]: l["amount"] for l in d["lines"]}
    assert codes.get("6-1400") == 550000 and codes.get("1-1500") == 60500, codes
    assert all(set(l) == {"account_code", "memo", "amount"} for l in d["lines"])
    assert d["attachment"]["id"] and d["description"]
    assert d["extracted"]["total"] in (610500, 610500.0)
    S["scan"] = d


def test_save_scanned_payment(adm):
    d = S.get("scan") or pytest.skip("scan failed")
    k = S["kasir"]
    r = k.post(f"{API}/cash", json={"kind": "payment", "date": d["date"], "cash_account": d["cash_account"],
                                    "description": d["description"], "lines": d["lines"],
                                    "attachment_ids": [d["attachment"]["id"]]})
    assert r.status_code == 200, r.text
    c = r.json()
    CLEAN["cash"].append(c["id"])
    assert c["total"] == 610500 and c["attachments"][0]["id"] == d["attachment"]["id"]
    j = [x for x in adm.get(f"{API}/journals").json() if x.get("source_id") == c["id"]]
    assert j and sum(l["debit"] for l in j[0]["lines"]) == 610500
    S["pay"] = c


# ---- seed other sources with attachments ----
def test_seed_receipt_doc_journal(adm):
    a1 = upload(adm, "terima.jpg")
    r = adm.post(f"{API}/cash", json={"kind": "receipt", "date": "2026-10-05", "cash_account": "1-1100",
                                      "description": "TEST_gal receipt", "attachment_ids": [a1["id"]],
                                      "lines": [{"account_code": "4-1100", "amount": 125000}]})
    assert r.status_code == 200, r.text
    CLEAN["cash"].append(r.json()["id"])
    S["rec"] = r.json()
    a2 = upload(adm, "faktur.pdf", "application/pdf", PDF)
    sup = adm.get(f"{API}/master/suppliers").json()[0]
    item = adm.get(f"{API}/master/items").json()[0]
    wh = adm.get(f"{API}/master/warehouses").json()[0]["id"]
    r = adm.post(f"{API}/docs/purchase_invoice", json={"partner_id": sup["id"], "date": "2026-10-10", "due_date": "2026-11-10",
                                                       "tax_rate": 0, "warehouse_id": wh, "notes": "TEST_gal pi",
                                                       "attachment_ids": [a2["id"]],
                                                       "lines": [{"item_id": item["id"], "qty": 1, "price": 10000}]})
    assert r.status_code == 200, r.text
    CLEAN["docs"].append(("purchase_invoice", r.json()["id"]))
    S["pi"] = r.json()
    a3 = upload(adm, "jurnal.jpg")
    r = adm.post(f"{API}/journals", json={"date": "2026-09-15", "description": "TEST_gal journal", "type": "general",
                                          "attachment_ids": [a3["id"]],
                                          "lines": [{"account_code": "6-1400", "debit": 1000}, {"account_code": "1-1100", "credit": 1000}]})
    assert r.status_code == 200, r.text
    CLEAN["journals"].append(r.json()["id"])
    S["jr"] = r.json()


# ---- gallery ----
def test_gallery_month(adm):
    S.get("rec") or pytest.skip("seed failed")
    r = adm.get(f"{API}/attachment-gallery", params={"year": "2026", "month": "2026-10"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["months"]) == 12 and d["months"][0]["period"] == "2026-01"
    by = {m["period"]: m["count"] for m in d["months"]}
    assert by["2026-10"] == len(d["items"]) and by["2026-09"] >= 1
    nums = {i["number"]: i for i in d["items"]}
    assert all(i["date"].startswith("2026-10") for i in d["items"])
    assert all("storage_path" not in i and "_id" not in i for i in d["items"])
    rec, pi = nums[S["rec"]["number"]], nums[S["pi"]["number"]]
    assert rec["source"] == "Penerimaan Uang" and rec["link"] == "/cash/receipt" and rec["amount"] == 125000
    assert pi["source"] == "Faktur Pemasok" and pi["link"] == "/doc/purchase_invoice" and pi["content_type"] == "application/pdf"
    if S.get("pay"):
        p = nums[S["pay"]["number"]]
        assert p["source"] == "Pembayaran Biaya" and p["link"] == "/cash/payment" and p["amount"] == 610500
    dates = [(i["date"], i["number"]) for i in d["items"]]
    assert dates == sorted(dates)
    sep = adm.get(f"{API}/attachment-gallery", params={"year": "2026", "month": "2026-09"}).json()
    j = next(i for i in sep["items"] if i["number"] == S["jr"]["number"])
    assert j["source"] == "Jurnal" and j["link"] == "/gl/journals/general"


def test_gallery_viewer_can_read(adm):
    v = role_session(adm, "viewer")
    r = v.get(f"{API}/attachment-gallery", params={"year": "2026", "month": "2026-10"})
    assert r.status_code == 200 and len(r.json()["items"]) >= 2


def test_gallery_zip(adm):
    S.get("rec") or pytest.skip("seed failed")
    r = adm.get(f"{API}/attachment-gallery/zip", params={"month": "2026-10"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/zip")
    assert 'Bukti_Transaksi_2026-10.zip' in r.headers.get("content-disposition", "")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    items = adm.get(f"{API}/attachment-gallery", params={"year": "2026", "month": "2026-10"}).json()["items"]
    assert "daftar_bukti.csv" in names and len(names) == len(items) + 1
    rows = list(csv.reader(io.StringIO(z.read("daftar_bukti.csv").decode("utf-8-sig"))))
    assert rows[0] == ["File", "Tanggal", "Sumber", "Nomor", "Keterangan", "Nilai"] and len(rows) == len(items) + 1
    pdf_name = next(n for n in names if n.endswith("faktur.pdf") and S["pi"]["number"].replace("/", "_") in n)
    assert z.read(pdf_name) == PDF


def test_gallery_zip_empty_and_invalid(adm):
    assert adm.get(f"{API}/attachment-gallery/zip", params={"month": "2019-01"}).status_code == 404
    for bad in ("2026-13", "2026/10", "abc", "2026-1"):
        assert adm.get(f"{API}/attachment-gallery/zip", params={"month": bad}).status_code == 400, bad
    e = adm.get(f"{API}/attachment-gallery", params={"year": "2019", "month": "2019-01"}).json()
    assert e["items"] == [] and all(m["count"] == 0 for m in e["months"])


def test_gallery_unauth():
    assert requests.get(f"{API}/attachment-gallery").status_code in (401, 403)
    assert requests.get(f"{API}/attachment-gallery/zip", params={"month": "2026-10"}).status_code in (401, 403)


def test_deleted_records_removed_from_gallery(adm):
    S.get("rec") or pytest.skip("seed failed")
    assert adm.delete(f"{API}/cash/{S['rec']['id']}").status_code == 200
    CLEAN["cash"].remove(S["rec"]["id"])
    assert adm.delete(f"{API}/docs/purchase_invoice/{S['pi']['id']}").status_code == 200
    CLEAN["docs"].remove(("purchase_invoice", S["pi"]["id"]))
    assert adm.delete(f"{API}/journals/{S['jr']['id']}").status_code == 200
    CLEAN["journals"].remove(S["jr"]["id"])
    oct_ = adm.get(f"{API}/attachment-gallery", params={"year": "2026", "month": "2026-10"}).json()
    nums = {i["number"] for i in oct_["items"]}
    assert S["rec"]["number"] not in nums and S["pi"]["number"] not in nums
    sep = adm.get(f"{API}/attachment-gallery", params={"year": "2026", "month": "2026-09"}).json()
    assert S["jr"]["number"] not in {i["number"] for i in sep["items"]}
