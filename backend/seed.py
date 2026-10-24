import os
from core import db, new_id, now_iso, hash_password, verify_password
from accounting import set_opening, create_doc, create_payment, create_cash, create_asset, run_depreciation, make_move

SYS = {"name": "Sistem (Data Contoh)", "role": "admin"}

ACCOUNTS = [
    ("1-1100", "Kas", True), ("1-1110", "Kas Kecil", True), ("1-1200", "Bank BRI", True),
    ("1-1210", "Bank Mandiri", True), ("1-1300", "Piutang Usaha", False), ("1-1400", "Persediaan Barang", False),
    ("1-1500", "PPN Masukan", False), ("1-1600", "Uang Muka Biaya", False),
    ("1-2100", "Peralatan Kantor", False), ("1-2110", "Akum. Penyusutan Peralatan Kantor", False),
    ("1-2200", "Kendaraan", False), ("1-2210", "Akum. Penyusutan Kendaraan", False),
    ("2-1100", "Utang Usaha", False), ("2-1150", "Barang Diterima Belum Ditagih", False),
    ("2-1200", "PPN Keluaran", False), ("2-1300", "Utang Pajak Lainnya", False),
    ("2-1400", "Biaya Yang Masih Harus Dibayar", False), ("2-2100", "Utang Bank Jangka Panjang", False),
    ("3-1000", "Modal Disetor", False), ("3-2000", "Laba Ditahan", False), ("3-3000", "Ekuitas Saldo Awal", False),
    ("4-1000", "Pendapatan Jasa Sertifikasi", False), ("4-1100", "Pendapatan Penjualan Barang", False),
    ("4-1200", "Retur & Potongan Penjualan", False), ("5-1000", "Harga Pokok Penjualan", False),
    ("5-1100", "Selisih Persediaan", False), ("6-1000", "Beban Gaji & Tunjangan", False),
    ("6-1100", "Beban Honor Asesor", False), ("6-1200", "Beban Sewa Kantor", False),
    ("6-1300", "Beban Listrik, Air & Internet", False), ("6-1400", "Beban ATK & Cetak", False),
    ("6-1500", "Beban Penyusutan", False), ("6-1600", "Beban Transportasi & Perjalanan", False),
    ("6-1700", "Beban Pemasaran", False), ("7-1000", "Pendapatan Lain-lain", False),
    ("8-1000", "Beban Lain-lain", False), ("8-1100", "Biaya Administrasi Bank", False),
]


def m(**kw):
    return {"id": new_id(), "created_at": now_iso(), **kw}


async def seed_admin():
    email = os.environ["ADMIN_EMAIL"].lower()
    pw = os.environ["ADMIN_PASSWORD"]
    u = await db.users.find_one({"email": email})
    if not u:
        await db.users.insert_one(m(email=email, name="Administrator", role="admin", active=True,
                                    password_hash=hash_password(pw)))
    elif not verify_password(pw, u["password_hash"]):
        await db.users.update_one({"email": email}, {"$set": {"password_hash": hash_password(pw)}})


async def seed_data():
    if await db.accounts.count_documents({}) > 0:
        return
    await db.settings.update_one({"_id": "company"}, {"$set": {
        "name": "LSP Gatensi Kaya Konstruksi", "legal_name": "Lembaga Sertifikasi Profesi Gatensi Kaya Konstruksi",
        "address": "[Alamat kantor]", "city": "[Kota]", "phone": "[Nomor telepon]", "email": "[Email kantor]",
        "npwp": "[NPWP]", "license": "[Nomor lisensi BNSP]", "base_currency": "IDR", "fiscal_year_start": "01"}},
        upsert=True)
    await db.accounts.insert_many([m(code=c, name=n, is_cash=k, description="") for c, n, k in ACCOUNTS])
    terms = [m(code="TUNAI", name="Tunai", days=0), m(code="NET14", name="14 Hari", days=14),
             m(code="NET30", name="30 Hari", days=30), m(code="NET60", name="60 Hari", days=60)]
    await db.payment_terms.insert_many(terms)
    net30 = terms[2]["id"]
    await db.currencies.insert_many([m(code="IDR", name="Rupiah", symbol="Rp", rate=1, is_base=True),
                                     m(code="USD", name="Dolar Amerika", symbol="$", rate=16000, is_base=False)])
    await db.taxes.insert_many([m(code="PPN11", name="PPN 11%", rate=11, is_default=True),
                                m(code="PPN12", name="PPN 12%", rate=12, is_default=False),
                                m(code="PPH23", name="PPh 23 (2%)", rate=2, is_default=False),
                                m(code="NONE", name="Tanpa Pajak", rate=0, is_default=False)])
    whs = [m(code="GDG-01", name="Gudang Kantor Pusat", address="[Alamat]"),
           m(code="GDG-02", name="Gudang TUK Bandung", address="[Alamat]")]
    await db.warehouses.insert_many(whs)
    cust = [m(code=f"CUS-00{i + 1}", name=n, contact=c, phone="", email="", address=a, npwp="", payment_term_id=net30)
            for i, (n, c, a) in enumerate([("PT Bangun Karya Nusantara (contoh)", "Bp. Andi", "Jakarta"),
                                            ("CV Mitra Beton Sejahtera (contoh)", "Ibu Sari", "Bandung"),
                                            ("PT Graha Konstruksi Mandiri (contoh)", "Bp. Rudi", "Surabaya"),
                                            ("Perorangan - Peserta Umum (contoh)", "-", "-")])]
    sup = [m(code=f"SUP-00{i + 1}", name=n, contact="", phone="", email="", address=a, npwp="", payment_term_id=net30)
           for i, (n, a) in enumerate([("CV Percetakan Sinar Jaya (contoh)", "Jakarta"),
                                       ("PT Sumber ATK Makmur (contoh)", "Jakarta"),
                                       ("Asesor Kompetensi - Ir. Budi (contoh)", "Bandung")])]
    await db.customers.insert_many(cust)
    await db.suppliers.insert_many(sup)

    def item(code, name, typ, unit, price, cost, inc, exp):
        return m(code=code, name=name, type=typ, unit=unit, price=price, cost=cost, income_account=inc,
                 expense_account=exp, min_stock=0, active=True)
    items = [
        item("JSK-001", "Sertifikasi SKK Jenjang 7-9 (Ahli)", "jasa", "Peserta", 5500000, 0, "4-1000", "6-1100"),
        item("JSK-002", "Sertifikasi SKK Jenjang 4-6 (Teknisi/Analis)", "jasa", "Peserta", 3500000, 0, "4-1000", "6-1100"),
        item("JSK-003", "Sertifikasi SKK Jenjang 1-3 (Operator)", "jasa", "Peserta", 1250000, 0, "4-1000", "6-1100"),
        item("JAS-001", "Jasa Asesor Kompetensi", "jasa", "Hari", 0, 1500000, "4-1000", "6-1100"),
        item("BRG-001", "Blanko Sertifikat Kompetensi", "barang", "Lembar", 50000, 25000, "4-1100", "1-1400"),
        item("BRG-002", "Map Dokumen Asesmen", "barang", "Pcs", 30000, 15000, "4-1100", "1-1400"),
        item("BRG-003", "Buku Panduan Uji Kompetensi", "barang", "Buku", 100000, 60000, "4-1100", "1-1400"),
    ]
    await db.items.insert_many(items)
    for d in (whs, cust, sup, items, terms):
        for x in d:
            x.pop("_id", None)
    I = {x["code"]: x for x in items}
    C, S = cust, sup
    g1, g2 = whs[0]["id"], whs[1]["id"]

    src = {"type": "opening", "number": "Saldo Awal"}
    opening_stock = [(I["BRG-001"], g1, 500), (I["BRG-002"], g1, 300), (I["BRG-003"], g1, 100), (I["BRG-001"], g2, 100)]
    stock_val = 0
    for it, wh, q in opening_stock:
        mv = make_move(src, "2026-01-01", it, wh, q, it["cost"])
        mv.pop("avg")
        await db.stock_moves.insert_one(mv)
        stock_val += q * it["cost"]
    await set_opening("2026-01-01", {"1-1100": 25000000, "1-1110": 5000000, "1-1200": 350000000,
                                     "1-1210": 180000000, "1-1400": stock_val, "3-1000": 500000000}, SYS)

    def ln(code, qty, price):
        return {"item_id": I[code]["id"], "qty": qty, "price": price, "discount_pct": 0}

    q = await create_doc("sales_quote", {"date": "2026-08-05", "partner_id": C[0]["id"], "tax_rate": 11,
                                         "lines": [ln("JSK-001", 20, 5500000)], "notes": "Uji kompetensi 20 tenaga ahli"}, SYS)
    so = await create_doc("sales_order", {"date": "2026-08-10", "partner_id": C[0]["id"], "tax_rate": 11, "ref_id": q["id"],
                                          "lines": [ln("JSK-001", 20, 5500000)]}, SYS)
    inv1 = await create_doc("sales_invoice", {"date": "2026-08-20", "partner_id": C[0]["id"], "tax_rate": 11,
                                              "ref_id": so["id"], "lines": [ln("JSK-001", 20, 5500000)]}, SYS)
    await create_payment("sales", {"date": "2026-09-15", "partner_id": C[0]["id"], "cash_account": "1-1200",
                                   "allocations": [{"invoice_id": inv1["id"], "amount": 60000000}]}, SYS)
    await create_doc("sales_invoice", {"date": "2026-09-25", "partner_id": C[1]["id"], "tax_rate": 11, "warehouse_id": g1,
                                       "lines": [ln("JSK-002", 15, 3500000), ln("BRG-003", 15, 100000)]}, SYS)
    await create_doc("sales_invoice", {"date": "2026-10-10", "partner_id": C[2]["id"], "tax_rate": 11,
                                       "lines": [ln("JSK-003", 40, 1250000)]}, SYS)
    po = await create_doc("purchase_order", {"date": "2026-09-01", "partner_id": S[0]["id"], "tax_rate": 11,
                                             "lines": [ln("BRG-001", 1000, 24000)]}, SYS)
    gr = await create_doc("purchase_receipt", {"date": "2026-09-05", "partner_id": S[0]["id"], "tax_rate": 11,
                                               "ref_id": po["id"], "warehouse_id": g1, "lines": [ln("BRG-001", 1000, 24000)]}, SYS)
    pi = await create_doc("purchase_invoice", {"date": "2026-09-06", "partner_id": S[0]["id"], "tax_rate": 11,
                                               "ref_id": gr["id"], "lines": [ln("BRG-001", 1000, 24000)]}, SYS)
    await create_payment("purchase", {"date": "2026-10-01", "partner_id": S[0]["id"], "cash_account": "1-1210",
                                      "allocations": [{"invoice_id": pi["id"], "amount": pi["total"]}]}, SYS)
    await create_doc("purchase_invoice", {"date": "2026-10-05", "partner_id": S[2]["id"], "tax_rate": 0,
                                          "lines": [ln("JAS-001", 6, 1500000)], "notes": "Honor asesor Agustus-September"}, SYS)
    for d, acc, amt, desc, ca in [("2026-08-31", "6-1200", 15000000, "Sewa kantor Agustus", "1-1200"),
                                  ("2026-09-30", "6-1000", 45000000, "Gaji karyawan September", "1-1200"),
                                  ("2026-10-15", "6-1300", 3200000, "Listrik, air & internet Oktober", "1-1100"),
                                  ("2026-10-18", "6-1400", 1750000, "Pembelian ATK kantor", "1-1110")]:
        await create_cash({"kind": "payment", "date": d, "cash_account": ca, "description": desc,
                           "lines": [{"account_code": acc, "amount": amt, "memo": desc}]}, SYS)
    await create_cash({"kind": "receipt", "date": "2026-10-20", "cash_account": "1-1200", "description": "Jasa giro bank",
                       "lines": [{"account_code": "7-1000", "amount": 850000, "memo": "Jasa giro"}]}, SYS)
    await create_cash({"kind": "transfer", "date": "2026-10-03", "cash_account": "1-1200", "to_account": "1-1110",
                       "amount": 2000000, "description": "Pengisian kas kecil"}, SYS)
    await create_asset({"name": "Laptop & Komputer Kantor", "category": "Peralatan Kantor", "acquisition_date": "2026-01-01",
                        "cost": 60000000, "useful_life_months": 48, "salvage_value": 0, "asset_account": "1-2100",
                        "accum_account": "1-2110", "expense_account": "6-1500", "pay_account": "3-3000"}, SYS)
    await create_asset({"name": "Kendaraan Operasional", "category": "Kendaraan", "acquisition_date": "2026-02-01",
                        "cost": 280000000, "useful_life_months": 96, "salvage_value": 40000000, "asset_account": "1-2200",
                        "accum_account": "1-2210", "expense_account": "6-1500", "pay_account": "1-1200"}, SYS)
    for mo in range(1, 10):
        await run_depreciation(f"2026-{mo:02d}", SYS)
