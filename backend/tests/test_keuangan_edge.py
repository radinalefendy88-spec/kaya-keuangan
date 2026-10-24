# Edge-case/integrity tests (overpay via duplicate allocations, deleting receipts after stock consumed, brute force lockout)
import os
import random
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}
D = "2026-10-16"
R = f"{random.randint(100, 999)}"


@pytest.fixture(scope="module")
def s():
    t = requests.post(f"{API}/auth/login", json=ADMIN).json()["access_token"]
    ss = requests.Session()
    ss.headers.update({"Authorization": f"Bearer {t}"})
    return ss


def test_brute_force_lockout():
    email = f"test_lock{R}@example.com"
    codes = [requests.post(f"{API}/auth/login", json={"email": email, "password": "x"}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_duplicate_allocation_overpay(s):
    cus = s.get(f"{API}/master/customers").json()[0]
    svc = next(i for i in s.get(f"{API}/master/items").json() if i.get("type") == "jasa")
    inv = s.post(f"{API}/docs/sales_invoice", json={"date": D, "partner_id": cus["id"], "tax_rate": 0,
                                                    "lines": [{"item_id": svc["id"], "qty": 1, "price": 1000}]}).json()
    try:
        r = s.post(f"{API}/payments/sales", json={"date": D, "partner_id": cus["id"], "cash_account": "1-1100",
                                                  "allocations": [{"invoice_id": inv["id"], "amount": 1000},
                                                                  {"invoice_id": inv["id"], "amount": 1000}]})
        if r.status_code == 200:
            after = next(x for x in s.get(f"{API}/docs/sales_invoice").json() if x["id"] == inv["id"])
            s.delete(f"{API}/payments/sales/{r.json()['id']}")
            pytest.fail(f"Overpayment accepted: paid={after['paid']} balance={after['balance']}")
    finally:
        s.delete(f"{API}/docs/sales_invoice/{inv['id']}")


def test_delete_receipt_after_goods_sold_makes_negative_stock(s):
    sup = s.get(f"{API}/master/suppliers").json()[0]
    cus = s.get(f"{API}/master/customers").json()[0]
    wh = s.get(f"{API}/master/warehouses").json()[0]["id"]
    it = s.post(f"{API}/master/items", json={"code": f"TEST_E{R}", "name": "TEST_EdgeItem", "type": "barang", "price": 10}).json()
    gr = s.post(f"{API}/docs/purchase_receipt", json={"date": D, "partner_id": sup["id"], "warehouse_id": wh, "tax_rate": 0,
                                                      "lines": [{"item_id": it["id"], "qty": 5, "price": 10}]}).json()
    do = s.post(f"{API}/docs/sales_delivery", json={"date": D, "partner_id": cus["id"], "warehouse_id": wh, "tax_rate": 0,
                                                    "lines": [{"item_id": it["id"], "qty": 5, "price": 20}]}).json()
    r = s.delete(f"{API}/docs/purchase_receipt/{gr['id']}")
    qty = next(x for x in s.get(f"{API}/inventory/stock").json()["rows"] if x["item_id"] == it["id"])["qty"]
    # cleanup
    s.delete(f"{API}/docs/sales_delivery/{do['id']}")
    if r.status_code != 200:
        s.delete(f"{API}/docs/purchase_receipt/{gr['id']}")
    s.delete(f"{API}/master/items/{it['id']}")
    assert r.status_code == 400 or qty >= 0, f"Receipt deleted after goods sold -> stock {qty}"
