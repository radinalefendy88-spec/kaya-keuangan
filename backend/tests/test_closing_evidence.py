# Iteration 7: Syarat Tutup Buku (close blocked while transactions lack evidence, admin force+notes)
# + /period-lock/check range + month missing counts. Cleans period_lock settings/logs, attachments, TEST_ users.
import os
import uuid
import pytest
import requests
from pymongo import MongoClient
from dotenv import dotenv_values

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "radinalefendy88@gmail.com", "password": "Gatensi@2026"}
ENV = dotenv_values("/app/backend/.env")
MDB = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
SEED = {"2026-08": 2, "2026-09": 3, "2026-10": 5}
CLEAN = {"users": [], "atts": []}
S = {}


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def adm():
    assert MDB.settings.find_one({"_id": "period_lock"}) is None, "pre-existing lock; aborting"
    s = login(ADMIN["email"], ADMIN["password"])
    yield s
    MDB.settings.delete_one({"_id": "period_lock"})
    MDB.period_lock_log.delete_many({})
    for uid in CLEAN["users"]:
        s.delete(f"{API}/users/{uid}")
    ids = CLEAN["atts"]
    if ids:
        for c in ("cash_tx", "documents", "journals"):
            MDB[c].update_many({"attachments.id": {"$in": ids}}, {"$pull": {"attachments": {"id": {"$in": ids}}}})
        MDB.attachments.update_many({"id": {"$in": ids}}, {"$set": {"is_deleted": True}})


def role(adm, r):
    if r not in S:
        email = f"test_{r}_{uuid.uuid4().hex[:6]}@example.com"
        x = adm.post(f"{API}/users", json={"email": email, "name": f"TEST_{r}", "password": "Passw0rd!x", "role": r})
        assert x.status_code == 200, x.text
        CLEAN["users"].append(x.json()["id"])
        S[r] = login(email, "Passw0rd!x")
    return S[r]


def attach(s, row):
    a = s.post(f"{API}/attachments", files={"file": ("nota.jpg", open("/app/tests/fixtures/nota.jpg", "rb").read(), "image/jpeg")})
    assert a.status_code == 200, a.text
    CLEAN["atts"].append(a.json()["id"])
    r = s.post(f"{API}/attachments/link", json={"target_type": row["target_type"], "target_id": row["id"], "attachment_ids": [a.json()["id"]]})
    return r


def close(s, period, **kw):
    return s.post(f"{API}/period-lock/close", json={"period": period, **kw})


# ---- month counts / check ----
def test_months_missing_counts(adm):
    r = adm.get(f"{API}/period-lock", params={"year": "2026"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["locked_until"] == ""
    m = {x["period"]: x["missing"] for x in d["months"]}
    assert len(m) == 12
    for p, n in SEED.items():
        assert m[p] == n, (p, m[p])
    assert sum(m.values()) == 10, m


def test_check_range_no_lock(adm):
    r = adm.get(f"{API}/period-lock/check", params={"period": "2026-10"})
    assert r.status_code == 200
    rows = r.json()["missing"]
    assert len(rows) == 10
    assert all(x["date"] <= "2026-10-31" for x in rows)
    assert len(adm.get(f"{API}/period-lock/check", params={"period": "2026-08"}).json()["missing"]) == 2
    assert adm.get(f"{API}/period-lock/check", params={"period": "2026-13"}).status_code == 400


def test_close_blocked_409(adm):
    r = close(adm, "2026-08")
    assert r.status_code == 409, r.text
    assert "2 transaksi" in r.text and "tutup paksa" in r.text
    assert MDB.settings.find_one({"_id": "period_lock"}) is None


def test_admin_force_without_notes_409(adm):
    assert close(adm, "2026-08", force=True).status_code == 409
    assert close(adm, "2026-08", force=True, notes="   ").status_code == 409
    assert close(adm, "2026-08", notes="alasan").status_code == 409  # notes without force


def test_akuntan_force_409(adm):
    ak = role(adm, "akuntan")
    r = close(ak, "2026-08", force=True, notes="alasan akuntan")
    assert r.status_code == 409, r.text
    assert "minta Admin" in r.text
    assert MDB.settings.find_one({"_id": "period_lock"}) is None


def test_viewer_cannot_close(adm):
    assert close(role(adm, "viewer"), "2026-08").status_code == 403


def test_admin_force_close_ok(adm):
    r = close(adm, "2026-08", force=True, notes="TEST_ bukti menyusul")
    assert r.status_code == 200, r.text
    assert r.json() == {"locked_until": "2026-08-31", "missing": 2}
    log = adm.get(f"{API}/period-lock", params={"year": "2026"}).json()["log"][0]
    assert log["action"] == "Tutup Buku" and log["period"] == "2026-08"
    assert log["notes"] == "[Tutup paksa: 2 transaksi tanpa bukti] TEST_ bukti menyusul"


def test_check_range_after_lock(adm):
    rows = adm.get(f"{API}/period-lock/check", params={"period": "2026-10"}).json()["missing"]
    assert len(rows) == 8 and all(x["date"] > "2026-08-31" for x in rows)
    assert close(adm, "2026-08").status_code == 400  # already closed


def test_close_after_all_evidence_normal(adm):
    rows = adm.get(f"{API}/period-lock/check", params={"period": "2026-09"}).json()["missing"]
    assert len(rows) == 3
    for row in rows:
        r = attach(adm, row)
        assert r.status_code == 200, r.text
    assert adm.get(f"{API}/period-lock/check", params={"period": "2026-09"}).json()["missing"] == []
    ak = role(adm, "akuntan")
    r = close(ak, "2026-09", notes="normal")
    assert r.status_code == 200, r.text
    assert r.json() == {"locked_until": "2026-09-30", "missing": 0}
    log = adm.get(f"{API}/period-lock", params={"year": "2026"}).json()["log"][0]
    assert log["notes"] == "normal"


def test_close_future_month(adm):
    assert close(adm, "2027-01", force=True, notes="x").status_code == 400


def test_reopen_and_counts(adm):
    assert role(adm, "akuntan").post(f"{API}/period-lock/reopen", json={"period": "2026-08"}).status_code == 403
    r = adm.post(f"{API}/period-lock/reopen", json={"period": "2026-08", "notes": "TEST_ reopen"})
    assert r.status_code == 200 and r.json()["locked_until"] == "2026-07-31"
    m = {x["period"]: x for x in adm.get(f"{API}/period-lock", params={"year": "2026"}).json()["months"]}
    assert m["2026-08"]["missing"] == 2 and m["2026-09"]["missing"] == 0 and m["2026-10"]["missing"] == 5
    assert not m["2026-08"]["closed"] and m["2026-07"]["closed"]
    # now closing 2026-09 must count August again
    r = close(adm, "2026-09")
    assert r.status_code == 409 and "2 transaksi" in r.text
