# Iteration 6: Cek Kelengkapan Bukti (/api/attachment-gallery/missing) + Lampirkan ke transaksi (/api/attachments/link)
# + regression of create_journal with attachment_ids. No AI calls. Cleans seed attachments via Mongo in teardown.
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
EXPECTED = {"PI/2026/0002", "INV/2026/0003", "BKK/2026/0003", "BKK/2026/0004", "BKM/2026/0001"}
CLEAN = {"journals": [], "users": [], "atts": []}
S = {}


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def jpg():
    return open("/app/tests/fixtures/nota.jpg", "rb").read()


@pytest.fixture(scope="module")
def adm():
    s = login(ADMIN["email"], ADMIN["password"])
    yield s
    for jid in CLEAN["journals"]:
        s.delete(f"{API}/journals/{jid}")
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


def upload(s):
    r = s.post(f"{API}/attachments", files={"file": ("nota.jpg", jpg(), "image/jpeg")})
    assert r.status_code == 200, r.text
    CLEAN["atts"].append(r.json()["id"])
    return r.json()


def missing(s, m="2026-10"):
    r = s.get(f"{API}/attachment-gallery/missing", params={"month": m})
    assert r.status_code == 200, r.text
    return r.json()


# ---- missing list ----
def test_missing_seed_list(adm):
    rows = missing(adm)
    nums = {r["number"] for r in rows}
    assert nums == EXPECTED, nums
    for r in rows:
        assert r["target_type"] in ("cash", "doc") and r["id"] and r["link"].startswith(("/cash/", "/doc/"))
        assert "_id" not in r
    assert [r["date"] for r in rows] == sorted(r["date"] for r in rows)


@pytest.mark.parametrize("m", ["2026-13", "abc", "2026/10", "2026-1"])
def test_missing_invalid_month(adm, m):
    assert adm.get(f"{API}/attachment-gallery/missing", params={"month": m}).status_code == 400


def test_missing_requires_month_and_auth(adm):
    assert adm.get(f"{API}/attachment-gallery/missing").status_code in (400, 422)
    assert requests.get(f"{API}/attachment-gallery/missing", params={"month": "2026-10"}).status_code in (401, 403)


def test_missing_viewer_can_read(adm):
    assert {r["number"] for r in missing(role(adm, "viewer"))} == EXPECTED


# ---- link permissions / validation ----
def test_link_invalid_target(adm):
    a = upload(adm)
    assert adm.post(f"{API}/attachments/link", json={"target_type": "foo", "target_id": "x", "attachment_ids": [a["id"]]}).status_code == 400
    assert adm.post(f"{API}/attachments/link", json={"target_type": "cash", "target_id": "nope", "attachment_ids": [a["id"]]}).status_code == 404
    assert adm.post(f"{API}/attachments/link", json={"target_type": "doc", "target_id": "nope", "attachment_ids": [a["id"]]}).status_code == 404
    S["spare_att"] = a


def test_link_viewer_forbidden(adm):
    v = role(adm, "viewer")
    row = next(r for r in missing(adm) if r["target_type"] == "cash")
    r = v.post(f"{API}/attachments/link", json={"target_type": "cash", "target_id": row["id"], "attachment_ids": []})
    assert r.status_code == 403, r.text


def test_link_kasir_doc_forbidden(adm):
    k = role(adm, "kasir")
    a = upload(k)
    row = next(r for r in missing(adm) if r["number"] == "PI/2026/0002")
    r = k.post(f"{API}/attachments/link", json={"target_type": "doc", "target_id": row["id"], "attachment_ids": [a["id"]]})
    assert r.status_code == 403, r.text
    S["kasir_att"] = a
    # attachment must still be unlinked
    assert MDB.attachments.find_one({"id": a["id"]})["journal_id"] is None


def test_link_kasir_cash_ok_and_journal_updated(adm):
    k = role(adm, "kasir")
    a = S["kasir_att"]
    row = next(r for r in missing(adm) if r["number"] == "BKK/2026/0003")
    r = k.post(f"{API}/attachments/link", json={"target_type": "cash", "target_id": row["id"], "attachment_ids": [a["id"]]})
    assert r.status_code == 200, r.text
    assert [x["id"] for x in r.json()["attachments"]] == [a["id"]]
    assert "BKK/2026/0003" not in {x["number"] for x in missing(adm)}
    cash = next(c for c in adm.get(f"{API}/cash?kind=payment").json() if c["id"] == row["id"])
    assert [x["id"] for x in cash["attachments"]] == [a["id"]]
    j = MDB.journals.find_one({"source_id": row["id"]})
    assert j and a["id"] in [x["id"] for x in j.get("attachments", [])]
    g = adm.get(f"{API}/attachment-gallery", params={"year": "2026", "month": "2026-10"}).json()
    items = g["items"] if isinstance(g, dict) else g
    assert any(i["id"] == a["id"] and i["number"] == "BKK/2026/0003" for i in items), items


def test_link_admin_doc_appends(adm):
    row = next(r for r in missing(adm) if r["number"] == "PI/2026/0002")
    a1, a2 = upload(adm), upload(adm)
    r = adm.post(f"{API}/attachments/link", json={"target_type": "doc", "target_id": row["id"], "attachment_ids": [a1["id"]]})
    assert r.status_code == 200, r.text
    r = adm.post(f"{API}/attachments/link", json={"target_type": "doc", "target_id": row["id"], "attachment_ids": [a2["id"]]})
    assert r.status_code == 200
    assert [x["id"] for x in r.json()["attachments"]] == [a1["id"], a2["id"]]
    d = MDB.documents.find_one({"id": row["id"]})
    assert [x["id"] for x in d["attachments"]] == [a1["id"], a2["id"]]
    for j in MDB.journals.find({"source_id": row["id"]}):
        assert {a1["id"], a2["id"]} <= {x["id"] for x in j.get("attachments", [])}
    assert "PI/2026/0002" not in {x["number"] for x in missing(adm)}


def test_link_reuse_linked_attachment_ignored(adm):
    # already-linked attachment cannot be re-linked elsewhere
    row = next(r for r in missing(adm) if r["number"] == "BKM/2026/0001")
    r = adm.post(f"{API}/attachments/link", json={"target_type": "cash", "target_id": row["id"], "attachment_ids": [S["kasir_att"]["id"]]})
    print("reuse linked:", r.status_code, r.text[:200])
    assert r.status_code in (200, 400)
    assert "BKM/2026/0001" in {x["number"] for x in missing(adm)}


def test_link_empty_ids(adm):
    row = next(r for r in missing(adm) if r["number"] == "BKM/2026/0001")
    r = adm.post(f"{API}/attachments/link", json={"target_type": "cash", "target_id": row["id"], "attachment_ids": []})
    print("empty ids:", r.status_code, r.text[:200])
    assert r.status_code in (200, 400)


def test_link_journal_target(adm):
    a = upload(adm)
    r = adm.post(f"{API}/journals", json={"date": "2026-10-05", "description": "TEST_ link target", "type": "general",
                                          "lines": [{"account_code": "6-1400", "debit": 1000, "credit": 0},
                                                    {"account_code": "1-1100", "debit": 0, "credit": 1000}]})
    assert r.status_code == 200, r.text
    jid = r.json()["id"]
    CLEAN["journals"].append(jid)
    r = adm.post(f"{API}/attachments/link", json={"target_type": "journal", "target_id": jid, "attachment_ids": [a["id"]]})
    assert r.status_code == 200, r.text
    assert MDB.journals.find_one({"id": jid})["attachments"][0]["id"] == a["id"]


# ---- regression: create_journal with attachment_ids ----
def test_create_journal_with_attachment(adm):
    a = upload(adm)
    r = adm.post(f"{API}/journals", json={"date": "2026-10-06", "description": "TEST_ nota journal", "type": "general",
                                          "attachment_ids": [a["id"]],
                                          "lines": [{"account_code": "6-1400", "debit": 5000, "credit": 0},
                                                    {"account_code": "1-1100", "debit": 0, "credit": 5000}]})
    assert r.status_code == 200, r.text
    j = r.json()
    CLEAN["journals"].append(j["id"])
    assert [x["id"] for x in j["attachments"]] == [a["id"]]
    assert MDB.attachments.find_one({"id": a["id"]})["journal_id"] == j["id"]
    assert MDB.journals.find_one({"id": j["id"]})["source_type"] == "receipt"


def test_create_journal_invalid_releases_attachment(adm):
    a = upload(adm)
    r = adm.post(f"{API}/journals", json={"date": "2026-10-06", "description": "TEST_ unbalanced", "type": "general",
                                          "attachment_ids": [a["id"]],
                                          "lines": [{"account_code": "6-1400", "debit": 5000, "credit": 0},
                                                    {"account_code": "1-1100", "debit": 0, "credit": 10}]})
    assert r.status_code == 400, r.text
    assert MDB.attachments.find_one({"id": a["id"]})["journal_id"] is None


def test_create_manual_journal_no_attachment(adm):
    r = adm.post(f"{API}/journals", json={"date": "2026-10-07", "description": "TEST_ manual", "type": "general",
                                          "lines": [{"account_code": "6-1400", "debit": 700, "credit": 0},
                                                    {"account_code": "1-1100", "debit": 0, "credit": 700}]})
    assert r.status_code == 200, r.text
    CLEAN["journals"].append(r.json()["id"])
    assert not r.json().get("attachments")
