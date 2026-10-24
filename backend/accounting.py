from core import db, new_id, now_iso, r2, bad, next_number, valid_date, add_days

ACC = dict(
    cash="1-1100", ar="1-1300", inv="1-1400", vat_in="1-1500", ap="2-1100", grni="2-1150",
    vat_out="2-1200", rev_svc="4-1000", rev_goods="4-1100", sales_ret="4-1200", cogs="5-1000",
    inv_adj="5-1100", svc_exp="6-1100", dep_exp="6-1500", gain="7-1000", loss="8-1000", opening_eq="3-3000",
)
TYPES = {"1": "Aset", "2": "Kewajiban", "3": "Ekuitas", "4": "Pendapatan", "5": "Beban Pokok",
         "6": "Beban Operasional", "7": "Pendapatan Lain", "8": "Beban Lain"}


def acc_type(code):
    return TYPES.get(str(code)[:1], "Aset")


def debit_normal(code):
    return str(code)[:1] in "1568"


def dr(code, amt, memo=""):
    return {"account_code": code, "debit": r2(amt), "credit": 0, "memo": memo}


def cr(code, amt, memo=""):
    return {"account_code": code, "debit": 0, "credit": r2(amt), "memo": memo}


async def account_map():
    return {a["code"]: a for a in await db.accounts.find({}, {"_id": 0}).to_list(5000)}


JPREFIX = {"general": "JU", "adjustment": "JP", "reclass": "JR", "opening": "SA"}


async def ensure_open(date):
    lock = await db.settings.find_one({"_id": "period_lock"})
    if lock and lock.get("locked_until") and str(date) <= lock["locked_until"]:
        bad(f"Periode {str(date)[:7]} sudah tutup buku (terkunci s/d {lock['locked_until']}). "
            "Minta Admin membuka kembali periode untuk mengubah transaksi.", 423)


async def post_journal(date, description, lines, jtype="auto", source=None, user=None):
    valid_date(date)
    await ensure_open(date)
    amap = await account_map()
    clean = []
    for ln in lines:
        d, c = r2(ln.get("debit")), r2(ln.get("credit"))
        if d == 0 and c == 0:
            continue
        code = ln.get("account_code")
        if code not in amap:
            bad(f"Akun {code} tidak ditemukan")
        if d < 0 or c < 0:
            bad("Nilai debit/kredit tidak boleh negatif")
        clean.append({"account_code": code, "account_name": amap[code]["name"], "debit": d, "credit": c,
                      "memo": ln.get("memo", "")})
    if not clean:
        bad("Baris jurnal kosong")
    td, tc = r2(sum(x["debit"] for x in clean)), r2(sum(x["credit"] for x in clean))
    if abs(td - tc) > 0.01:
        bad(f"Jurnal tidak seimbang: debit {td:,.2f} vs kredit {tc:,.2f}")
    source = source or {}
    doc = {
        "id": new_id(), "number": await next_number(JPREFIX.get(jtype, "JO"), date), "date": date,
        "description": description, "type": jtype, "source_type": source.get("type"),
        "source_id": source.get("id"), "source_number": source.get("number"), "lines": clean, "total": td,
        "recon": [], "created_by": (user or {}).get("name", "Sistem"), "created_at": now_iso(),
    }
    await db.journals.insert_one(doc)
    doc.pop("_id", None)
    return doc


async def set_opening(date, balances, user):
    old = await db.settings.find_one({"_id": "opening"})
    if old:
        await ensure_open(old["date"])
    await ensure_open(date)
    amap = await account_map()
    lines, diff = [], 0.0
    for code, amt in (balances or {}).items():
        amt = r2(amt)
        if not amt or code == ACC["opening_eq"]:
            continue
        if code not in amap:
            bad(f"Akun {code} tidak ditemukan")
        debit_side = debit_normal(code) == (amt > 0)
        lines.append(dr(code, abs(amt)) if debit_side else cr(code, abs(amt)))
        diff += abs(amt) if debit_side else -abs(amt)
    if diff > 0:
        lines.append(cr(ACC["opening_eq"], diff, "Penyeimbang saldo awal"))
    elif diff < 0:
        lines.append(dr(ACC["opening_eq"], -diff, "Penyeimbang saldo awal"))
    await db.journals.delete_many({"type": "opening"})
    await db.settings.update_one({"_id": "opening"}, {"$set": {"date": date, "balances": balances}}, upsert=True)
    if lines:
        return await post_journal(date, "Saldo Awal", lines, "opening", {"type": "opening"}, user)


# ---------- Stock ----------
async def stock_qty(item_id, wh=None):
    m = {"item_id": item_id}
    if wh:
        m["warehouse_id"] = wh
    r = await db.stock_moves.aggregate([{"$match": m}, {"$group": {"_id": None, "q": {"$sum": "$qty"}}}]).to_list(1)
    return r[0]["q"] if r else 0


def make_move(src, date, item, wh, qty, cost, avg=False):
    return {"id": new_id(), "date": date, "item_id": item["id"], "item_code": item["code"], "item_name": item["name"],
            "warehouse_id": wh, "qty": qty, "cost": r2(cost), "ref_type": src.get("type"), "ref_id": src.get("id"),
            "ref_number": src.get("number"), "avg": avg, "created_at": now_iso()}


async def check_available(item, wh, qty):
    avail = await stock_qty(item["id"], wh)
    if avail < qty - 1e-6:
        bad(f"Stok {item['name']} di gudang tidak cukup (tersedia {avail:g})")


async def save_moves(moves):
    for m in moves:
        if m.pop("avg", False):
            old = await stock_qty(m["item_id"])
            it = await db.items.find_one({"id": m["item_id"]})
            oldc = float(it.get("cost") or 0)
            newc = m["cost"] if old <= 0 else (old * oldc + m["qty"] * m["cost"]) / (old + m["qty"])
            await db.items.update_one({"id": m["item_id"]}, {"$set": {"cost": r2(newc)}})
        await db.stock_moves.insert_one(m)


# ---------- Sales / Purchase documents ----------
DOCTYPES = {
    "sales_quote": dict(prefix="SQ", side="sales", stage="quote", label="Penawaran"),
    "sales_order": dict(prefix="SO", side="sales", stage="order", label="Pesanan Penjualan"),
    "sales_delivery": dict(prefix="DO", side="sales", stage="delivery", label="Pengiriman"),
    "sales_invoice": dict(prefix="INV", side="sales", stage="invoice", label="Faktur Penjualan"),
    "sales_return": dict(prefix="SR", side="sales", stage="return", label="Retur Penjualan"),
    "purchase_order": dict(prefix="PO", side="purchase", stage="order", label="Pesanan Pembelian"),
    "purchase_receipt": dict(prefix="GR", side="purchase", stage="receipt", label="Penerimaan Barang"),
    "purchase_invoice": dict(prefix="PI", side="purchase", stage="invoice", label="Faktur Pemasok"),
    "purchase_return": dict(prefix="PR", side="purchase", stage="return", label="Retur Pembelian"),
}


def inv_status(d):
    bal = r2(d["total"] - d.get("paid", 0) - d.get("returned", 0))
    if bal <= 0.01:
        return "Lunas"
    if d.get("paid", 0) + d.get("returned", 0) > 0:
        return "Sebagian"
    return "Belum Lunas"


async def refresh_invoice(inv_id, dpaid=0, dret=0):
    inv = await db.documents.find_one({"id": inv_id}, {"_id": 0})
    inv["paid"] = r2(inv.get("paid", 0) + dpaid)
    inv["returned"] = r2(inv.get("returned", 0) + dret)
    bal = r2(inv["total"] - inv["paid"] - inv["returned"])
    await db.documents.update_one({"id": inv_id}, {"$set": {
        "paid": inv["paid"], "returned": inv["returned"], "balance": bal, "status": inv_status(inv)}})


async def build_lines(raw):
    if not raw:
        bad("Minimal satu baris barang/jasa")
    ids = [ln.get("item_id") for ln in raw]
    items = {i["id"]: i for i in await db.items.find({"id": {"$in": ids}}, {"_id": 0}).to_list(1000)}
    out = []
    for ln in raw:
        it = items.get(ln.get("item_id")) or bad("Barang/jasa tidak valid")
        qty, price, disc = float(ln.get("qty") or 0), float(ln.get("price") or 0), float(ln.get("discount_pct") or 0)
        if qty <= 0 or price < 0 or not 0 <= disc <= 100:
            bad("Kuantitas, harga atau diskon tidak valid")
        out.append({"item_id": it["id"], "item_code": it["code"], "item_name": it["name"],
                    "item_type": it.get("type", "barang"), "unit": it.get("unit", ""), "qty": qty, "price": price,
                    "discount_pct": disc, "amount": r2(qty * price * (1 - disc / 100))})
    return out, items


def _exp_acc(it):
    return ACC["inv"] if it.get("type") == "barang" else (it.get("expense_account") or ACC["svc_exp"])


async def doc_postings(doc, items, src):
    dt, wh, date = doc["doctype"], doc["warehouse_id"], doc["date"]
    goods = [ln for ln in doc["lines"] if ln["item_type"] == "barang"]
    jl, moves = [], []

    async def goods_out(at_price=False):
        total = 0
        for ln in goods:
            it = items[ln["item_id"]]
            await check_available(it, wh, ln["qty"])
            unit = ln["amount"] / ln["qty"] if at_price else float(it.get("cost") or 0)
            total += ln["qty"] * unit
            moves.append(make_move(src, date, it, wh, -ln["qty"], unit))
        return r2(total)

    def goods_in(at_price):
        total = 0
        for ln in goods:
            it = items[ln["item_id"]]
            unit = ln["amount"] / ln["qty"] if at_price else float(it.get("cost") or 0)
            total += ln["qty"] * unit
            moves.append(make_move(src, date, it, wh, ln["qty"], unit, avg=at_price))
        return r2(total)

    if dt == "sales_delivery" and goods:
        c = await goods_out()
        jl += [dr(ACC["cogs"], c), cr(ACC["inv"], c)]
    elif dt == "sales_invoice":
        jl.append(dr(ACC["ar"], doc["total"]))
        for ln in doc["lines"]:
            it = items[ln["item_id"]]
            default = ACC["rev_goods"] if it.get("type") == "barang" else ACC["rev_svc"]
            jl.append(cr(it.get("income_account") or default, ln["amount"], ln["item_name"]))
        jl.append(cr(ACC["vat_out"], doc["tax"]))
        if goods and doc.get("ref_doctype") != "sales_delivery":
            c = await goods_out()
            jl += [dr(ACC["cogs"], c), cr(ACC["inv"], c)]
    elif dt == "sales_return":
        jl += [dr(ACC["sales_ret"], doc["subtotal"]), dr(ACC["vat_out"], doc["tax"]), cr(ACC["ar"], doc["total"])]
        if goods:
            c = goods_in(False)
            jl += [dr(ACC["inv"], c), cr(ACC["cogs"], c)]
    elif dt == "purchase_receipt":
        for ln in doc["lines"]:
            jl.append(dr(_exp_acc(items[ln["item_id"]]), ln["amount"], ln["item_name"]))
        jl.append(cr(ACC["grni"], doc["subtotal"]))
        goods_in(True)
    elif dt == "purchase_invoice":
        if doc.get("ref_doctype") == "purchase_receipt":
            jl.append(dr(ACC["grni"], doc["subtotal"]))
        else:
            for ln in doc["lines"]:
                jl.append(dr(_exp_acc(items[ln["item_id"]]), ln["amount"], ln["item_name"]))
            goods_in(True)
        jl += [dr(ACC["vat_in"], doc["tax"]), cr(ACC["ap"], doc["total"])]
    elif dt == "purchase_return":
        for ln in doc["lines"]:
            jl.append(cr(_exp_acc(items[ln["item_id"]]), ln["amount"], ln["item_name"]))
        jl += [cr(ACC["vat_in"], doc["tax"]), dr(ACC["ap"], doc["total"])]
        if goods:
            await goods_out(at_price=True)
    return jl, moves


async def create_doc(doctype, data, user):
    cfg = DOCTYPES.get(doctype) or bad("Jenis dokumen tidak dikenal", 404)
    date = valid_date(data.get("date"))
    await ensure_open(date)
    sales = cfg["side"] == "sales"
    partner = await db["customers" if sales else "suppliers"].find_one(
        {"id": data.get("partner_id")}, {"_id": 0}) or bad("Pilih pelanggan" if sales else "Pilih pemasok")
    lines, items = await build_lines(data.get("lines"))
    subtotal = r2(sum(ln["amount"] for ln in lines))
    tax_rate = float(data.get("tax_rate") or 0)
    tax = r2(subtotal * tax_rate / 100)
    total = r2(subtotal + tax)
    stage = cfg["stage"]
    wh = data.get("warehouse_id") or None
    ref = None
    if data.get("ref_id"):
        ref = await db.documents.find_one({"id": data["ref_id"], "partner_id": partner["id"]}, {"_id": 0}) \
            or bad("Dokumen referensi tidak ditemukan")
    stock_done = ref and ref["doctype"] in ("sales_delivery", "purchase_receipt")
    if any(ln["item_type"] == "barang" for ln in lines) and stage in ("delivery", "invoice", "return", "receipt") \
            and not (stage == "invoice" and stock_done):
        if not wh or not await db.warehouses.find_one({"id": wh}):
            bad("Pilih gudang")
    invoice = None
    if stage == "return":
        invoice = await db.documents.find_one(
            {"id": data.get("invoice_id"), "doctype": f"{cfg['side']}_invoice", "partner_id": partner["id"]},
            {"_id": 0}) or bad("Pilih faktur yang diretur")
        if total > r2(invoice["total"] - invoice.get("paid", 0) - invoice.get("returned", 0)) + 0.01:
            bad("Nilai retur melebihi sisa tagihan faktur")
        inv_qty = {}
        for ln in invoice["lines"]:
            inv_qty[ln["item_id"]] = inv_qty.get(ln["item_id"], 0) + ln["qty"]
        ret_qty = {}
        for ln in lines:
            ret_qty[ln["item_id"]] = ret_qty.get(ln["item_id"], 0) + ln["qty"]
        for iid, q in ret_qty.items():
            if q > inv_qty.get(iid, 0) + 1e-6:
                bad("Barang/jasa retur harus ada di faktur dan kuantitas tidak melebihi faktur")
    term = await db.payment_terms.find_one({"id": partner.get("payment_term_id")}) if partner.get("payment_term_id") else None
    doc = {
        "id": new_id(), "doctype": doctype, "number": await next_number(cfg["prefix"], date), "date": date,
        "due_date": data.get("due_date") or add_days(date, (term or {}).get("days", 0)),
        "partner_id": partner["id"], "partner_name": partner["name"],
        "ref_id": ref["id"] if ref else None, "ref_number": ref["number"] if ref else None,
        "ref_doctype": ref["doctype"] if ref else None,
        "invoice_id": invoice["id"] if invoice else None, "invoice_number": invoice["number"] if invoice else None,
        "warehouse_id": wh, "lines": lines, "subtotal": subtotal, "tax_rate": tax_rate, "tax": tax, "total": total,
        "paid": 0, "returned": 0, "balance": total if stage == "invoice" else 0,
        "status": {"quote": "Terbuka", "order": "Terbuka", "invoice": "Belum Lunas"}.get(stage, "Selesai"),
        "notes": data.get("notes", ""), "created_by": user.get("name"), "created_at": now_iso(),
    }
    src = {"type": doctype, "id": doc["id"], "number": doc["number"]}
    jl, moves = await doc_postings(doc, items, src)
    if jl:
        await post_journal(date, f"{cfg['label']} {doc['number']} - {partner['name']}", jl, "auto", src, user)
    await save_moves(moves)
    await db.documents.insert_one(doc)
    doc.pop("_id", None)
    if invoice:
        await refresh_invoice(invoice["id"], dret=total)
    if ref:
        await db.documents.update_one({"id": ref["id"]}, {"$set": {
            "status": "Diproses" if ref["doctype"].endswith(("quote", "order")) else "Ditagih"}})
    return doc


async def delete_doc(doc_id):
    doc = await db.documents.find_one({"id": doc_id}, {"_id": 0}) or bad("Dokumen tidak ditemukan", 404)
    await ensure_open(doc["date"])
    if doc["doctype"].endswith("invoice") and (doc.get("paid", 0) > 0 or doc.get("returned", 0) > 0):
        bad("Faktur sudah memiliki pembayaran/retur, hapus itu terlebih dahulu")
    if await db.documents.find_one({"$or": [{"ref_id": doc_id}, {"invoice_id": doc_id}]}):
        bad("Dokumen sudah dipakai sebagai referensi dokumen lain")
    for mv in await db.stock_moves.find({"ref_id": doc_id, "qty": {"$gt": 0}}).to_list(1000):
        if await stock_qty(mv["item_id"], mv["warehouse_id"]) < mv["qty"] - 1e-6:
            bad(f"Tidak dapat dihapus: stok {mv['item_name']} sudah terpakai transaksi lain")
    await db.journals.delete_many({"source_id": doc_id})
    await db.stock_moves.delete_many({"ref_id": doc_id})
    if doc.get("invoice_id"):
        await refresh_invoice(doc["invoice_id"], dret=-doc["total"])
    if doc.get("ref_id"):
        ref = await db.documents.find_one({"id": doc["ref_id"]})
        if ref:
            st = "Terbuka" if ref["doctype"].endswith(("quote", "order")) else "Selesai"
            await db.documents.update_one({"id": ref["id"]}, {"$set": {"status": st}})
    await db.documents.delete_one({"id": doc_id})


# ---------- Payments ----------
async def cash_account(code):
    a = await db.accounts.find_one({"code": code, "is_cash": True})
    if not a:
        bad("Pilih akun kas/bank yang valid")
    return a


async def create_payment(kind, data, user):
    if kind not in ("sales", "purchase"):
        bad("Jenis pembayaran tidak dikenal", 404)
    date = valid_date(data.get("date"))
    sales = kind == "sales"
    partner = await db["customers" if sales else "suppliers"].find_one({"id": data.get("partner_id")}, {"_id": 0}) \
        or bad("Pilih pelanggan" if sales else "Pilih pemasok")
    await cash_account(data.get("cash_account"))
    merged = {}
    for a in data.get("allocations") or []:
        merged[a.get("invoice_id")] = merged.get(a.get("invoice_id"), 0) + r2(a.get("amount"))
    allocs = []
    for inv_id, amt in merged.items():
        a = {"invoice_id": inv_id}
        amt = r2(amt)
        if amt <= 0:
            continue
        inv = await db.documents.find_one({"id": a.get("invoice_id"), "doctype": f"{kind}_invoice",
                                           "partner_id": partner["id"]}, {"_id": 0}) or bad("Faktur tidak valid")
        if amt > r2(inv["total"] - inv.get("paid", 0) - inv.get("returned", 0)) + 0.01:
            bad(f"Pembayaran {inv['number']} melebihi sisa tagihan")
        allocs.append({"invoice_id": inv["id"], "invoice_number": inv["number"], "amount": amt})
    if not allocs:
        bad("Isi nominal pembayaran minimal untuk satu faktur")
    total = r2(sum(a["amount"] for a in allocs))
    doc = {"id": new_id(), "kind": kind, "number": await next_number("PP" if sales else "PU", date), "date": date,
           "partner_id": partner["id"], "partner_name": partner["name"], "cash_account": data["cash_account"],
           "allocations": allocs, "total": total, "notes": data.get("notes", ""), "created_by": user.get("name"),
           "created_at": now_iso()}
    src = {"type": f"{kind}_payment", "id": doc["id"], "number": doc["number"]}
    jl = [dr(data["cash_account"], total), cr(ACC["ar"], total)] if sales else \
        [dr(ACC["ap"], total), cr(data["cash_account"], total)]
    label = "Penerimaan Pembayaran" if sales else "Pembayaran Utang"
    await post_journal(date, f"{label} {doc['number']} - {partner['name']}", jl, "auto", src, user)
    await db.payments.insert_one(doc)
    doc.pop("_id", None)
    for a in allocs:
        await refresh_invoice(a["invoice_id"], dpaid=a["amount"])
    return doc


async def delete_payment(kind, pid):
    p = await db.payments.find_one({"id": pid, "kind": kind}) or bad("Pembayaran tidak ditemukan", 404)
    await ensure_open(p["date"])
    for a in p["allocations"]:
        await refresh_invoice(a["invoice_id"], dpaid=-a["amount"])
    await db.journals.delete_many({"source_id": pid})
    await db.payments.delete_one({"id": pid})


# ---------- Cash & Bank ----------
async def create_cash(data, user):
    kind = data.get("kind")
    if kind not in ("receipt", "payment", "transfer"):
        bad("Jenis transaksi tidak dikenal")
    date = valid_date(data.get("date"))
    acc = await cash_account(data.get("cash_account"))
    lines, jl = [], []
    if kind == "transfer":
        to = await cash_account(data.get("to_account"))
        if to["code"] == acc["code"]:
            bad("Akun asal dan tujuan tidak boleh sama")
        total = r2(data.get("amount"))
        if total <= 0:
            bad("Nominal harus lebih dari 0")
        jl = [dr(to["code"], total), cr(acc["code"], total)]
    else:
        for ln in data.get("lines") or []:
            amt = r2(ln.get("amount"))
            if amt <= 0 or not ln.get("account_code"):
                continue
            lines.append({"account_code": ln["account_code"], "memo": ln.get("memo", ""), "amount": amt})
        if not lines:
            bad("Isi minimal satu baris akun dan nominal")
        total = r2(sum(x["amount"] for x in lines))
        if kind == "receipt":
            jl = [dr(acc["code"], total)] + [cr(x["account_code"], x["amount"], x["memo"]) for x in lines]
        else:
            jl = [dr(x["account_code"], x["amount"], x["memo"]) for x in lines] + [cr(acc["code"], total)]
    prefix = {"receipt": "BKM", "payment": "BKK", "transfer": "TRF"}[kind]
    doc = {"id": new_id(), "kind": kind, "number": await next_number(prefix, date), "date": date,
           "cash_account": acc["code"], "cash_account_name": acc["name"], "to_account": data.get("to_account"),
           "lines": lines, "total": total, "description": data.get("description", ""),
           "created_by": user.get("name"), "created_at": now_iso()}
    src = {"type": f"cash_{kind}", "id": doc["id"], "number": doc["number"]}
    await post_journal(date, doc["description"] or f"Transaksi {doc['number']}", jl, "auto", src, user)
    await db.cash_tx.insert_one(doc)
    doc.pop("_id", None)
    return doc


# ---------- Inventory ops ----------
async def create_adjustment(data, user):
    date = valid_date(data.get("date"))
    await ensure_open(date)
    wh = data.get("warehouse_id")
    if not wh or not await db.warehouses.find_one({"id": wh}):
        bad("Pilih gudang")
    raw = [ln for ln in data.get("lines") or [] if float(ln.get("qty") or 0) != 0]
    if not raw:
        bad("Isi minimal satu barang dengan selisih kuantitas")
    doc = {"id": new_id(), "number": await next_number("ADJ", date), "date": date, "warehouse_id": wh,
           "reason": data.get("reason", ""), "lines": [], "created_by": user.get("name"), "created_at": now_iso()}
    src = {"type": "inv_adjustment", "id": doc["id"], "number": doc["number"]}
    moves, value = [], 0.0
    for ln in raw:
        it = await db.items.find_one({"id": ln.get("item_id"), "type": "barang"}, {"_id": 0}) or bad("Barang tidak valid")
        qty = float(ln["qty"])
        if qty < 0:
            await check_available(it, wh, -qty)
        cost = float(it.get("cost") or 0)
        value += qty * cost
        moves.append(make_move(src, date, it, wh, qty, cost))
        doc["lines"].append({"item_id": it["id"], "item_name": it["name"], "qty": qty, "cost": cost,
                             "value": r2(qty * cost)})
    value = r2(value)
    doc["value"] = value
    if value:
        jl = [dr(ACC["inv"], value), cr(ACC["inv_adj"], value)] if value > 0 else \
            [dr(ACC["inv_adj"], -value), cr(ACC["inv"], -value)]
        await post_journal(date, f"Penyesuaian Persediaan {doc['number']} {doc['reason']}", jl, "auto", src, user)
    await save_moves(moves)
    await db.inv_adjustments.insert_one(doc)
    doc.pop("_id", None)
    return doc


async def create_transfer(data, user):
    date = valid_date(data.get("date"))
    await ensure_open(date)
    a, b = data.get("from_warehouse"), data.get("to_warehouse")
    if not a or not b or a == b:
        bad("Pilih gudang asal dan tujuan yang berbeda")
    doc = {"id": new_id(), "number": await next_number("MTG", date), "date": date, "from_warehouse": a,
           "to_warehouse": b, "notes": data.get("notes", ""), "lines": [], "created_by": user.get("name"),
           "created_at": now_iso()}
    src = {"type": "inv_transfer", "id": doc["id"], "number": doc["number"]}
    moves = []
    for ln in data.get("lines") or []:
        qty = float(ln.get("qty") or 0)
        if qty <= 0:
            continue
        it = await db.items.find_one({"id": ln.get("item_id"), "type": "barang"}, {"_id": 0}) or bad("Barang tidak valid")
        await check_available(it, a, qty)
        moves += [make_move(src, date, it, a, -qty, it.get("cost", 0)), make_move(src, date, it, b, qty, it.get("cost", 0))]
        doc["lines"].append({"item_id": it["id"], "item_name": it["name"], "qty": qty})
    if not moves:
        bad("Isi minimal satu barang")
    await save_moves(moves)
    await db.inv_transfers.insert_one(doc)
    doc.pop("_id", None)
    return doc


# ---------- Fixed assets ----------
async def create_asset(data, user):
    date = valid_date(data.get("acquisition_date"))
    cost, life, salvage = r2(data.get("cost")), int(data.get("useful_life_months") or 0), r2(data.get("salvage_value"))
    if not data.get("name") or cost <= 0 or life <= 0 or salvage < 0 or salvage >= cost:
        bad("Lengkapi nama, harga perolehan, umur manfaat dan nilai sisa dengan benar")
    for k in ("asset_account", "accum_account", "expense_account", "pay_account"):
        if not data.get(k):
            bad("Lengkapi semua akun aset")
    doc = {"id": new_id(), "code": data.get("code") or await next_number("AST", date), "name": data["name"],
           "category": data.get("category", ""), "acquisition_date": date, "cost": cost, "useful_life_months": life,
           "salvage_value": salvage, "asset_account": data["asset_account"], "accum_account": data["accum_account"],
           "expense_account": data["expense_account"], "pay_account": data["pay_account"], "accumulated": 0,
           "status": "Aktif", "created_at": now_iso()}
    src = {"type": "asset", "id": doc["id"], "number": doc["code"]}
    await post_journal(date, f"Perolehan Aset {doc['name']}",
                       [dr(doc["asset_account"], cost), cr(doc["pay_account"], cost)], "auto", src, user)
    await db.assets.insert_one(doc)
    doc.pop("_id", None)
    return doc


async def run_depreciation(period, user):
    if len(period or "") != 7:
        bad("Periode tidak valid (YYYY-MM)")
    done = {d["asset_id"] for d in await db.asset_depr.find({"period": period}).to_list(5000)}
    jl, recs = [], []
    for a in await db.assets.find({"status": "Aktif"}, {"_id": 0}).to_list(5000):
        if a["id"] in done or a["acquisition_date"][:7] > period:
            continue
        monthly = (a["cost"] - a["salvage_value"]) / a["useful_life_months"]
        amt = r2(min(monthly, a["cost"] - a["salvage_value"] - a["accumulated"]))
        if amt <= 0:
            continue
        jl += [dr(a["expense_account"], amt, a["name"]), cr(a["accum_account"], amt, a["name"])]
        recs.append({"id": new_id(), "asset_id": a["id"], "asset_name": a["name"], "period": period, "amount": amt})
    if not recs:
        bad("Tidak ada aset yang perlu disusutkan pada periode ini")
    y, m = int(period[:4]), int(period[5:])
    last = add_days(f"{y + (m == 12)}-{(m % 12) + 1:02d}-01", -1)
    j = await post_journal(last, f"Penyusutan Aset Tetap periode {period}", jl, "auto",
                           {"type": "depreciation", "number": period}, user)
    for r in recs:
        r["journal_id"] = j["id"]
        await db.asset_depr.insert_one(r)
        await db.assets.update_one({"id": r["asset_id"]}, {"$inc": {"accumulated": r["amount"]}})
    return {"period": period, "count": len(recs), "total": j["total"]}


async def dispose_asset(aid, data, user):
    a = await db.assets.find_one({"id": aid, "status": "Aktif"}, {"_id": 0}) or bad("Aset aktif tidak ditemukan", 404)
    date = valid_date(data.get("date"))
    last = await db.asset_depr.find({"asset_id": aid}).sort("period", -1).to_list(1)
    if last and date[:7] <= last[0]["period"]:
        bad(f"Tanggal pelepasan harus setelah periode penyusutan terakhir ({last[0]['period']})")
    price = r2(data.get("price"))
    if price < 0:
        bad("Harga jual tidak valid")
    jl = [dr(a["accum_account"], a["accumulated"]), cr(a["asset_account"], a["cost"])]
    if price > 0:
        await cash_account(data.get("cash_account"))
        jl.append(dr(data["cash_account"], price))
    gain = r2(price - (a["cost"] - a["accumulated"]))
    if gain > 0:
        jl.append(cr(ACC["gain"], gain, "Laba pelepasan aset"))
    elif gain < 0:
        jl.append(dr(ACC["loss"], -gain, "Rugi pelepasan aset"))
    status = "Dijual" if price > 0 else "Dihapus"
    await post_journal(date, f"Pelepasan Aset ({status}) {a['name']}", jl, "auto",
                       {"type": "asset_disposal", "id": aid, "number": a["code"]}, user)
    await db.assets.update_one({"id": aid}, {"$set": {"status": status, "disposal": {
        "date": date, "price": price, "gain": gain, "book_value": r2(a["cost"] - a["accumulated"]),
        "notes": data.get("notes", "")}}})
    return {"status": status, "gain": gain}
