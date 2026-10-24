# Iteration 2: Excel export per report (/api/reports/{name}/xlsx) + monthly period lock (Tutup Buku) regression tests
import os
import io
import pytest
import requests
from openpyxl import load_workbook

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}
S = {}
CLEAN = {"payments": [], "docs": [], "cash": [], "journals": [], "assets": [], "users": [], "masters": []}
JSK = "ef47eeff13f64f6cb1f6d9600e924ed8"  # seeded service item
BRG = "9b62a0f336c54cf0bba49b814b9d1a93"  # seeded goods item BRG-002
GDG1, GDG2 = "7b56cc7e0782485f806c2b561ca9079a", "e8634d05806841098b6bd2b87967f547"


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
    # safety: unlock everything back to 2025-12-31
    lu = s.get(f"{API}/period-lock").json()["locked_until"]
    if lu and lu >= "2026-01-01":
        s.post(f"{API}/period-lock/reopen", json={"period": "2026-01", "notes": "TEST_cleanup"})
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
    for ent, mid in CLEAN["masters"]:
        s.delete(f"{API}/master/{ent}/{mid}")
    for uid in CLEAN["users"]:
        s.delete(f"{API}/users/{uid}")


def cells(content):
    wb = load_workbook(io.BytesIO(content))
    ws = wb.active
    return [[c for c in row] for row in ws.iter_rows(values_only=True)]


def row_with(rows, label):
    for r in rows:
        if any(isinstance(c, str) and c == label for c in r):
            return [c for c in r if isinstance(c, (int, float))]
    return None


# ---------- Excel export ----------
XLSX_CASES = [
    ("balance-sheet", "TOTAL ASET", lambda d: d["total_assets"]),
    ("income-statement", "LABA (RUGI) BERSIH", lambda d: d["net_profit"]),
    ("cash-flow", "Saldo Kas & Bank Akhir", lambda d: d["closing"]),
    ("trial-balance", "TOTAL", lambda d: d["total_debit"]),
    ("ledger", "TOTAL / SALDO AKHIR", lambda d: d["closing"]),
    ("sales", "TOTAL", lambda d: d["total"]),
    ("purchase", "TOTAL", lambda d: d["total"]),
    ("receivables", "TOTAL", lambda d: d["total"]),
    ("payables", "TOTAL", lambda d: d["total"]),
    ("inventory", "TOTAL NILAI PERSEDIAAN", lambda d: d["total_value"]),
]


class TestXlsx:
    @pytest.mark.parametrize("name,label,getter", XLSX_CASES)
    def test_xlsx_matches_json(self, adm, name, label, getter):
        qs = "start=2026-01-01&end=2026-10-24&account=1-1200"
        j = adm.get(f"{API}/reports/{name}?{qs}")
        assert j.status_code == 200
        x = adm.get(f"{API}/reports/{name}/xlsx?{qs}")
        assert x.status_code == 200, x.text
        assert "spreadsheetml" in x.headers["content-type"]
        assert "attachment" in x.headers.get("content-disposition", "") and ".xlsx" in x.headers["content-disposition"]
        rows = cells(x.content)
        nums = row_with(rows, label)
        assert nums is not None, f"label {label} not found"
        assert abs(nums[-1 if name != "trial-balance" else 0] - getter(j.json())) < 0.01

    def test_xlsx_trial_balance_credit(self, adm):
        j = adm.get(f"{API}/reports/trial-balance?end=2026-10-24").json()
        rows = cells(adm.get(f"{API}/reports/trial-balance/xlsx?end=2026-10-24").content)
        assert row_with(rows, "TOTAL") == [j["total_debit"], j["total_credit"]]
        assert len([r for r in rows if r[0] and str(r[0])[:2] in ("1-", "2-", "3-", "4-", "5-", "6-", "7-", "8-")]) == len(j["rows"])

    def test_xlsx_balance_sheet_header_and_le(self, adm):
        j = adm.get(f"{API}/reports/balance-sheet?end=2026-06-30").json()
        rows = cells(adm.get(f"{API}/reports/balance-sheet/xlsx?end=2026-06-30").content)
        assert rows[1][0] == "Neraca" and "2026-06-30" in rows[2][0]
        assert row_with(rows, "TOTAL KEWAJIBAN & EKUITAS")[-1] == j["total_liabilities_equity"]

    def test_xlsx_unknown_and_noauth(self, adm):
        assert adm.get(f"{API}/reports/foo/xlsx").status_code == 404
        assert requests.get(f"{API}/reports/sales/xlsx").status_code in (401, 403)

    def test_xlsx_ledger_without_account(self, adm):
        r = adm.get(f"{API}/reports/ledger/xlsx")
        print("ledger xlsx without account:", r.status_code)
        assert r.status_code in (200, 400)


# ---------- Period lock ----------
class TestPeriodLock:
    def test_00_setup_records_in_aug(self, adm):
        lu = adm.get(f"{API}/period-lock").json()["locked_until"]
        assert lu < "2026-08-01", f"unexpected existing lock {lu}"
        c = adm.post(f"{API}/master/customers", json={"code": "TEST_CL1", "name": "TEST_Closing Cust"})
        assert c.status_code == 200, c.text
        S["cus"] = c.json()["id"]
        CLEAN["masters"].append(("customers", S["cus"]))
        j = adm.post(f"{API}/journals", json={"date": "2026-08-10", "description": "TEST_lock jurnal", "type": "general",
                                              "lines": [{"account_code": "1-1100", "debit": 1000}, {"account_code": "1-1200", "credit": 1000}]})
        assert j.status_code == 200, j.text
        S["j"] = j.json()["id"]
        CLEAN["journals"].append(S["j"])
        cs = adm.post(f"{API}/cash", json={"kind": "transfer", "date": "2026-08-11", "cash_account": "1-1200", "to_account": "1-1100",
                                           "amount": 1000, "description": "TEST_lock cash"})
        assert cs.status_code == 200, cs.text
        S["cash"] = cs.json()["id"]
        CLEAN["cash"].append(S["cash"])
        inv = adm.post(f"{API}/docs/sales_invoice", json={"date": "2026-08-05", "partner_id": S["cus"], "tax_rate": 0,
                                                          "lines": [{"item_id": JSK, "qty": 1, "price": 50000}]})
        assert inv.status_code == 200, inv.text
        S["inv"] = inv.json()["id"]
        CLEAN["docs"].append(("sales_invoice", S["inv"]))
        q = adm.post(f"{API}/docs/sales_quote", json={"date": "2026-08-06", "partner_id": S["cus"], "tax_rate": 0,
                                                      "lines": [{"item_id": JSK, "qty": 1, "price": 1000}]})
        assert q.status_code == 200
        S["quote"] = q.json()["id"]
        CLEAN["docs"].append(("sales_quote", S["quote"]))
        p = adm.post(f"{API}/payments/sales", json={"date": "2026-08-07", "partner_id": S["cus"], "cash_account": "1-1100",
                                                    "allocations": [{"invoice_id": S["inv"], "amount": 10000}]})
        assert p.status_code == 200, p.text
        S["pay"] = p.json()["id"]
        CLEAN["payments"].append(("sales", S["pay"]))
        a = adm.post(f"{API}/assets", json={"name": "TEST_Lock Asset", "acquisition_date": "2026-08-10", "cost": 1200000,
                                            "useful_life_months": 12, "salvage_value": 0, "asset_account": "1-2200",
                                            "accum_account": "1-2210", "expense_account": "6-1300", "pay_account": "1-1200"})
        if a.status_code != 200:
            accs = [x["code"] for x in adm.get(f"{API}/master/accounts").json()]
            print("asset create failed", a.text, accs)
        assert a.status_code == 200, a.text
        S["asset"] = a.json()["id"]
        CLEAN["assets"].append(S["asset"])

    def test_01_validation(self, adm):
        assert adm.post(f"{API}/period-lock/close", json={"period": "2026-11"}).status_code == 400
        assert adm.post(f"{API}/period-lock/close", json={"period": "2026-13"}).status_code == 400
        assert adm.post(f"{API}/period-lock/close", json={"period": "abc"}).status_code == 400
        assert adm.post(f"{API}/period-lock/reopen", json={"period": "2026-09"}).status_code == 400

    def test_02_close_aug(self, adm):
        r = adm.post(f"{API}/period-lock/close", json={"period": "2026-08", "notes": "TEST_close"})
        assert r.status_code == 200, r.text
        assert r.json()["locked_until"] == "2026-08-31"
        g = adm.get(f"{API}/period-lock?year=2026").json()
        assert g["locked_until"] == "2026-08-31"
        m = {x["period"]: x["closed"] for x in g["months"]}
        assert m["2026-08"] and m["2026-01"] and not m["2026-09"]
        assert g["log"][0]["action"] == "Tutup Buku" and g["log"][0]["notes"] == "TEST_close"
        dup = adm.post(f"{API}/period-lock/close", json={"period": "2026-08"})
        assert dup.status_code == 400 and "sudah ditutup" in dup.json()["detail"]
        assert adm.post(f"{API}/period-lock/close", json={"period": "2026-07"}).status_code == 400

    def _423(self, r, label):
        assert r.status_code == 423, f"{label}: {r.status_code} {r.text}"
        assert "tutup buku" in r.json()["detail"]

    def test_03_creates_blocked(self, adm):
        jl = [{"account_code": "1-1100", "debit": 1000}, {"account_code": "1-1200", "credit": 1000}]
        self._423(adm.post(f"{API}/journals", json={"date": "2026-08-31", "description": "TEST_x", "lines": jl}), "journal on lock day")
        self._423(adm.post(f"{API}/journals", json={"date": "2026-03-01", "description": "TEST_x", "lines": jl}), "journal earlier month")
        self._423(adm.post(f"{API}/cash", json={"kind": "receipt", "date": "2026-08-15", "cash_account": "1-1100",
                                                "lines": [{"account_code": "4-1100", "amount": 100}], "description": "TEST_x"}), "cash")
        for dt in ("sales_quote", "sales_order", "sales_invoice", "purchase_order"):
            body = {"date": "2026-08-15", "partner_id": S["cus"], "tax_rate": 0, "lines": [{"item_id": JSK, "qty": 1, "price": 100}]}
            self._423(adm.post(f"{API}/docs/{dt}", json=body), dt)
        self._423(adm.post(f"{API}/payments/sales", json={"date": "2026-08-20", "partner_id": S["cus"], "cash_account": "1-1100",
                                                          "allocations": [{"invoice_id": S["inv"], "amount": 1000}]}), "payment")
        self._423(adm.post(f"{API}/inventory/adjustments", json={"date": "2026-08-15", "warehouse_id": GDG1, "reason": "TEST_x",
                                                                 "lines": [{"item_id": BRG, "qty": 1}]}), "adjustment")
        self._423(adm.post(f"{API}/inventory/transfers", json={"date": "2026-08-15", "from_warehouse": GDG1, "to_warehouse": GDG2,
                                                               "lines": [{"item_id": BRG, "qty": 1}]}), "transfer")
        self._423(adm.post(f"{API}/assets", json={"name": "TEST_x", "acquisition_date": "2026-08-15", "cost": 1000,
                                                  "useful_life_months": 12, "salvage_value": 0, "asset_account": "1-2200",
                                                  "accum_account": "1-2210", "expense_account": "6-1300", "pay_account": "1-1200"}), "asset")
        self._423(adm.post(f"{API}/assets/depreciation", json={"period": "2026-08"}), "depreciation")
        self._423(adm.post(f"{API}/assets/{S['asset']}/dispose", json={"date": "2026-08-20", "price": 0}), "dispose")
        op = adm.get(f"{API}/opening-balance").json()
        self._423(adm.post(f"{API}/opening-balance", json={"date": op["date"], "balances": op["balances"]}), "opening")
        self._423(adm.post(f"{API}/opening-balance", json={"date": "2026-09-01", "balances": op["balances"]}), "opening moved")

    def test_04_deletes_blocked(self, adm):
        self._423(adm.delete(f"{API}/journals/{S['j']}"), "del journal")
        self._423(adm.delete(f"{API}/cash/{S['cash']}"), "del cash")
        self._423(adm.delete(f"{API}/docs/sales_quote/{S['quote']}"), "del quote")
        self._423(adm.delete(f"{API}/docs/sales_invoice/{S['inv']}"), "del invoice")
        self._423(adm.delete(f"{API}/payments/sales/{S['pay']}"), "del payment")
        self._423(adm.delete(f"{API}/assets/{S['asset']}"), "del asset")

    def test_05_after_lock_ok(self, adm):
        j = adm.post(f"{API}/journals", json={"date": "2026-09-01", "description": "TEST_after", "type": "general",
                                              "lines": [{"account_code": "1-1100", "debit": 500}, {"account_code": "1-1200", "credit": 500}]})
        assert j.status_code == 200, j.text
        assert adm.delete(f"{API}/journals/{j.json()['id']}").status_code == 200
        p = adm.post(f"{API}/payments/sales", json={"date": "2026-09-10", "partner_id": S["cus"], "cash_account": "1-1100",
                                                    "allocations": [{"invoice_id": S["inv"], "amount": 1000}]})
        assert p.status_code == 200, p.text  # payment in open month for invoice in closed month
        assert adm.delete(f"{API}/payments/sales/{p.json()['id']}").status_code == 200
        q = adm.post(f"{API}/docs/sales_quote", json={"date": "2026-09-02", "partner_id": S["cus"], "tax_rate": 0,
                                                      "lines": [{"item_id": JSK, "qty": 1, "price": 100}]})
        assert q.status_code == 200
        assert adm.delete(f"{API}/docs/sales_quote/{q.json()['id']}").status_code == 200
        c = adm.post(f"{API}/cash", json={"kind": "transfer", "date": "2026-09-03", "cash_account": "1-1200", "to_account": "1-1100",
                                          "amount": 100, "description": "TEST_after cash"})
        assert c.status_code == 200
        assert adm.delete(f"{API}/cash/{c.json()['id']}").status_code == 200
        # reports still render with lock
        assert adm.get(f"{API}/reports/balance-sheet").json()["balanced"] is True

    def test_06_reconcile_toggle_closed_period(self, adm):
        # informational: is reconcile flag on a closed-period journal guarded?
        r = adm.post(f"{API}/reconcile/toggle", json={"journal_id": S["j"], "account": "1-1100", "value": True})
        print("reconcile toggle on closed journal:", r.status_code)
        adm.post(f"{API}/reconcile/toggle", json={"journal_id": S["j"], "account": "1-1100", "value": False})

    def test_07_roles(self, adm):
        tok = {}
        for role in ("akuntan", "kasir", "viewer"):
            email = f"test_lock_{role}@example.com"
            r = adm.post(f"{API}/users", json={"email": email, "name": f"TEST_{role}", "password": "Test@12345", "role": role})
            assert r.status_code == 200, r.text
            CLEAN["users"].append(r.json()["id"])
            tok[role] = login(email, "Test@12345")
        for role in ("kasir", "viewer"):
            assert tok[role].post(f"{API}/period-lock/close", json={"period": "2026-09"}).status_code == 403
            assert tok[role].post(f"{API}/period-lock/reopen", json={"period": "2026-08"}).status_code == 403
            assert tok[role].get(f"{API}/period-lock").status_code == 200
        ak = tok["akuntan"]
        r = ak.post(f"{API}/period-lock/close", json={"period": "2026-09", "notes": "TEST_akuntan"})
        assert r.status_code == 200 and r.json()["locked_until"] == "2026-09-30"
        assert ak.post(f"{API}/period-lock/reopen", json={"period": "2026-09"}).status_code == 403
        # kasir cash in closed Sept -> 423
        k = tok["kasir"].post(f"{API}/cash", json={"kind": "transfer", "date": "2026-09-15", "cash_account": "1-1200",
                                                   "to_account": "1-1100", "amount": 100, "description": "TEST_k"})
        assert k.status_code == 423

    def test_08_reopen_sep_then_aug(self, adm):
        r = adm.post(f"{API}/period-lock/reopen", json={"period": "2026-09", "notes": "TEST_reopen"})
        assert r.status_code == 200 and r.json()["locked_until"] == "2026-08-31"
        g = adm.get(f"{API}/period-lock").json()
        assert g["log"][0]["action"] == "Buka Kembali"
        assert adm.post(f"{API}/journals", json={"date": "2026-08-31", "description": "TEST_x", "lines": [
            {"account_code": "1-1100", "debit": 1}, {"account_code": "1-1200", "credit": 1}]}).status_code == 423
        # reopen Aug -> lock moves to July 31 and Aug records editable again
        r = adm.post(f"{API}/period-lock/reopen", json={"period": "2026-08"})
        assert r.status_code == 200 and r.json()["locked_until"] == "2026-07-31"
        assert adm.delete(f"{API}/payments/sales/{S['pay']}").status_code == 200
        CLEAN["payments"].clear()
        assert adm.delete(f"{API}/docs/sales_quote/{S['quote']}").status_code == 200
        assert adm.delete(f"{API}/docs/sales_invoice/{S['inv']}").status_code == 200
        CLEAN["docs"].clear()
        assert adm.delete(f"{API}/assets/{S['asset']}").status_code == 200
        CLEAN["assets"].clear()
        assert adm.delete(f"{API}/cash/{S['cash']}").status_code == 200
        CLEAN["cash"].clear()
        assert adm.delete(f"{API}/journals/{S['j']}").status_code == 200
        CLEAN["journals"].clear()
        # July still locked
        assert adm.post(f"{API}/journals", json={"date": "2026-07-31", "description": "TEST_x", "lines": [
            {"account_code": "1-1100", "debit": 1}, {"account_code": "1-1200", "credit": 1}]}).status_code == 423

    def test_09_reopen_all(self, adm):
        r = adm.post(f"{API}/period-lock/reopen", json={"period": "2026-01", "notes": "TEST_cleanup"})
        assert r.status_code == 200 and r.json()["locked_until"] == "2025-12-31"
        assert adm.get(f"{API}/reports/balance-sheet").json()["balanced"] is True
