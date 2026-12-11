import os
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, APIRouter, Depends, Request, Body, Response, UploadFile, File, Query
from starlette.middleware.cors import CORSMiddleware

from core import (db, client, new_id, now_iso, r2, bad, valid_date, hash_password, verify_password, make_token,
                  decode_token, get_current_user, writer, ensure, PERMS, ROLES)
import accounting as acc
import reports as rep
import reports_xlsx
import journal_tools as jt
from core import add_days
from seed import seed_admin, seed_data

app = FastAPI()
api = APIRouter(prefix="/api")


def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def year_start():
    return today()[:4] + "-01-01"


def with_perms(u):
    return {**u, "perms": PERMS.get(u.get("role"), [])}


# ---------- Auth ----------
@api.post("/auth/login")
async def login(request: Request, data: dict = Body(...)):
    email = str(data.get("email", "")).strip().lower()
    ident = email
    att = await db.login_attempts.find_one({"identifier": ident})
    if att and att.get("count", 0) >= 5 and att.get("locked_until", "") > now_iso():
        bad("Terlalu banyak percobaan. Coba lagi dalam 15 menit.", 429)
    u = await db.users.find_one({"email": email})
    if not u or not verify_password(str(data.get("password", "")), u["password_hash"]):
        cnt = (att or {}).get("count", 0) + 1
        lock = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat() if cnt >= 5 else ""
        await db.login_attempts.update_one({"identifier": ident}, {"$set": {"count": cnt, "locked_until": lock}},
                                           upsert=True)
        bad("Email atau kata sandi salah", 401)
    if not u.get("active", True):
        bad("Akun dinonaktifkan. Hubungi admin.", 403)
    await db.login_attempts.delete_many({"identifier": ident})
    user = {k: v for k, v in u.items() if k not in ("_id", "password_hash")}
    return {"access_token": make_token(u["id"], "access", timedelta(hours=8)),
            "refresh_token": make_token(u["id"], "refresh", timedelta(days=7)), "user": with_perms(user)}


@api.post("/auth/refresh")
async def refresh(data: dict = Body(...)):
    p = decode_token(str(data.get("refresh_token", "")), "refresh")
    u = await db.users.find_one({"id": p["sub"], "active": True})
    if not u:
        bad("Pengguna tidak aktif", 401)
    return {"access_token": make_token(u["id"], "access", timedelta(hours=8))}


@api.get("/auth/me")
async def me(user=Depends(get_current_user)):
    return with_perms(user)


@api.post("/auth/change-password")
async def change_password(data: dict = Body(...), user=Depends(get_current_user)):
    u = await db.users.find_one({"id": user["id"]})
    if not verify_password(str(data.get("old_password", "")), u["password_hash"]):
        bad("Kata sandi lama salah")
    if len(str(data.get("new_password", ""))) < 8:
        bad("Kata sandi baru minimal 8 karakter")
    await db.users.update_one({"id": user["id"]}, {"$set": {"password_hash": hash_password(data["new_password"])}})
    return {"ok": True}


# ---------- Users ----------
@api.get("/users")
async def list_users(user=Depends(writer("users"))):
    return await db.users.find({}, {"_id": 0, "password_hash": 0}).sort("email", 1).to_list(1000)


def _user_fields(data):
    if data.get("role") and data["role"] not in ROLES:
        bad("Peran tidak valid")
    return {k: data[k] for k in ("name", "role", "active") if k in data}


@api.post("/users")
async def create_user(data: dict = Body(...), user=Depends(writer("users"))):
    email = str(data.get("email", "")).strip().lower()
    if "@" not in email or not data.get("name") or len(str(data.get("password", ""))) < 8:
        bad("Isi nama, email valid, dan kata sandi minimal 8 karakter")
    if await db.users.find_one({"email": email}):
        bad("Email sudah terdaftar")
    doc = {"id": new_id(), "email": email, "role": "viewer", "active": True, **_user_fields(data),
           "password_hash": hash_password(data["password"]), "created_at": now_iso()}
    await db.users.insert_one(doc)
    return {k: v for k, v in doc.items() if k not in ("_id", "password_hash")}


@api.put("/users/{uid}")
async def update_user(uid: str, data: dict = Body(...), user=Depends(writer("users"))):
    await db.users.find_one({"id": uid}) or bad("Pengguna tidak ditemukan", 404)
    upd = _user_fields(data)
    if uid == user["id"] and (upd.get("role", "admin") != "admin" or upd.get("active") is False):
        bad("Tidak dapat menurunkan peran atau menonaktifkan akun sendiri")
    if data.get("password"):
        if len(data["password"]) < 8:
            bad("Kata sandi minimal 8 karakter")
        upd["password_hash"] = hash_password(data["password"])
    await db.users.update_one({"id": uid}, {"$set": upd})
    return await db.users.find_one({"id": uid}, {"_id": 0, "password_hash": 0})


@api.delete("/users/{uid}")
async def delete_user(uid: str, user=Depends(writer("users"))):
    if uid == user["id"]:
        bad("Tidak dapat menghapus akun sendiri")
    await db.users.delete_one({"id": uid})
    return {"ok": True}


# ---------- Company ----------
@api.get("/company")
async def get_company(user=Depends(get_current_user)):
    return await db.settings.find_one({"_id": "company"}, {"_id": 0}) or {}


@api.put("/company")
async def put_company(data: dict = Body(...), user=Depends(writer("company"))):
    keys = ("name", "legal_name", "license", "npwp", "phone", "email", "city", "address", "base_currency", "fiscal_year_start")
    data = {k: str(data[k]) for k in keys if k in data}
    await db.settings.update_one({"_id": "company"}, {"$set": data}, upsert=True)
    return await db.settings.find_one({"_id": "company"}, {"_id": 0})


# ---------- Master data ----------
MASTERS = {"accounts": "gl", "customers": "master", "suppliers": "master", "currencies": "master",
           "taxes": "master", "payment_terms": "master", "warehouses": "inventory", "items": "inventory"}
NUMERIC = {"rate", "days", "price", "cost", "min_stock"}
USAGE = {"accounts": ("journals", "lines.account_code", "code"), "items": ("stock_moves", "item_id", "id"),
         "customers": ("documents", "partner_id", "id"), "suppliers": ("documents", "partner_id", "id"),
         "warehouses": ("stock_moves", "warehouse_id", "id"),
         "payment_terms": ("customers", "payment_term_id", "id")}


def _master(entity):
    return MASTERS.get(entity) or bad("Data master tidak dikenal", 404)


def _clean(entity, data):
    data = {k: v for k, v in data.items() if k not in ("_id", "id", "created_at")}
    for k in NUMERIC & data.keys():
        try:
            data[k] = float(data[k] or 0)
        except (TypeError, ValueError):
            bad(f"Nilai {k} harus berupa angka")
    if entity == "accounts" and "code" in data and str(data["code"])[:1] not in "12345678":
        bad("Kode akun harus diawali angka 1-8 (1 Aset, 2 Kewajiban, 3 Ekuitas, 4 Pendapatan, 5 HPP, 6 Beban, 7/8 Lain-lain)")
    if entity == "items" and data.get("type", "barang") not in ("barang", "jasa"):
        bad("Tipe harus barang atau jasa")
    return data


@api.get("/master/{entity}")
async def list_master(entity: str, user=Depends(get_current_user)):
    _master(entity)
    return await db[entity].find({}, {"_id": 0}).sort("code", 1).to_list(5000)


@api.post("/master/{entity}")
async def create_master(entity: str, data: dict = Body(...), user=Depends(get_current_user)):
    ensure(user, _master(entity))
    data = _clean(entity, data)
    if not data.get("code") or not data.get("name"):
        bad("Kode dan nama wajib diisi")
    if await db[entity].find_one({"code": data["code"]}):
        bad(f"Kode {data['code']} sudah dipakai")
    if data.get("is_default") and entity == "taxes":
        await db.taxes.update_many({}, {"$set": {"is_default": False}})
    doc = {"id": new_id(), **data, "created_at": now_iso()}
    await db[entity].insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.put("/master/{entity}/{mid}")
async def update_master(entity: str, mid: str, data: dict = Body(...), user=Depends(get_current_user)):
    ensure(user, _master(entity))
    cur = await db[entity].find_one({"id": mid}) or bad("Data tidak ditemukan", 404)
    data = _clean(entity, data)
    if entity == "accounts":
        data["code"] = cur["code"]
    if data.get("code") and await db[entity].find_one({"code": data["code"], "id": {"$ne": mid}}):
        bad(f"Kode {data['code']} sudah dipakai")
    if data.get("is_default") and entity == "taxes":
        await db.taxes.update_many({}, {"$set": {"is_default": False}})
    await db[entity].update_one({"id": mid}, {"$set": data})
    return await db[entity].find_one({"id": mid}, {"_id": 0})


@api.delete("/master/{entity}/{mid}")
async def delete_master(entity: str, mid: str, user=Depends(get_current_user)):
    ensure(user, _master(entity))
    cur = await db[entity].find_one({"id": mid}) or bad("Data tidak ditemukan", 404)
    if entity in USAGE:
        coll, field, key = USAGE[entity]
        if await db[coll].find_one({field: cur[key]}):
            bad("Data sudah dipakai dalam transaksi dan tidak dapat dihapus")
    await db[entity].delete_one({"id": mid})
    return {"ok": True}


# ---------- General ledger ----------
@api.get("/journals")
async def list_journals(type: str = None, start: str = None, end: str = None, user=Depends(get_current_user)):
    q = {}
    if type:
        q["type"] = type
    if start or end:
        q["date"] = {k: v for k, v in (("$gte", start), ("$lte", end)) if v}
    return await db.journals.find(q, {"_id": 0}).sort([("date", -1), ("created_at", -1)]).to_list(5000)


@api.post("/journals")
async def create_journal(data: dict = Body(...), user=Depends(writer("gl"))):
    jtype = data.get("type", "general")
    if jtype not in ("general", "adjustment", "reclass"):
        bad("Jenis jurnal tidak valid")
    if not data.get("description"):
        bad("Keterangan jurnal wajib diisi")
    atts = await jt.link_attachments(data.get("attachment_ids"), user, "__pending__")
    try:
        j = await acc.post_journal(data.get("date"), data["description"], data.get("lines") or [], jtype,
                                   {"type": "receipt" if atts else "manual"}, user)
    except Exception:
        await db.attachments.update_many({"journal_id": "__pending__", "uploaded_by": user["id"]}, {"$set": {"journal_id": None}})
        raise
    if atts:
        await db.attachments.update_many({"journal_id": "__pending__", "id": {"$in": [a["id"] for a in atts]}}, {"$set": {"journal_id": j["id"]}})
        await db.journals.update_one({"id": j["id"]}, {"$set": {"attachments": atts}})
        j["attachments"] = atts
    return j


@api.get("/journals/import-template")
async def journal_template(user=Depends(get_current_user)):
    return Response(await jt.import_template(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="Template_Impor_Jurnal.xlsx"'})


@api.post("/journals/import")
async def journal_import(file: UploadFile = File(...), type: str = Query("general"), commit: bool = Query(False),
                         user=Depends(writer("gl"))):
    if type not in ("general", "adjustment", "reclass"):
        bad("Jenis jurnal tidak valid")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        bad("Ukuran file maksimal 5 MB")
    groups = await jt.parse_import(content)
    if not commit:
        return {"journals": groups, "valid": not any(g["errors"] for g in groups)}
    return {"imported": await jt.commit_import(groups, type, user)}


@api.post("/receipts/scan")
async def receipt_scan(file: UploadFile = File(...), user=Depends(writer("gl"))):
    return await jt.scan_receipt(await file.read(), file.filename or "nota", file.content_type, user)


@api.post("/receipts/scan-expense")
async def receipt_scan_expense(file: UploadFile = File(...), user=Depends(writer("cash"))):
    return await jt.scan_expense(await file.read(), file.filename or "nota", file.content_type, user)


@api.get("/attachment-gallery")
async def attachment_gallery(year: str = None, month: str = None, user=Depends(get_current_user)):
    return await jt.gallery(year or today()[:4], month)


@api.get("/attachment-gallery/zip")
async def attachment_gallery_zip(month: str, user=Depends(get_current_user)):
    _month_end(month)
    return Response(await jt.gallery_zip(month), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="Bukti_Transaksi_{month}.zip"'})


@api.get("/attachments/{aid}")
async def get_attachment(aid: str, user=Depends(get_current_user)):
    a = await db.attachments.find_one({"id": aid, "is_deleted": False}) or bad("Lampiran tidak ditemukan", 404)
    data = await asyncio.to_thread(jt.get_object, a["storage_path"])
    return Response(data, media_type=a["content_type"],
                    headers={"Content-Disposition": f'inline; filename="{a["filename"]}"'})


@api.delete("/journals/{jid}")
async def delete_journal(jid: str, user=Depends(writer("gl"))):
    j = await db.journals.find_one({"id": jid}) or bad("Jurnal tidak ditemukan", 404)
    if j["type"] not in ("general", "adjustment", "reclass"):
        bad("Jurnal otomatis hanya bisa dihapus dari dokumen sumbernya")
    await acc.ensure_open(j["date"])
    await db.journals.delete_one({"id": jid})
    await db.attachments.update_many({"journal_id": jid}, {"$set": {"is_deleted": True}})
    return {"ok": True}


@api.get("/opening-balance")
async def get_opening(user=Depends(get_current_user)):
    return await db.settings.find_one({"_id": "opening"}, {"_id": 0}) or {"date": year_start(), "balances": {}}


@api.post("/opening-balance")
async def post_opening(data: dict = Body(...), user=Depends(writer("gl"))):
    valid_date(data.get("date"))
    j = await acc.set_opening(data["date"], data.get("balances") or {}, user)
    return {"ok": True, "journal": j}


# ---------- Cash & bank ----------
@api.get("/cash")
async def list_cash(kind: str = None, user=Depends(get_current_user)):
    return await db.cash_tx.find({"kind": kind} if kind else {}, {"_id": 0}).sort([("date", -1), ("created_at", -1)]).to_list(5000)


@api.post("/cash")
async def create_cash(data: dict = Body(...), user=Depends(writer("cash"))):
    return await _attach(data.get("attachment_ids"), user, "cash_tx", await acc.create_cash(data, user))


async def _attach(ids, user, coll, rec):
    atts = await jt.link_attachments(ids, user, rec["id"])
    if atts:
        await db[coll].update_one({"id": rec["id"]}, {"$push": {"attachments": {"$each": atts}}})
        if coll != "journals":
            await db.journals.update_many({"source_id": rec["id"]}, {"$push": {"attachments": {"$each": atts}}})
        rec["attachments"] = (rec.get("attachments") or []) + atts
    return rec


@api.post("/attachments/link")
async def link_to_record(data: dict = Body(...), user=Depends(get_current_user)):
    coll = {"cash": "cash_tx", "doc": "documents", "journal": "journals"}.get(data.get("target_type")) or bad("Jenis transaksi tidak valid")
    rec = await db[coll].find_one({"id": data.get("target_id")}, {"_id": 0, "lines": 0}) or bad("Transaksi tidak ditemukan", 404)
    ensure(user, "cash" if coll == "cash_tx" else "gl" if coll == "journals" else acc.DOCTYPES[rec["doctype"]]["side"])
    before = len(rec.get("attachments") or [])
    rec = await _attach(data.get("attachment_ids"), user, coll, rec)
    if len(rec.get("attachments") or []) == before:
        bad("Lampiran tidak valid atau sudah ditautkan")
    return {"attachments": rec.get("attachments") or []}


@api.get("/attachment-gallery/missing")
async def missing_evidence(month: str, user=Depends(get_current_user)):
    _month_end(month)
    return await jt.missing(month)


@api.post("/attachments")
async def upload_attachment(file: UploadFile = File(...), user=Depends(get_current_user)):
    if not PERMS.get(user.get("role")):
        bad("Anda tidak memiliki hak akses untuk tindakan ini", 403)
    return await jt.store_attachment(await file.read(), file.filename or "bukti", file.content_type, user)


@api.post("/receipts/scan-purchase")
async def scan_purchase(file: UploadFile = File(...), user=Depends(writer("purchase"))):
    return await jt.scan_purchase(await file.read(), file.filename or "nota", file.content_type, user)


@api.delete("/cash/{cid}")
async def delete_cash(cid: str, user=Depends(writer("cash"))):
    c = await db.cash_tx.find_one({"id": cid}) or bad("Transaksi tidak ditemukan", 404)
    await acc.ensure_open(c["date"])
    await db.journals.delete_many({"source_id": cid})
    await db.cash_tx.delete_one({"id": cid})
    await db.attachments.update_many({"journal_id": cid}, {"$set": {"is_deleted": True}})
    return {"ok": True}


@api.get("/reconcile")
async def get_reconcile(account: str, end: str = None, user=Depends(get_current_user)):
    end = end or today()
    rows, book, cleared = [], 0.0, 0.0
    for j in await db.journals.find({"lines.account_code": account, "date": {"$lte": end}}, {"_id": 0}).sort("date", 1).to_list(20000):
        amt = r2(sum(ln["debit"] - ln["credit"] for ln in j["lines"] if ln["account_code"] == account))
        rec = account in (j.get("recon") or [])
        book += amt
        cleared += amt if rec else 0
        rows.append({"journal_id": j["id"], "date": j["date"], "number": j["number"], "description": j["description"],
                     "amount": amt, "reconciled": rec})
    return {"rows": rows, "book_balance": r2(book), "cleared_balance": r2(cleared)}


@api.post("/reconcile/toggle")
async def toggle_reconcile(data: dict = Body(...), user=Depends(writer("cash"))):
    j = await db.journals.find_one({"id": data.get("journal_id")}) or bad("Jurnal tidak ditemukan", 404)
    await acc.ensure_open(j["date"])
    op = "$addToSet" if data.get("value") else "$pull"
    await db.journals.update_one({"id": data.get("journal_id")}, {op: {"recon": data.get("account")}})
    return {"ok": True}


# ---------- Documents ----------
@api.get("/docs/{doctype}")
async def list_docs(doctype: str, partner_id: str = None, user=Depends(get_current_user)):
    q = {"doctype": doctype}
    if partner_id:
        q["partner_id"] = partner_id
    return await db.documents.find(q, {"_id": 0}).sort([("date", -1), ("created_at", -1)]).to_list(5000)


@api.post("/docs/{doctype}")
async def create_doc(doctype: str, data: dict = Body(...), user=Depends(get_current_user)):
    cfg = acc.DOCTYPES.get(doctype) or bad("Jenis dokumen tidak dikenal", 404)
    ensure(user, cfg["side"])
    return await _attach(data.get("attachment_ids"), user, "documents", await acc.create_doc(doctype, data, user))


@api.delete("/docs/{doctype}/{did}")
async def delete_doc(doctype: str, did: str, user=Depends(get_current_user)):
    cfg = acc.DOCTYPES.get(doctype) or bad("Jenis dokumen tidak dikenal", 404)
    ensure(user, cfg["side"])
    await acc.delete_doc(did)
    await db.attachments.update_many({"journal_id": did}, {"$set": {"is_deleted": True}})
    return {"ok": True}


@api.get("/payments/{kind}")
async def list_payments(kind: str, user=Depends(get_current_user)):
    return await db.payments.find({"kind": kind}, {"_id": 0}).sort([("date", -1), ("created_at", -1)]).to_list(5000)


@api.post("/payments/{kind}")
async def create_payment(kind: str, data: dict = Body(...), user=Depends(writer("payments"))):
    return await acc.create_payment(kind, data, user)


@api.delete("/payments/{kind}/{pid}")
async def delete_payment(kind: str, pid: str, user=Depends(writer("payments"))):
    await acc.delete_payment(kind, pid)
    return {"ok": True}


# ---------- Inventory ----------
@api.get("/inventory/stock")
async def inv_stock(user=Depends(get_current_user)):
    return await rep.stock_report()


@api.get("/inventory/card")
async def inv_card(item_id: str, warehouse_id: str = None, user=Depends(get_current_user)):
    return await rep.stock_card(item_id, warehouse_id)


@api.get("/inventory/adjustments")
async def list_adj(user=Depends(get_current_user)):
    return await db.inv_adjustments.find({}, {"_id": 0}).sort("date", -1).to_list(5000)


@api.post("/inventory/adjustments")
async def create_adj(data: dict = Body(...), user=Depends(writer("inventory"))):
    return await acc.create_adjustment(data, user)


@api.get("/inventory/transfers")
async def list_trf(user=Depends(get_current_user)):
    return await db.inv_transfers.find({}, {"_id": 0}).sort("date", -1).to_list(5000)


@api.post("/inventory/transfers")
async def create_trf(data: dict = Body(...), user=Depends(writer("inventory"))):
    return await acc.create_transfer(data, user)


# ---------- Fixed assets ----------
@api.get("/assets")
async def list_assets(user=Depends(get_current_user)):
    rows = await db.assets.find({}, {"_id": 0}).sort("acquisition_date", 1).to_list(5000)
    for a in rows:
        a["book_value"] = r2(a["cost"] - a["accumulated"])
    return rows


@api.post("/assets")
async def create_asset(data: dict = Body(...), user=Depends(writer("assets"))):
    return await acc.create_asset(data, user)


@api.delete("/assets/{aid}")
async def delete_asset(aid: str, user=Depends(writer("assets"))):
    a = await db.assets.find_one({"id": aid}) or bad("Aset tidak ditemukan", 404)
    if a["accumulated"] > 0 or a["status"] != "Aktif":
        bad("Aset sudah disusutkan/dilepas, gunakan menu Pelepasan")
    await acc.ensure_open(a["acquisition_date"])
    await db.journals.delete_many({"source_id": aid})
    await db.assets.delete_one({"id": aid})
    return {"ok": True}


@api.get("/assets/depreciation")
async def list_depr(user=Depends(get_current_user)):
    return await db.asset_depr.find({}, {"_id": 0}).sort([("period", -1), ("asset_name", 1)]).to_list(20000)


@api.post("/assets/depreciation")
async def post_depr(data: dict = Body(...), user=Depends(writer("assets"))):
    return await acc.run_depreciation(data.get("period"), user)


@api.post("/assets/{aid}/dispose")
async def dispose(aid: str, data: dict = Body(...), user=Depends(writer("assets"))):
    return await acc.dispose_asset(aid, data, user)


# ---------- Period closing ----------
def _month_end(p):
    if len(p or "") != 7 or p[4] != "-" or not p[:4].isdigit() or not p[5:].isdigit() or not 1 <= int(p[5:]) <= 12:
        bad("Periode tidak valid (YYYY-MM)")
    y, m = int(p[:4]), int(p[5:])
    return add_days(f"{y + (m == 12)}-{(m % 12) + 1:02d}-01", -1)


async def _lock():
    return (await db.settings.find_one({"_id": "period_lock"}) or {}).get("locked_until", "")


async def _set_lock(value, action, period, user, notes):
    await db.settings.update_one({"_id": "period_lock"}, {"$set": {"locked_until": value}}, upsert=True)
    await db.period_lock_log.insert_one({"id": new_id(), "action": action, "period": period, "locked_until": value,
                                         "notes": notes, "by": user.get("name"), "created_at": now_iso()})


@api.get("/period-lock")
async def get_period_lock(year: str = None, user=Depends(get_current_user)):
    year = year or today()[:4]
    lu = await _lock()
    agg = await db.journals.aggregate([{"$match": {"date": {"$regex": f"^{year}-"}}},
                                       {"$group": {"_id": {"$substr": ["$date", 0, 7]}, "n": {"$sum": 1}}}]).to_list(20)
    counts = {r["_id"]: r["n"] for r in agg}
    miss = {}
    for r in await jt.missing(after=f"{year}-00", end=f"{year}-12-31"):
        miss[r["date"][:7]] = miss.get(r["date"][:7], 0) + 1
    months = [{"period": p, "journals": counts.get(p, 0), "missing": miss.get(p, 0), "closed": bool(lu) and f"{p}-01" <= lu}
              for p in (f"{year}-{m:02d}" for m in range(1, 13))]
    log = await db.period_lock_log.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {"locked_until": lu, "months": months, "log": log}


@api.post("/period-lock/close")
async def close_period(data: dict = Body(...), user=Depends(writer("gl"))):
    p = data.get("period", "")
    end = _month_end(p)
    if p > today()[:7]:
        bad("Tidak dapat menutup bulan yang belum berjalan")
    lock = await _lock()
    if end <= lock:
        bad("Periode ini sudah ditutup")
    notes = str(data.get("notes", "")).strip()
    miss = await jt.missing(after=lock, end=end)
    if miss:
        if not (data.get("force") and user.get("role") == "admin" and notes):
            bad(f"Belum bisa tutup buku: {len(miss)} transaksi belum memiliki bukti. Lengkapi di Galeri Bukti"
                + (", atau tutup paksa dengan catatan alasan." if user.get("role") == "admin" else ", atau minta Admin menutup paksa."), 409)
        notes = f"[Tutup paksa: {len(miss)} transaksi tanpa bukti] {notes}"
    await _set_lock(end, "Tutup Buku", p, user, notes)
    return {"locked_until": end, "missing": len(miss)}


@api.get("/period-lock/check")
async def check_close(period: str, user=Depends(get_current_user)):
    end = _month_end(period)
    return {"missing": await jt.missing(after=await _lock(), end=end)}


@api.post("/period-lock/reopen")
async def reopen_period(data: dict = Body(...), user=Depends(writer("users"))):
    p = data.get("period", "")
    _month_end(p)
    if f"{p}-01" > await _lock():
        bad("Periode ini belum ditutup")
    new = add_days(f"{p}-01", -1)
    await _set_lock(new, "Buka Kembali", p, user, data.get("notes", ""))
    return {"locked_until": new}


# ---------- Reports ----------
REPORT_TITLES = {"balance-sheet": "Neraca", "income-statement": "Laporan Laba Rugi", "cash-flow": "Laporan Arus Kas",
                 "trial-balance": "Neraca Saldo", "ledger": "Buku Besar", "sales": "Laporan Penjualan",
                 "purchase": "Laporan Pembelian", "receivables": "Laporan Piutang", "payables": "Laporan Utang",
                 "inventory": "Laporan Persediaan"}
AS_OF = {"balance-sheet", "trial-balance", "receivables", "payables", "inventory"}


@api.get("/reports/{name}/xlsx")
async def report_xlsx(name: str, start: str = None, end: str = None, account: str = None, user=Depends(get_current_user)):
    if name not in REPORT_TITLES:
        bad("Laporan tidak dikenal", 404)
    start, end = start or year_start(), end or today()
    if name == "inventory":
        end = today()
    d = await build_report(name, start, end, account)
    company = (await db.settings.find_one({"_id": "company"}) or {}).get("name", "")
    period = f"Per {end}" if name in AS_OF else f"Periode {start} s/d {end}"
    content = reports_xlsx.build(name, d, company, REPORT_TITLES[name], period + " (dalam Rupiah)")
    fname = f"{REPORT_TITLES[name].replace(' ', '_')}_{end}.xlsx"
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@api.get("/reports/{name}")
async def report(name: str, start: str = None, end: str = None, account: str = None, user=Depends(get_current_user)):
    return await build_report(name, start or year_start(), end or today(), account)


async def build_report(name, start, end, account):
    if name == "trial-balance":
        return await rep.trial_balance(end)
    if name == "balance-sheet":
        return await rep.balance_sheet(end)
    if name == "income-statement":
        return await rep.income_statement(start, end)
    if name == "cash-flow":
        return await rep.cash_flow(start, end)
    if name == "ledger":
        return await rep.ledger(account, start, end)
    if name in ("sales", "purchase"):
        return await rep.doc_report(name, start, end)
    if name == "receivables":
        return await rep.aging("sales", end)
    if name == "payables":
        return await rep.aging("purchase", end)
    if name == "inventory":
        return await rep.stock_report()
    bad("Laporan tidak dikenal", 404)


@api.get("/dashboard")
async def get_dashboard(user=Depends(get_current_user)):
    return await rep.dashboard(today())


@api.get("/")
async def root():
    return {"message": "API Keuangan LSP Gatensi Kaya Konstruksi"}


app.include_router(api)
app.add_middleware(CORSMiddleware, allow_credentials=False, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])
logging.basicConfig(level=logging.INFO)


@app.on_event("startup")
async def startup():
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("identifier")
    await db.journals.create_index("date")
    await db.documents.create_index([("doctype", 1), ("date", -1)])
    await db.stock_moves.create_index("item_id")
    await seed_admin()
    await seed_data()


@app.on_event("shutdown")
async def shutdown():
    client.close()
