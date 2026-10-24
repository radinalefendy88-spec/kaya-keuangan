import os
import io
import re
import json
import base64
import asyncio
import logging
from datetime import datetime, date

import requests
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent

from core import db, new_id, now_iso, r2, bad
from accounting import account_map, post_journal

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


async def scan_receipt(data, filename, ct, user):
    if ct not in ALLOWED:
        bad("Format file harus JPG, PNG, WEBP atau PDF")
    if len(data) > 10 * 1024 * 1024:
        bad("Ukuran file maksimal 10 MB")
    try:
        images = await asyncio.to_thread(_to_images, data, ct)
    except Exception:
        bad("File nota tidak dapat dibaca")
    path = f"{APP}/receipts/{user['id']}/{new_id()}.{ALLOWED[ct]}"
    try:
        res = await asyncio.to_thread(put_object, path, data, ct)
    except Exception as e:
        log.error("upload failed: %s", e)
        bad("Gagal menyimpan file nota, coba lagi", 502)
    await db.attachments.update_many({"uploaded_by": user["id"], "journal_id": None, "is_deleted": False},
                                     {"$set": {"is_deleted": True}})
    att = {"id": new_id(), "storage_path": res["path"], "filename": filename, "content_type": ct, "size": len(data),
           "journal_id": None, "uploaded_by": user["id"], "is_deleted": False, "created_at": now_iso()}
    await db.attachments.insert_one(att)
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
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=new_id(),
                   system_message=SYSTEM).with_model("openai", "gpt-6-luna")
    try:
        text = await chat.send_message(UserMessage(text=prompt, file_contents=[ImageContent(b) for b in images]))
    except Exception as e:
        log.error("receipt AI failed: %s", e)
        bad("AI gagal membaca nota. Coba lagi atau isi jurnal secara manual.", 502)
    ex = _json(text)
    lines = []
    for ln in ex.get("lines") or []:
        code = str(ln.get("account_code") or "").strip()
        lines.append({"account_code": code if code in amap else "", "memo": str(ln.get("memo") or "")[:200],
                      "debit": r2(_num(ln.get("debit")) or 0) or "", "credit": r2(_num(ln.get("credit")) or 0) or ""})
    desc = " - ".join(x for x in [ex.get("description"), ex.get("vendor"), ex.get("number")] if x)
    return {"attachment": {"id": att["id"], "filename": filename, "content_type": ct},
            "date": _date(ex.get("date")), "description": desc[:250],
            "extracted": {k: ex.get(k) for k in ("vendor", "number", "subtotal", "tax", "total", "paid", "items")},
            "lines": lines}
