import os
import io
import re
import json
import base64
import asyncio
import logging
from datetime import datetime, date, timezone, timedelta

import requests
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent

from core import db, new_id, now_iso, r2, bad
from accounting import account_map, post_journal, DOCTYPES
import csv
import zipfile

log = logging.getLogger(__name__)
APP = "lsp-gatensi"
STORAGE_URL = ((os.environ.get("INTEGRATION_PROXY_URL") or "").strip()
               or "https://integrations.emergentagent.com").rstrip("/") + "/objstore/api/v1/storage"
_key = None


def _init(force=False):
    global _key
    if _key and not force:
        return _key
    r = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": os.environ["EMERGENT_LLM_KEY"]}, timeout=30)
    r.raise_for_status()
    _key = r.json()["storage_key"]
    return _key


def _req(method, path, **kw):
    for force in (False, True):
        r = requests.request(method, f"{STORAGE_URL}/objects/{path}",
                             headers={"X-Storage-Key": _init(force), **kw.pop("headers", {})}, timeout=120, **kw)
        if r.status_code != 404 or force:
            r.raise_for_status()
            return r


def put_object(path, data, ct):
    return _req("PUT", path, headers={"Content-Type": ct}, data=data).json()


def get_object(path):
    return _req("GET", path).content


# ---------- Excel import ----------
COLS = ["No Jurnal", "Tanggal", "Keterangan", "Kode Akun", "Memo", "Debit", "Kredit"]


async def import_template():
    wb = Workbook()
    ws = wb.active
    ws.title = "Jurnal"
    for i, c in enumerate(COLS, 1):
        cell = ws.cell(1, i, c)
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0F172A")
    for row in [("J1", "2026-10-01", "Bayar honor asesor (contoh)", "6-1100", "Honor asesor", 1500000, 0),
                ("J1", "2026-10-01", "", "1-1100", "", 0, 1500000),
                ("J2", "2026-10-02", "Beli ATK (contoh)", "6-1400", "ATK", 250000, 0),
                ("J2", "2026-10-02", "", "1-1110", "", 0, 250000)]:
        ws.append(row)
    for col, w in zip("ABCDEFG", (12, 12, 36, 12, 24, 14, 14)):
        ws.column_dimensions[col].width = w
    acc = wb.create_sheet("Daftar Akun")
    acc.append(["Kode Akun", "Nama Akun"])
    for code, a in sorted((await account_map()).items()):
        acc.append([code, a["name"]])
    acc.column_dimensions["B"].width = 40
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _date(v):
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.isoformat()
    s = str(v or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def _num(v):
    if v in (None, ""):
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("Rp", "").replace(" ", "")
    if re.fullmatch(r"-?\d+\.\d{1,2}", s):
        return float(s)
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


async def parse_import(content):
    try:
        ws = load_workbook(io.BytesIO(content), data_only=True).worksheets[0]
    except Exception:
        bad("File tidak dapat dibaca. Gunakan file .xlsx sesuai template.")
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) > 3000:
        bad("Maksimal 3000 baris per impor")
    h = next((i for i, r in enumerate(rows) if r and str(r[0] or "").strip().lower() == "no jurnal"), None)
    if h is None:
        bad("Header 'No Jurnal' tidak ditemukan. Gunakan template impor.")
    amap = await account_map()
    lock = (await db.settings.find_one({"_id": "period_lock"}) or {}).get("locked_until", "")
    groups = {}
    for i, row in enumerate(rows[h + 1:], start=h + 2):
        vals = (list(row) + [None] * 7)[:7]
        if all(v in (None, "") for v in vals):
            continue
        key, tgl, ket, kode, memo, deb, kre = vals
        g = groups.setdefault(str(key or f"baris-{i}").strip(), {"ref": str(key or f"baris-{i}").strip(), "date": None,
                                                                   "description": "", "lines": [], "errors": []})
        if tgl not in (None, "") and not g["date"]:
            g["date"] = _date(tgl) or g["errors"].append(f"Baris {i}: tanggal tidak valid") or None
        if ket and not g["description"]:
            g["description"] = str(ket).strip()
        code = str(kode or "").strip()
        d, c = _num(deb), _num(kre)
        if code not in amap:
            g["errors"].append(f"Baris {i}: kode akun '{code}' tidak ditemukan")
        if d is None or c is None or d < 0 or c < 0:
            g["errors"].append(f"Baris {i}: nilai debit/kredit tidak valid")
            d, c = d or 0, c or 0
        elif (d > 0) == (c > 0):
            g["errors"].append(f"Baris {i}: isi salah satu dari Debit atau Kredit")
        g["lines"].append({"account_code": code, "account_name": amap.get(code, {}).get("name", "?"),
                           "memo": str(memo or "").strip(), "debit": r2(d), "credit": r2(c)})
    out = []
    for g in groups.values():
        g["total_debit"] = r2(sum(x["debit"] for x in g["lines"]))
        g["total_credit"] = r2(sum(x["credit"] for x in g["lines"]))
        g["description"] = g["description"] or f"Impor jurnal {g['ref']}"
        if not g["date"]:
            g["errors"].append("Tanggal wajib diisi")
        elif lock and g["date"] <= lock:
            g["errors"].append(f"Periode {g['date'][:7]} sudah tutup buku")
        if abs(g["total_debit"] - g["total_credit"]) > 0.01:
            g["errors"].append("Jurnal tidak seimbang")
        out.append(g)
    if not out:
        bad("Tidak ada baris jurnal di file")
    return out


async def commit_import(groups, jtype, user):
    if any(g["errors"] for g in groups):
        bad("Masih ada kesalahan pada file. Perbaiki lalu unggah ulang.")
    done = []
    try:
        for g in groups:
            j = await post_journal(g["date"], g["description"], g["lines"], jtype, {"type": "import", "number": g["ref"]}, user)
            done.append(j["id"])
    except Exception:
        await db.journals.delete_many({"id": {"$in": done}})
        raise
    return len(groups)


# ---------- Receipt scan ----------
ALLOWED = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}
SYSTEM = "Anda adalah akuntan Indonesia yang teliti. Anda membaca nota, kwitansi dan faktur lalu menyusun jurnal double-entry."


def _to_images(data, ct):
    from PIL import Image
    pages = []
    if ct == "application/pdf":
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        pages = [Image.open(io.BytesIO(p.get_pixmap(dpi=150).tobytes("png"))) for p in list(doc)[:2]]
    else:
        pages = [Image.open(io.BytesIO(data))]
    out = []
    for img in pages:
        img = img.convert("RGB")
        img.thumbnail((1800, 1800))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        out.append(base64.b64encode(buf.getvalue()).decode())
    return out


def _json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def _check(data, ct):
    if ct not in ALLOWED:
        bad("Format file harus JPG, PNG, WEBP atau PDF")
    if len(data) > 10 * 1024 * 1024:
        bad("Ukuran file maksimal 10 MB")


async def _prepare(data, ct):
    _check(data, ct)
    try:
        return await asyncio.to_thread(_to_images, data, ct)
    except Exception:
        bad("File nota tidak dapat dibaca")


async def store_attachment(data, filename, ct, user):
    _check(data, ct)
    path = f"{APP}/receipts/{user['id']}/{new_id()}.{ALLOWED[ct]}"
    try:
        res = await asyncio.to_thread(put_object, path, data, ct)
    except Exception as e:
        log.error("upload failed: %s", e)
        bad("Gagal menyimpan file, coba lagi", 502)
    old = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    await db.attachments.update_many({"journal_id": None, "is_deleted": False, "created_at": {"$lt": old}},
                                     {"$set": {"is_deleted": True}})
    att = {"id": new_id(), "storage_path": res["path"], "filename": filename, "content_type": ct, "size": len(data),
           "journal_id": None, "uploaded_by": user["id"], "is_deleted": False, "created_at": now_iso()}
    await db.attachments.insert_one(att)
    return {"id": att["id"], "filename": filename, "content_type": ct}


async def link_attachments(ids, user, target_id):
    ids = [a for a in ids or [] if isinstance(a, str)]
    if not ids:
        return []
    atts = await db.attachments.find({"id": {"$in": ids}, "journal_id": None, "is_deleted": False, "uploaded_by": user["id"]},
                                     {"_id": 0, "id": 1, "filename": 1, "content_type": 1}).to_list(20)
    if atts:
        await db.attachments.update_many({"id": {"$in": [a["id"] for a in atts]}}, {"$set": {"journal_id": target_id}})
    return atts


async def _ask(prompt, images):
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=new_id(),
                   system_message=SYSTEM).with_model("openai", "gpt-6-luna")
    try:
        text = await chat.send_message(UserMessage(text=prompt, file_contents=[ImageContent(b) for b in images]))
    except Exception as e:
        log.error("receipt AI failed: %s", e)
        bad("AI gagal membaca nota. Coba lagi atau isi secara manual.", 502)
    return _json(text)


async def scan_receipt(data, filename, ct, user):
    images = await _prepare(data, ct)
    att = await store_attachment(data, filename, ct, user)
    amap = await account_map()
    coa = "\n".join(f"{c} {a['name']}{' (kas/bank)' if a.get('is_cash') else ''}" for c, a in sorted(amap.items()))
    prompt = (
        "Baca nota/kwitansi/faktur pada gambar. Balas HANYA JSON tanpa teks lain dengan format:\n"
        '{"vendor": str, "date": "YYYY-MM-DD" atau null, "number": str atau null, "description": "ringkas dalam Bahasa Indonesia", '
        '"subtotal": number, "tax": number, "total": number, "paid": true/false, '
        '"items": [{"name": str, "amount": number}], '
        '"lines": [{"account_code": str, "debit": number, "credit": number, "memo": str}]}\n'
        "Aturan jurnal: gunakan HANYA kode dari daftar akun di bawah. Debit akun beban (6-xxxx) yang paling sesuai, "
        "atau 1-1400 Persediaan / akun aset tetap bila barang tersebut persediaan atau aset. Bila ada PPN, debit 1-1500 PPN Masukan terpisah. "
        "Kredit 1-1100 Kas bila dibayar tunai, akun bank bila transfer, atau 2-1100 Utang Usaha bila belum dibayar. "
        "Total debit harus sama dengan total kredit. Angka tanpa pemisah ribuan. Jika tidak terbaca isi null/0.\n\n"
        f"Daftar akun:\n{coa}"
    )
    ex = await _ask(prompt, images)
    lines = []
    for ln in ex.get("lines") or []:
        code = str(ln.get("account_code") or "").strip()
        lines.append({"account_code": code if code in amap else "", "memo": str(ln.get("memo") or "")[:200],
                      "debit": r2(_num(ln.get("debit")) or 0) or "", "credit": r2(_num(ln.get("credit")) or 0) or ""})
    desc = " - ".join(x for x in [ex.get("description"), ex.get("vendor"), ex.get("number")] if x)
    return {"attachment": att, "date": _date(ex.get("date")), "description": desc[:250],
            "extracted": {k: ex.get(k) for k in ("vendor", "number", "subtotal", "tax", "total", "paid", "items")},
            "lines": lines}


async def scan_purchase(data, filename, ct, user):
    images = await _prepare(data, ct)
    att = await store_attachment(data, filename, ct, user)
    sups = await db.suppliers.find({}, {"_id": 0, "id": 1, "code": 1, "name": 1}).to_list(2000)
    items = await db.items.find({}, {"_id": 0, "id": 1, "code": 1, "name": 1, "type": 1, "unit": 1}).to_list(2000)
    prompt = (
        "Baca faktur/nota pembelian dari pemasok pada gambar. Balas HANYA JSON tanpa teks lain dengan format:\n"
        '{"vendor": str, "supplier_id": id pemasok dari daftar yang sama dengan penjual atau null, "number": str atau null, '
        '"date": "YYYY-MM-DD" atau null, "due_date": "YYYY-MM-DD" atau null, "tax_rate": persen PPN (0 bila tidak ada), '
        '"subtotal": number, "tax": number, "total": number, '
        '"lines": [{"name": nama di nota, "item_id": id barang/jasa dari daftar yang paling sesuai atau null, '
        '"qty": number, "price": harga satuan sebelum pajak, "discount_pct": number}]}\n'
        "Hanya pakai id yang ada di daftar. Angka tanpa pemisah ribuan.\n\n"
        "Daftar pemasok (id | kode | nama):\n" + "\n".join(f"{s['id']} | {s['code']} | {s['name']}" for s in sups) +
        "\n\nDaftar barang/jasa (id | kode | nama | tipe | satuan):\n" +
        "\n".join(f"{i['id']} | {i['code']} | {i['name']} | {i.get('type')} | {i.get('unit', '')}" for i in items)
    )
    ex = await _ask(prompt, images)
    sup_ids, item_ids = {s["id"] for s in sups}, {i["id"] for i in items}
    lines, unmatched = [], []
    for ln in ex.get("lines") or []:
        iid = ln.get("item_id") if ln.get("item_id") in item_ids else ""
        if not iid:
            unmatched.append(str(ln.get("name") or "?"))
        lines.append({"item_id": iid, "name": str(ln.get("name") or ""), "qty": _num(ln.get("qty")) or 1,
                      "price": _num(ln.get("price")) or 0, "discount_pct": _num(ln.get("discount_pct")) or 0})
    tax_rate = _num(ex.get("tax_rate"))
    return {"attachment": att, "partner_id": ex.get("supplier_id") if ex.get("supplier_id") in sup_ids else "",
            "date": _date(ex.get("date")), "due_date": _date(ex.get("due_date")),
            "tax_rate": tax_rate if tax_rate is not None else 0, "lines": lines, "unmatched": unmatched,
            "notes": " ".join(x for x in ["No. faktur pemasok:", ex.get("number")] if ex.get("number") and x),
            "extracted": {k: ex.get(k) for k in ("vendor", "number", "subtotal", "tax", "total")}}


async def scan_expense(data, filename, ct, user):
    r = await scan_receipt(data, filename, ct, user)
    amap = await account_map()
    is_cash = lambda c: bool(c) and amap.get(c, {}).get("is_cash")  # noqa: E731
    cash = [ln["account_code"] for ln in r["lines"] if is_cash(ln["account_code"]) and ln["credit"]]
    lines = [{"account_code": ln["account_code"], "memo": ln["memo"], "amount": ln["debit"]}
             for ln in r["lines"] if ln["debit"] and not is_cash(ln["account_code"])]
    return {"attachment": r["attachment"], "date": r["date"], "description": r["description"],
            "extracted": r["extracted"], "cash_account": cash[0] if cash else "", "lines": lines}


# ---------- Evidence gallery ----------
CASH_LABEL = {"receipt": "Penerimaan Uang", "payment": "Pembayaran Biaya", "transfer": "Perpindahan Dana"}


async def _gallery_all():
    atts = await db.attachments.find({"is_deleted": False, "journal_id": {"$ne": None}}, {"_id": 0}).to_list(20000)
    ids = list({a["journal_id"] for a in atts})
    recs = {}
    for coll in ("journals", "cash_tx", "documents"):
        for r in await db[coll].find({"id": {"$in": ids}}, {"_id": 0, "lines": 0}).to_list(20000):
            recs[r["id"]] = (coll, r)
    out = []
    for a in atts:
        if a["journal_id"] not in recs:
            continue
        coll, r = recs[a["journal_id"]]
        if coll == "documents":
            source, link = DOCTYPES.get(r["doctype"], {}).get("label", "Dokumen"), f"/doc/{r['doctype']}"
        elif coll == "cash_tx":
            source, link = CASH_LABEL.get(r["kind"], "Kas"), f"/cash/{r['kind']}"
        else:
            jt_ = r.get("type") if r.get("type") in ("general", "adjustment", "reclass") else "general"
            source, link = "Jurnal", f"/gl/journals/{jt_}"
        out.append({**a, "source": source, "link": link, "number": r["number"], "date": r["date"],
                    "description": r.get("description") or r.get("partner_name") or r.get("notes") or "",
                    "amount": r.get("total", 0)})
    out.sort(key=lambda x: (x["date"], x["number"]))
    return out


async def gallery(year, month):
    all_ = await _gallery_all()
    months = {}
    for a in all_:
        if a["date"].startswith(year):
            months[a["date"][:7]] = months.get(a["date"][:7], 0) + 1
    items = [{k: v for k, v in a.items() if k != "storage_path"} for a in all_ if not month or a["date"].startswith(month)]
    return {"items": items, "months": [{"period": f"{year}-{m:02d}", "count": months.get(f"{year}-{m:02d}", 0)}
                                        for m in range(1, 13)]}


async def missing(month=None, after="", end=None):
    dq = {"$regex": f"^{month}-"} if month else {"$gt": after or "", "$lte": end}
    q = {"date": dq, "$or": [{"attachments": {"$exists": False}}, {"attachments": {"$size": 0}}]}
    out = []
    for r in await db.cash_tx.find({**q, "kind": {"$in": ["receipt", "payment"]}}, {"_id": 0, "lines": 0}).to_list(5000):
        out.append({"target_type": "cash", "id": r["id"], "source": CASH_LABEL[r["kind"]], "number": r["number"], "date": r["date"],
                    "description": r.get("description") or r.get("cash_account_name", ""), "amount": r["total"],
                    "link": f"/cash/{r['kind']}"})
    for r in await db.documents.find({**q, "doctype": {"$in": ["sales_invoice", "purchase_invoice"]}}, {"_id": 0, "lines": 0}).to_list(5000):
        out.append({"target_type": "doc", "id": r["id"], "source": DOCTYPES[r["doctype"]]["label"], "number": r["number"],
                    "date": r["date"], "description": r["partner_name"], "amount": r["total"], "link": f"/doc/{r['doctype']}"})
    out.sort(key=lambda x: (x["date"], x["number"]))
    return out


async def gallery_zip(month):
    items = [a for a in await _gallery_all() if a["date"].startswith(month)]
    if not items:
        bad("Tidak ada lampiran pada periode ini", 404)
    buf, index, used = io.BytesIO(), io.StringIO(), set()
    w = csv.writer(index)
    w.writerow(["File", "Tanggal", "Sumber", "Nomor", "Keterangan", "Nilai"])
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for a in items:
            name = re.sub(r"[^\w.\-]+", "_", f"{a['date']}_{a['number']}_{a['filename']}")
            while name in used:
                name = "x_" + name
            used.add(name)
            z.writestr(name, await asyncio.to_thread(get_object, a["storage_path"]))
            w.writerow([name, a["date"], a["source"], a["number"], a["description"], f"{float(a['amount'] or 0):.0f}"])
        z.writestr("daftar_bukti.csv", "\ufeff" + index.getvalue())
    return buf.getvalue()
