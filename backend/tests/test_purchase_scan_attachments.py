# Iteration 4: Scan Nota Pembelian (/api/receipts/scan-purchase), generic attachments (/api/attachments),
# attachments on docs (/api/docs/*) and cash transactions (/api/cash), soft-delete on delete, RBAC. Real AI calls: 2.
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}
FIX = "/app/tests/fixtures"
CLEAN = {"docs": [], "cash": [], "users": []}
S = {}


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def jpg(name="faktur_pemasok.jpg"):
    return open(f"{FIX}/{name}", "rb").read()


@pytest.fixture(scope="module")
def adm():
    s = login(ADMIN["email"], ADMIN["password"])
    yield s
    for dt, did in CLEAN["docs"]:
        s.delete(f"{API}/docs/{dt}/{did}")
    for cid in CLEAN["cash"]:
        s.delete(f"{API}/cash/{cid}")
    for uid in CLEAN["users"]:
        s.delete(f"{API}/users/{uid}")


def role_session(adm, role):
    email = f"test_{role}_{uuid.uuid4().hex[:6]}@example.com"
    r = adm.post(f"{API}/users", json={"email": email, "name": f"TEST_{role}", "password": "Passw0rd!x", "role": role})
    assert r.status_code == 200, r.text
    CLEAN["users"].append(r.json()["id"])
    return login(email, "Passw0rd!x")


def upload(s, name="bukti.jpg", ct="image/jpeg", data=None):
    return s.post(f"{API}/attachments", files={"file": (name, data or jpg(), ct)})


# ---- Attachments upload ----
def test_attachment_upload_and_get(adm):
    r = upload(adm)
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["filename"] == "bukti.jpg" and a["content_type"] == "image/jpeg" and isinstance(a["id"], str)
    g = adm.get(f"{API}/attachments/{a['id']}")
    assert g.status_code == 200 and g.headers["content-type"].startswith("image/jpeg")
    assert g.content == jpg()


def test_attachment_bad_type(adm):
    r = upload(adm, "x.txt", "text/plain", b"hello")
    assert r.status_code == 400


# ---- Cash with attachment ----
def _cash_accts(adm):
    accs = adm.get(f"{API}/master/accounts").json()
    cash = next(a["code"] for a in accs if a.get("is_cash"))
    return cash


@pytest.mark.parametrize("kind,counter", [("payment", "6-1400"), ("receipt", "4-1100")])
def test_cash_with_attachment_and_delete(adm, kind, counter):
    a = upload(adm).json()
    r = adm.post(f"{API}/cash", json={"kind": kind, "date": "2026-10-20", "cash_account": _cash_accts(adm),
                                      "description": f"TEST_{kind} lampiran", "attachment_ids": [a["id"]],
                                      "lines": [{"account_code": counter, "memo": "TEST", "amount": 125000}]})
    assert r.status_code == 200, r.text
    c = r.json()
    assert [x["id"] for x in c["attachments"]] == [a["id"]]
    row = next(x for x in adm.get(f"{API}/cash?kind={kind}").json() if x["id"] == c["id"])
    assert row["attachments"][0]["filename"] == "bukti.jpg"
    js = adm.get(f"{API}/journals").json()
    j = [x for x in js if x.get("source_id") == c["id"]]
    assert j and j[0]["attachments"][0]["id"] == a["id"], "auto journal missing attachment"
    # attachment already linked can't be reused
    r2 = adm.post(f"{API}/cash", json={"kind": kind, "date": "2026-10-20", "cash_account": _cash_accts(adm),
                                       "description": "TEST_reuse", "attachment_ids": [a["id"]],
                                       "lines": [{"account_code": counter, "amount": 1000}]})
    assert r2.status_code == 200 and not r2.json().get("attachments")
    CLEAN["cash"].append(r2.json()["id"])
    # delete -> attachment soft deleted
    d = adm.delete(f"{API}/cash/{c['id']}")
    assert d.status_code == 200
    assert adm.get(f"{API}/attachments/{a['id']}").status_code == 404


# ---- Sales invoice with attachment (any doc) ----
def test_sales_invoice_attachment_and_delete(adm):
    cust = adm.get(f"{API}/master/customers").json()[0]
    item = next(i for i in adm.get(f"{API}/master/items").json() if i["type"] == "jasa")
    a = upload(adm, "po.jpg").json()
    r = adm.post(f"{API}/docs/sales_invoice", json={"partner_id": cust["id"], "date": "2026-10-20", "tax_rate": 0,
                                                    "lines": [{"item_id": item["id"], "qty": 1, "price": 100000}],
                                                    "attachment_ids": [a["id"]], "notes": "TEST_doc"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["attachments"][0]["id"] == a["id"]
    lst = adm.get(f"{API}/docs/sales_invoice").json()
    assert next(x for x in lst if x["id"] == d["id"])["attachments"][0]["filename"] == "po.jpg"
    assert adm.delete(f"{API}/docs/sales_invoice/{d['id']}").status_code == 200
    assert adm.get(f"{API}/attachments/{a['id']}").status_code == 404


# ---- Scan purchase (real AI) ----
def test_scan_purchase_bad_type(adm):
    r = adm.post(f"{API}/receipts/scan-purchase", files={"file": ("n.txt", b"hi", "text/plain")})
    assert r.status_code == 400


def test_scan_purchase_real(adm):
    r = adm.post(f"{API}/receipts/scan-purchase", files={"file": ("faktur_pemasok.jpg", jpg(), "image/jpeg")}, timeout=180)
    assert r.status_code == 200, r.text
    d = r.json()
    print(d)
    sup = next(s for s in adm.get(f"{API}/master/suppliers").json() if s["id"] == d["partner_id"])
    assert "Sinar Jaya" in sup["name"]
    assert d["date"] == "2026-10-20" and d["due_date"] == "2026-11-19"
    assert float(d["tax_rate"]) == 11
    items = {i["id"]: i for i in adm.get(f"{API}/master/items").json()}
    got = sorted((items[l["item_id"]]["name"], l["qty"], l["price"]) for l in d["lines"])
    assert got == [("Blanko Sertifikat Kompetensi", 400, 24000), ("Map Dokumen Asesmen", 200, 14000)], got
    assert d["unmatched"] == []
    assert d["notes"] == "No. faktur pemasok: SJ-2026-118"
    assert d["attachment"]["id"]
    S["scan"] = d


def test_save_scanned_purchase_invoice(adm):
    d = S.get("scan") or pytest.skip("scan failed")
    wh = adm.get(f"{API}/master/warehouses").json()[0]["id"]
    ap0 = adm.get(f"{API}/reports/payables").json()["total"]
    r = adm.post(f"{API}/docs/purchase_invoice", json={
        "partner_id": d["partner_id"], "date": d["date"], "due_date": d["due_date"], "tax_rate": d["tax_rate"],
        "warehouse_id": wh, "notes": d["notes"], "attachment_ids": [d["attachment"]["id"]],
        "lines": [{k: l[k] for k in ("item_id", "qty", "price", "discount_pct")} for l in d["lines"]]})
    assert r.status_code == 200, r.text
    inv = r.json()
    CLEAN["docs"].append(("purchase_invoice", inv["id"]))
    assert inv["total"] == 13764000 and inv["balance"] == 13764000
    assert inv["attachments"][0]["id"] == d["attachment"]["id"]
    ap1 = adm.get(f"{API}/reports/payables").json()["total"]
    assert round(ap1 - ap0, 2) == 13764000
    j = [x for x in adm.get(f"{API}/journals").json() if x.get("source_id") == inv["id"]]
    assert j and j[0]["attachments"][0]["id"] == d["attachment"]["id"]
    assert adm.get(f"{API}/attachments/{d['attachment']['id']}").status_code == 200
    S["inv"] = inv


def test_scan_purchase_unmatched(adm):
    r = adm.post(f"{API}/receipts/scan-purchase", files={"file": ("u.jpg", jpg("faktur_unknown.jpg"), "image/jpeg")},
                 timeout=180)
    assert r.status_code == 200, r.text
    d = r.json()
    print(d)
    assert d["partner_id"] == ""
    assert d["unmatched"] and any("Robot" in u for u in d["unmatched"])
    assert all(l["item_id"] == "" for l in d["lines"])


# ---- RBAC ----
def test_rbac_viewer_kasir(adm):
    v = role_session(adm, "viewer")
    assert upload(v).status_code == 403
    assert v.post(f"{API}/receipts/scan-purchase", files={"file": ("f.jpg", jpg(), "image/jpeg")}).status_code == 403
    k = role_session(adm, "kasir")
    assert k.post(f"{API}/receipts/scan-purchase", files={"file": ("f.jpg", jpg(), "image/jpeg")}).status_code == 403
    a = upload(k)
    assert a.status_code == 200
    c = k.post(f"{API}/cash", json={"kind": "payment", "date": "2026-10-20", "cash_account": _cash_accts(adm),
                                    "description": "TEST_kasir", "attachment_ids": [a.json()["id"]],
                                    "lines": [{"account_code": "6-1400", "amount": 5000}]})
    assert c.status_code == 200, c.text
    CLEAN["cash"].append(c.json()["id"])
    assert c.json()["attachments"][0]["id"] == a.json()["id"]
    # admin cannot link kasir's attachment
    a2 = upload(k).json()
    c2 = adm.post(f"{API}/cash", json={"kind": "payment", "date": "2026-10-20", "cash_account": _cash_accts(adm),
                                       "description": "TEST_foreign", "attachment_ids": [a2["id"]],
                                       "lines": [{"account_code": "6-1400", "amount": 5000}]})
    assert c2.status_code == 200
    CLEAN["cash"].append(c2.json()["id"])
    assert not c2.json().get("attachments")
