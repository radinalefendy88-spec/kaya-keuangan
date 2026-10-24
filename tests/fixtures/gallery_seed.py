# Seed/cleanup helper for gallery UI tests. Usage: python gallery_seed.py seed|clean
import json
import os
import sys
import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
STATE = "/tmp/gallery_seed.json"
PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
tok = requests.post(f"{API}/auth/login", json={"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}).json()["access_token"]
s = requests.Session()
s.headers["Authorization"] = f"Bearer {tok}"

if sys.argv[1] == "seed":
    a = s.post(f"{API}/attachments", files={"file": ("faktur.pdf", PDF, "application/pdf")}).json()
    sup = s.get(f"{API}/master/suppliers").json()[0]
    item = s.get(f"{API}/master/items").json()[0]
    wh = s.get(f"{API}/master/warehouses").json()[0]["id"]
    pi = s.post(f"{API}/docs/purchase_invoice", json={"partner_id": sup["id"], "date": "2026-10-10", "due_date": "2026-11-10",
                "tax_rate": 0, "warehouse_id": wh, "notes": "TEST_gal pi", "attachment_ids": [a["id"]],
                "lines": [{"item_id": item["id"], "qty": 1, "price": 10000}]}).json()
    b = s.post(f"{API}/attachments", files={"file": ("jurnal.jpg", open("/app/tests/fixtures/nota.jpg", "rb").read(), "image/jpeg")}).json()
    j = s.post(f"{API}/journals", json={"date": "2026-09-15", "description": "TEST_gal journal", "type": "general", "attachment_ids": [b["id"]],
               "lines": [{"account_code": "6-1400", "debit": 1000}, {"account_code": "1-1100", "credit": 1000}]}).json()
    json.dump({"pi": pi["id"], "pi_no": pi["number"], "j": j["id"], "j_no": j["number"]}, open(STATE, "w"))
    print(json.load(open(STATE)))
else:
    st = json.load(open(STATE))
    print(s.delete(f"{API}/docs/purchase_invoice/{st['pi']}").status_code, s.delete(f"{API}/journals/{st['j']}").status_code)
    for c in s.get(f"{API}/cash").json():
        if c["date"] >= "2026-10-01" and ("TEST_" in (c.get("description") or "") or "MAJU JAYA" in (c.get("description") or "")):
            print("del cash", c["number"], s.delete(f"{API}/cash/{c['id']}").status_code)
