# Regression tests for Aplikasi Keuangan LSP Gatensi (auth, masters, GL, cash, sales/purchase, inventory, assets, reports, roles)
import os
import pytest
import requests
import random

R = f"{random.randint(100, 999)}"

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}
D = "2026-10-15"
S = {}  # shared state across ordered tests
CLEAN = {"payments": [], "docs": [], "cash": [], "journals": [], "masters": [], "users": [], "assets": []}


def h(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def adm():
    r = requests.post(f"{API}/auth/login", json=ADMIN)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update(h(r.json()["access_token"]))
    yield s
    # teardown in reverse dependency order
    for kind, pid in reversed(CLEAN["payments"]):
        s.delete(f"{API}/payments/{kind}/{pid}")
    for dt, did in reversed(CLEAN["docs"]):
        s.delete(f"{API}/docs/{dt}/{did}")
    for cid in CLEAN["cash"]:
        s.delete(f"{API}/cash/{cid}")
    for jid in CLEAN["journals"]:
        s.delete(f"{API}/journals/{jid}")
    for aid in CLEAN["assets"]:
        s.delete(f"{API}/assets/{aid}")
    for ent, mid in reversed(CLEAN["masters"]):
        s.delete(f"{API}/master/{ent}/{mid}")
    for uid in CLEAN["users"]:
        s.delete(f"{API}/users/{uid}")


# ---------- Auth ----------
class TestAuth:
    def test_login_ok(self):
        r = requests.post(f"{API}/auth/login", json=ADMIN)
        assert r.status_code == 200
        d = r.json()
        assert d["user"]["role"] == "admin" and "*" in d["user"]["perms"] and "password_hash" not in d["user"]
        me = requests.get(f"{API}/auth/me", headers=h(d["access_token"]))
        assert me.status_code == 200 and me.json()["email"] == ADMIN["email"]
        rf = requests.post(f"{API}/auth/refresh", json={"refresh_token": d["refresh_token"]})
        assert rf.status_code == 200 and rf.json()["access_token"]

    def test_login_wrong_password(self):
        r = requests.post(f"{API}/auth/login", json={"email": "TEST_nouser@x.com", "password": "wrongpass"})
        assert r.status_code == 401
        assert "salah" in r.json()["detail"]

    def test_no_token(self):
        assert requests.get(f"{API}/dashboard").status_code == 401


# ---------- Dashboard ----------
def test_dashboard(adm):
    r = adm.get(f"{API}/dashboard")
    assert r.status_code == 200
    d = r.json()
    for k in ("cash_total", "receivable", "payable", "series", "recent_journals"):
        assert k in d
    assert len(d["series"]) == 6


# ---------- Masters ----------
class TestMasters:
    @pytest.mark.parametrize("ent,payload", [
        ("customers", {"code": f"TEST_C{R}", "name": "TEST_Customer"}),
        ("suppliers", {"code": f"TEST_S{R}", "name": "TEST_Supplier"}),
        ("items", {"code": f"TEST_I{R}", "name": "TEST_Barang", "type": "barang", "unit": "pcs", "price": 200000, "cost": 0}),
        ("accounts", {"code": f"6-9{R}", "name": "TEST_Beban"}),
        ("taxes", {"code": f"TEST_T{R}", "name": "TEST_Pajak", "rate": 5}),
        ("payment_terms", {"code": f"TEST_PT{R}", "name": "TEST_7hari", "days": 7}),
        ("warehouses", {"code": f"TEST_W{R}", "name": "TEST_Gudang"}),
        ("currencies", {"code": f"T{R}", "name": "TEST_Cur", "rate": 100}),
    ])
    def test_crud(self, adm, ent, payload):
        r = adm.post(f"{API}/master/{ent}", json=payload)
        assert r.status_code == 200, r.text
        mid = r.json()["id"]
        CLEAN["masters"].append((ent, mid))
        S[ent] = r.json()
        lst = adm.get(f"{API}/master/{ent}").json()
        assert any(x["id"] == mid and x["name"] == payload["name"] for x in lst)
        u = adm.put(f"{API}/master/{ent}/{mid}", json={**payload, "name": payload["name"] + "_U"})
        assert u.status_code == 200 and u.json()["name"] == payload["name"] + "_U"
        dup = adm.post(f"{API}/master/{ent}", json=payload)
        assert dup.status_code == 400

    def test_delete_and_verify(self, adm):
        ent, mid = "currencies", S["currencies"]["id"]
        assert adm.delete(f"{API}/master/{ent}/{mid}").status_code == 200
        assert not any(x["id"] == mid for x in adm.get(f"{API}/master/{ent}").json())
        CLEAN["masters"].remove((ent, mid))

    def test_invalid_account_code(self, adm):
        assert adm.post(f"{API}/master/accounts", json={"code": "9-0000", "name": "TEST_x"}).status_code == 400

    def test_used_account_delete_blocked(self, adm):
        acc = next(a for a in adm.get(f"{API}/master/accounts").json() if a["code"] == "1-1100")
        r = adm.delete(f"{API}/master/accounts/{acc['id']}")
        assert r.status_code == 400 and "dipakai" in r.json()["detail"]


# ---------- General ledger ----------
class TestJournals:
    def test_balanced(self, adm):
        r = adm.post(f"{API}/journals", json={"date": D, "description": "TEST_jurnal", "type": "general", "lines": [
            {"account_code": f"6-9{R}", "debit": 1000}, {"account_code": "1-1100", "credit": 1000}]})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["number"].startswith("JU/") and j["total"] == 1000
        assert any(x["id"] == j["id"] for x in adm.get(f"{API}/journals", params={"type": "general"}).json())
        S["journal"] = j

    def test_unbalanced(self, adm):
        r = adm.post(f"{API}/journals", json={"date": D, "description": "TEST_x", "lines": [
            {"account_code": f"6-9{R}", "debit": 1000}, {"account_code": "1-1100", "credit": 900}]})
        assert r.status_code == 400 and "seimbang" in r.json()["detail"]

    def test_account_now_used_delete_blocked(self, adm):
        r = adm.delete(f"{API}/master/accounts/{S['accounts']['id']}")
        assert r.status_code == 400

    def test_delete_manual(self, adm):
        jid = S["journal"]["id"]
        assert adm.delete(f"{API}/journals/{jid}").status_code == 200
        assert not any(x["id"] == jid for x in adm.get(f"{API}/journals").json())

    def test_auto_journal_delete_blocked(self, adm):
        auto = adm.get(f"{API}/journals", params={"type": "auto"}).json()[0]
        assert adm.delete(f"{API}/journals/{auto['id']}").status_code == 400

    def test_opening_regenerates(self, adm):
        cur = adm.get(f"{API}/opening-balance").json()
        r = adm.post(f"{API}/opening-balance", json={"date": cur["date"], "balances": cur.get("balances") or {}})
        assert r.status_code == 200, r.text
        ops = adm.get(f"{API}/journals", params={"type": "opening"}).json()
        assert len(ops) <= 1
        if cur.get("balances"):
            assert len(ops) == 1 and ops[0]["id"] == r.json()["journal"]["id"]


# ---------- Cash & bank ----------
class TestCash:
    def test_receipt_payment_transfer(self, adm):
        for kind, body in [
            ("receipt", {"lines": [{"account_code": "7-1000", "amount": 50000, "memo": "TEST"}]}),
            ("payment", {"lines": [{"account_code": "6-1400", "amount": 20000, "memo": "TEST"}]}),
            ("transfer", {"to_account": "1-1110", "amount": 10000}),
        ]:
            r = adm.post(f"{API}/cash", json={"kind": kind, "date": D, "cash_account": "1-1100",
                                              "description": f"TEST_{kind}", **body})
            assert r.status_code == 200, r.text
            CLEAN["cash"].append(r.json()["id"])
            js = [j for j in adm.get(f"{API}/journals").json() if j.get("source_id") == r.json()["id"]]
            assert len(js) == 1
            S[f"cash_{kind}_j"] = js[0]

    def test_same_account_transfer_rejected(self, adm):
        r = adm.post(f"{API}/cash", json={"kind": "transfer", "date": D, "cash_account": "1-1100",
                                          "to_account": "1-1100", "amount": 1})
        assert r.status_code == 400

    def test_reconcile_toggle(self, adm):
        j = S["cash_receipt_j"]
        before = adm.get(f"{API}/reconcile", params={"account": "1-1100"}).json()
        adm.post(f"{API}/reconcile/toggle", json={"journal_id": j["id"], "account": "1-1100", "value": True})
        after = adm.get(f"{API}/reconcile", params={"account": "1-1100"}).json()
        assert round(after["cleared_balance"] - before["cleared_balance"], 2) == 50000
        adm.post(f"{API}/reconcile/toggle", json={"journal_id": j["id"], "account": "1-1100", "value": False})
        assert adm.get(f"{API}/reconcile", params={"account": "1-1100"}).json()["cleared_balance"] == before["cleared_balance"]


def _doc(adm, dt, body):
    r = adm.post(f"{API}/docs/{dt}", json={"date": D, "tax_rate": 11, **body})
    if r.status_code == 200:
        CLEAN["docs"].append((dt, r.json()["id"]))
    return r


def _get_doc(adm, dt, did):
    return next(x for x in adm.get(f"{API}/docs/{dt}").json() if x["id"] == did)


def _stock(adm, item_id):
    rows = adm.get(f"{API}/inventory/stock").json()["rows"]
    return next(r for r in rows if r["item_id"] == item_id)


# ---------- Purchase flow ----------
class TestPurchase:
    def test_flow(self, adm):
        sup, it, wh = S["suppliers"]["id"], S["items"]["id"], S["warehouses"]["id"]
        S["wh"] = wh
        ln = [{"item_id": it, "qty": 10, "price": 100000}]
        po = _doc(adm, "purchase_order", {"partner_id": sup, "lines": ln})
        assert po.status_code == 200, po.text
        gr = _doc(adm, "purchase_receipt", {"partner_id": sup, "ref_id": po.json()["id"], "warehouse_id": wh, "lines": ln})
        assert gr.status_code == 200, gr.text
        st = _stock(adm, it)
        assert st["qty"] == 10 and st["cost"] == 100000
        # second receipt at different price -> avg cost
        gr2 = _doc(adm, "purchase_receipt", {"partner_id": sup, "warehouse_id": wh,
                                             "lines": [{"item_id": it, "qty": 10, "price": 120000}]})
        assert gr2.status_code == 200
        assert _stock(adm, it)["cost"] == 110000
        pi = _doc(adm, "purchase_invoice", {"partner_id": sup, "ref_id": gr.json()["id"], "lines": ln})
        assert pi.status_code == 200, pi.text
        assert pi.json()["total"] == 1110000 and pi.json()["status"] == "Belum Lunas"
        S["pi"] = pi.json()
        pay = adm.post(f"{API}/payments/purchase", json={"date": D, "partner_id": sup, "cash_account": "1-1200",
                                                         "allocations": [{"invoice_id": pi.json()["id"], "amount": 500000}]})
        assert pay.status_code == 200, pay.text
        CLEAN["payments"].append(("purchase", pay.json()["id"]))
        assert _get_doc(adm, "purchase_invoice", pi.json()["id"])["status"] == "Sebagian"
        pr = _doc(adm, "purchase_return", {"partner_id": sup, "invoice_id": pi.json()["id"], "warehouse_id": wh,
                                           "lines": [{"item_id": it, "qty": 1, "price": 100000}]})
        assert pr.status_code == 200, pr.text
        inv = _get_doc(adm, "purchase_invoice", pi.json()["id"])
        assert inv["returned"] == 111000 and inv["balance"] == 499000
        assert _stock(adm, it)["qty"] == 19

    def test_overpay_rejected(self, adm):
        r = adm.post(f"{API}/payments/purchase", json={"date": D, "partner_id": S["suppliers"]["id"], "cash_account": "1-1200",
                                                       "allocations": [{"invoice_id": S["pi"]["id"], "amount": 9999999}]})
        assert r.status_code == 400


# ---------- Sales flow ----------
class TestSales:
    def test_flow(self, adm):
        cus, it, wh = S["customers"]["id"], S["items"]["id"], S["wh"]
        ln = [{"item_id": it, "qty": 3, "price": 200000}]
        q = _doc(adm, "sales_quote", {"partner_id": cus, "lines": ln})
        assert q.status_code == 200
        so = _doc(adm, "sales_order", {"partner_id": cus, "ref_id": q.json()["id"], "lines": ln})
        assert so.status_code == 200
        assert _get_doc(adm, "sales_quote", q.json()["id"])["status"] == "Diproses"
        before = _stock(adm, it)["qty"]
        do = _doc(adm, "sales_delivery", {"partner_id": cus, "ref_id": so.json()["id"], "warehouse_id": wh, "lines": ln})
        assert do.status_code == 200, do.text
        assert _stock(adm, it)["qty"] == before - 3
        inv = _doc(adm, "sales_invoice", {"partner_id": cus, "ref_id": do.json()["id"], "lines": ln})
        assert inv.status_code == 200, inv.text
        assert inv.json()["total"] == 666000
        assert _stock(adm, it)["qty"] == before - 3  # no double stock out
        iid = inv.json()["id"]
        p1 = adm.post(f"{API}/payments/sales", json={"date": D, "partner_id": cus, "cash_account": "1-1100",
                                                     "allocations": [{"invoice_id": iid, "amount": 300000}]})
        assert p1.status_code == 200
        CLEAN["payments"].append(("sales", p1.json()["id"]))
        assert _get_doc(adm, "sales_invoice", iid)["status"] == "Sebagian"
        sr = _doc(adm, "sales_return", {"partner_id": cus, "invoice_id": iid, "warehouse_id": wh,
                                        "lines": [{"item_id": it, "qty": 1, "price": 200000}]})
        assert sr.status_code == 200, sr.text
        assert _stock(adm, it)["qty"] == before - 2
        rem = _get_doc(adm, "sales_invoice", iid)["balance"]
        assert rem == 666000 - 300000 - 222000
        p2 = adm.post(f"{API}/payments/sales", json={"date": D, "partner_id": cus, "cash_account": "1-1100",
                                                     "allocations": [{"invoice_id": iid, "amount": rem}]})
        assert p2.status_code == 200
        CLEAN["payments"].append(("sales", p2.json()["id"]))
        assert _get_doc(adm, "sales_invoice", iid)["status"] == "Lunas"

    def test_insufficient_stock_delivery(self, adm):
        r = adm.post(f"{API}/docs/sales_delivery", json={"date": D, "partner_id": S["customers"]["id"], "warehouse_id": S["wh"],
                                                        "lines": [{"item_id": S["items"]["id"], "qty": 9999, "price": 1}]})
        assert r.status_code == 400 and "tidak cukup" in r.json()["detail"]


# ---------- Inventory ops ----------
class TestInventory:
    def test_adjust_and_transfer(self, adm):
        it, wh = S["items"]["id"], S["wh"]
        g1 = adm.get(f"{API}/master/warehouses").json()
        other = next(w["id"] for w in g1 if w["id"] != wh)
        q0 = _stock(adm, it)["qty"]
        a = adm.post(f"{API}/inventory/adjustments", json={"date": D, "warehouse_id": wh, "reason": "TEST",
                                                           "lines": [{"item_id": it, "qty": -1}]})
        assert a.status_code == 200, a.text
        assert _stock(adm, it)["qty"] == q0 - 1
        t = adm.post(f"{API}/inventory/transfers", json={"date": D, "from_warehouse": wh, "to_warehouse": other,
                                                         "lines": [{"item_id": it, "qty": 2}]})
        assert t.status_code == 200
        st = _stock(adm, it)
        assert st["per_warehouse"][other] == 2 and st["qty"] == q0 - 1
        bad = adm.post(f"{API}/inventory/transfers", json={"date": D, "from_warehouse": wh, "to_warehouse": other,
                                                           "lines": [{"item_id": it, "qty": 99999}]})
        assert bad.status_code == 400


# ---------- Fixed assets ----------
class TestAssets:
    def test_asset_lifecycle(self, adm):
        r = adm.post(f"{API}/assets", json={"name": "TEST_Asset", "acquisition_date": "2026-10-01", "cost": 1200000,
                                            "useful_life_months": 12, "salvage_value": 0, "asset_account": "1-2100",
                                            "accum_account": "1-2110", "expense_account": "6-1500", "pay_account": "1-1100"})
        assert r.status_code == 200, r.text
        aid = r.json()["id"]
        d = adm.post(f"{API}/assets/depreciation", json={"period": "2026-10"})
        assert d.status_code == 200, d.text  # new asset not yet depreciated for this period
        dup = adm.post(f"{API}/assets/depreciation", json={"period": "2026-10"})
        assert dup.status_code == 400
        a = next(x for x in adm.get(f"{API}/assets").json() if x["id"] == aid)
        assert a["accumulated"] == 100000 and a["book_value"] == 1100000
        dsp = adm.post(f"{API}/assets/{aid}/dispose", json={"date": "2026-10-31", "price": 1000000, "cash_account": "1-1100"})
        assert dsp.status_code == 200, dsp.text
        assert dsp.json()["gain"] == round(1000000 - a["book_value"], 2) and dsp.json()["status"] == "Dijual"
        assert adm.delete(f"{API}/assets/{aid}").status_code == 400


# ---------- Reports ----------
class TestReports:
    def test_balance_and_trial(self, adm):
        bs = adm.get(f"{API}/reports/balance-sheet").json()
        assert bs["balanced"] is True and abs(bs["total_assets"] - bs["total_liabilities_equity"]) < 0.01
        tb = adm.get(f"{API}/reports/trial-balance").json()
        assert abs(tb["total_debit"] - tb["total_credit"]) < 0.01

    @pytest.mark.parametrize("name", ["income-statement", "cash-flow", "sales", "purchase", "receivables",
                                      "payables", "inventory"])
    def test_reports_ok(self, adm, name):
        r = adm.get(f"{API}/reports/{name}")
        assert r.status_code == 200, r.text

    def test_ledger(self, adm):
        r = adm.get(f"{API}/reports/ledger", params={"account": "1-1100"}).json()
        assert r["account"]["code"] == "1-1100" and len(r["rows"]) > 0

    def test_cash_flow_closing_matches(self, adm):
        cf = adm.get(f"{API}/reports/cash-flow").json()
        dash = adm.get(f"{API}/dashboard").json()
        assert abs(cf["closing"] - dash["cash_total"]) < 0.01


# ---------- Roles ----------
class TestRoles:
    def _mk(self, adm, role):
        email = f"test_{role}@example.com"
        r = adm.post(f"{API}/users", json={"email": email, "name": f"TEST_{role}", "password": "Test@12345", "role": role})
        assert r.status_code == 200, r.text
        CLEAN["users"].append(r.json()["id"])
        lg = requests.post(f"{API}/auth/login", json={"email": email, "password": "Test@12345"})
        return h(lg.json()["access_token"])

    def test_viewer(self, adm):
        t = self._mk(adm, "viewer")
        assert requests.get(f"{API}/dashboard", headers=t).status_code == 200
        assert requests.post(f"{API}/master/customers", headers=t, json={"code": "TEST_V", "name": "x"}).status_code == 403
        assert requests.post(f"{API}/cash", headers=t, json={}).status_code == 403
        assert requests.post(f"{API}/journals", headers=t, json={}).status_code == 403

    def test_kasir(self, adm):
        t = self._mk(adm, "kasir")
        r = requests.post(f"{API}/cash", headers=t, json={"kind": "receipt", "date": D, "cash_account": "1-1100",
                                                          "description": "TEST_kasir",
                                                          "lines": [{"account_code": "7-1000", "amount": 1000}]})
        assert r.status_code == 200
        CLEAN["cash"].append(r.json()["id"])
        assert requests.post(f"{API}/docs/sales_invoice", headers=t, json={}).status_code == 403
        assert requests.post(f"{API}/journals", headers=t, json={}).status_code == 403
        # kasir allowed on payments (validation error, not 403)
        assert requests.post(f"{API}/payments/sales", headers=t, json={"date": D}).status_code == 400

    def test_akuntan(self, adm):
        t = self._mk(adm, "akuntan")
        assert requests.get(f"{API}/users", headers=t).status_code == 403
        assert requests.put(f"{API}/company", headers=t, json={"name": "x"}).status_code == 403
        assert requests.post(f"{API}/journals", headers=t, json={}).status_code == 400

    def test_company_update(self, adm):
        cur = adm.get(f"{API}/company").json()
        r = adm.put(f"{API}/company", json={"phone": "TEST_123"})
        assert r.status_code == 200 and r.json()["phone"] == "TEST_123"
        adm.put(f"{API}/company", json={"phone": cur.get("phone", "")})


def test_zz_cleanup_then_balanced(adm):
    # final check that balance sheet stays balanced (cleanup runs on fixture teardown)
    assert adm.get(f"{API}/reports/balance-sheet").json()["balanced"] is True
