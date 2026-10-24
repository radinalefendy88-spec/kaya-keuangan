# Cleanup helper: removes TEST_ prefixed records created by testing agents (where API allows deletion)
import os
import requests

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
t = requests.post(f"{API}/auth/login", json={"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}).json()["access_token"]
s = requests.Session()
s.headers.update({"Authorization": f"Bearer {t}"})


def is_test(name):
    return "TEST" in str(name or "").upper()


for kind in ("sales", "purchase"):
    for p in s.get(f"{API}/payments/{kind}").json():
        if is_test(p.get("partner_name")):
            print("del payment", p["number"], s.delete(f"{API}/payments/{kind}/{p['id']}").status_code)
order = ["sales_return", "purchase_return", "sales_invoice", "purchase_invoice", "sales_delivery", "purchase_receipt",
         "sales_order", "purchase_order", "sales_quote"]
for dt in order:
    for d in s.get(f"{API}/docs/{dt}").json():
        if is_test(d.get("partner_name")):
            print("del", dt, d["number"], s.delete(f"{API}/docs/{dt}/{d['id']}").status_code)
for c in s.get(f"{API}/cash").json():
    if is_test(c.get("description")):
        print("del cash", c["number"], s.delete(f"{API}/cash/{c['id']}").status_code)
for j in s.get(f"{API}/journals").json():
    if j["type"] in ("general", "adjustment", "reclass") and is_test(j.get("description")):
        print("del journal", j["number"], s.delete(f"{API}/journals/{j['id']}").status_code)
for ent in ("customers", "suppliers", "items", "warehouses", "accounts", "taxes", "payment_terms", "currencies"):
    for m in s.get(f"{API}/master/{ent}").json():
        if is_test(m.get("name")):
            print("del", ent, m["code"], s.delete(f"{API}/master/{ent}/{m['id']}").status_code)
for u in s.get(f"{API}/users").json():
    if u["email"].startswith("test_"):
        print("del user", u["email"], s.delete(f"{API}/users/{u['id']}").status_code)
bs = s.get(f"{API}/reports/balance-sheet").json()
print("balanced:", bs["balanced"], bs["total_assets"], bs["total_liabilities_equity"])
