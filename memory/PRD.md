# PRD — Aplikasi Keuangan LSP Gatensi Kaya Konstruksi

## Original problem statement
buatkan saya Aplikasi Keuangan LSP Gatensi Kaya Konstruksi dengan kebutuhan Modul sebagai berikut
1. Buku Besar / General Ledger — Daftar akun, saldo awal, jurnal umum, dan pencatatan penyesuaian atau reklasifikasi akun.
2. Kas & Bank — Penerimaan uang, pembayaran biaya, perpindahan dana, serta rekonsiliasi bank.
3. Penjualan — Penawaran, pesanan penjualan, pengiriman, faktur penjualan, penerimaan pembayaran pelanggan, dan retur penjualan.
4. Pembelian — Pesanan pembelian, penerimaan barang, faktur pemasok, pembayaran utang, dan retur pembelian.
5. Persediaan — Daftar barang dan jasa, stok, gudang, penyesuaian persediaan, serta perpindahan barang.
6. Aset Tetap — Pencatatan aset, penyusutan, dan pelepasan aset seperti penjualan atau penghapusan.
7. Laporan — Neraca, laba rugi, arus kas, buku besar, laporan penjualan, pembelian, piutang, utang, dan persediaan.
8. Pengaturan dan Data Master — Identitas perusahaan, pelanggan, pemasok, mata uang, pajak, syarat pembayaran, serta pengguna dan hak akses.

User choices: email+password login; roles Admin/Akuntan/Kasir/Viewer; PPN 11% default; seeded COA + sample data.

## Architecture
- Backend FastAPI: core.py (db, JWT bearer auth, perms), accounting.py (double-entry posting for all docs, stock moves w/ moving-average cost, payments, cash, assets), reports.py, seed.py, server.py (routes /api/*).
- Frontend React + shadcn: config-driven MasterPage, Docs (9 doc types), Payments, Cash, Reconcile, Journals, Opening, Stock, InventoryOps, Assets, Reports (10 reports, printable).
- MongoDB collections: users, accounts, customers, suppliers, currencies, taxes, payment_terms, warehouses, items, journals, documents, payments, cash_tx, stock_moves, inv_adjustments, inv_transfers, assets, asset_depr, settings, counters.

## Personas
Admin (owner), Akuntan, Kasir, Viewer.

## Implemented (2026-10-24)
- All 8 modules end-to-end with automatic journals; role permissions; seeded sample data (marked "(contoh)").
- Test iteration 1: all core flows passed; fixed lockout (email-based), duplicate payment allocations, delete of consumed stock-in docs, return line validation, disposal date check, users-nav hidden for non-admin, journal save disabled when unbalanced.
- 2026-10-24: Excel export (openpyxl, GET /api/reports/{name}/xlsx) on all 10 reports; monthly period closing (Tutup Buku page /gl/closing, settings.period_lock.locked_until, ensure_open() blocks create/delete/reconcile in closed periods, close = admin/akuntan, reopen = admin, history log). Iteration 2: 100% pass.
- 2026-10-24: Journal Excel import (template download, preview with per-journal validation, atomic commit) and Scan Nota (GPT 6 Luna vision via Emergent key reads JPG/PNG/WEBP/PDF, prefills journal form for review; file stored in Emergent object storage as journal attachment, viewable via /api/attachments/{id}). Iteration 3: 100% pass.
- 2026-10-24: Scan Nota Pemasok on Faktur Pemasok (POST /api/receipts/scan-purchase, GPT 6 Luna matches supplier/items from master, prefills form for review); generic attachments (POST /api/attachments) on all sales/purchase doc forms and cash receipt/payment, shown in lists, doc view and linked auto-journals; soft-delete on record delete. Iteration 4: 100% pass.
- 2026-10-24: Scan Nota on Pembayaran Biaya (POST /api/receipts/scan-expense; fills expense/PPN lines, cash account, attachment) and Galeri Bukti page /gallery (per-month evidence cards from journals/cash/docs, ZIP download with daftar_bukti.csv). Iteration 5: 100% pass.
- 2026-10-24: Deep links ?open=<id> on Docs/Cash/Journals (gallery & missing list open the exact record; cash detail dialog); Cek Kelengkapan Bukti panel in Galeri (GET /api/attachment-gallery/missing — cash receipt/payment + sales/purchase invoices without attachments) with Lampirkan via POST /api/attachments/link. Iteration 6: 100% pass.
- 2026-10-24: Closing requires evidence: POST /api/period-lock/close returns 409 while cash receipts/payments or invoices in the closing range lack attachments; admin can force with mandatory reason (logged). GET /api/period-lock/check, months[].missing on Tutup Buku cards; AddEvidence inside cash detail and doc view dialogs. Iteration 7: 100% pass.






## Backlog
- P1: Delete/reverse inventory adjustments, transfers, depreciation runs; multi-currency transactions (currencies master exists, transactions IDR only); period closing / lock.
- P2: Export Excel/PDF, e-Faktur format, attachment upload, audit log.
