import { LayoutDashboard, BookOpen, Wallet, ShoppingCart, Truck, Boxes, Building2, BarChart3, Settings } from "lucide-react";

export const NAV = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard, to: "/" },
  {
    key: "gl", label: "Buku Besar", icon: BookOpen, items: [
      { label: "Daftar Akun", to: "/master/accounts" },
      { label: "Saldo Awal", to: "/gl/opening" },
      { label: "Jurnal Umum", to: "/gl/journals/general" },
      { label: "Jurnal Penyesuaian", to: "/gl/journals/adjustment" },
      { label: "Reklasifikasi Akun", to: "/gl/journals/reclass" },
      { label: "Tutup Buku", to: "/gl/closing" },
    ],
  },
  {
    key: "cash", label: "Kas & Bank", icon: Wallet, items: [
      { label: "Penerimaan Uang", to: "/cash/receipt" },
      { label: "Pembayaran Biaya", to: "/cash/payment" },
      { label: "Perpindahan Dana", to: "/cash/transfer" },
      { label: "Rekonsiliasi Bank", to: "/cash/reconcile" },
    ],
  },
  {
    key: "sales", label: "Penjualan", icon: ShoppingCart, items: [
      { label: "Penawaran", to: "/doc/sales_quote" },
      { label: "Pesanan Penjualan", to: "/doc/sales_order" },
      { label: "Pengiriman", to: "/doc/sales_delivery" },
      { label: "Faktur Penjualan", to: "/doc/sales_invoice" },
      { label: "Penerimaan Pembayaran", to: "/payment/sales" },
      { label: "Retur Penjualan", to: "/doc/sales_return" },
    ],
  },
  {
    key: "purchase", label: "Pembelian", icon: Truck, items: [
      { label: "Pesanan Pembelian", to: "/doc/purchase_order" },
      { label: "Penerimaan Barang", to: "/doc/purchase_receipt" },
      { label: "Faktur Pemasok", to: "/doc/purchase_invoice" },
      { label: "Pembayaran Utang", to: "/payment/purchase" },
      { label: "Retur Pembelian", to: "/doc/purchase_return" },
    ],
  },
  {
    key: "inventory", label: "Persediaan", icon: Boxes, items: [
      { label: "Barang & Jasa", to: "/master/items" },
      { label: "Stok & Kartu Stok", to: "/inventory/stock" },
      { label: "Gudang", to: "/master/warehouses" },
      { label: "Penyesuaian Persediaan", to: "/inventory/adjustments" },
      { label: "Perpindahan Barang", to: "/inventory/transfers" },
    ],
  },
  {
    key: "assets", label: "Aset Tetap", icon: Building2, items: [
      { label: "Daftar Aset", to: "/assets/list" },
      { label: "Penyusutan", to: "/assets/depreciation" },
      { label: "Pelepasan Aset", to: "/assets/disposal" },
    ],
  },
  {
    key: "reports", label: "Laporan", icon: BarChart3, items: [
      { label: "Neraca", to: "/reports/neraca" },
      { label: "Laba Rugi", to: "/reports/laba-rugi" },
      { label: "Arus Kas", to: "/reports/arus-kas" },
      { label: "Neraca Saldo", to: "/reports/neraca-saldo" },
      { label: "Buku Besar", to: "/reports/buku-besar" },
      { label: "Penjualan", to: "/reports/penjualan" },
      { label: "Pembelian", to: "/reports/pembelian" },
      { label: "Piutang", to: "/reports/piutang" },
      { label: "Utang", to: "/reports/utang" },
      { label: "Persediaan", to: "/reports/persediaan" },
      { label: "Galeri Bukti", to: "/gallery" },
    ],
  },
  {
    key: "settings", label: "Pengaturan & Master", icon: Settings, items: [
      { label: "Identitas Perusahaan", to: "/settings/company" },
      { label: "Pelanggan", to: "/master/customers" },
      { label: "Pemasok", to: "/master/suppliers" },
      { label: "Mata Uang", to: "/master/currencies" },
      { label: "Pajak", to: "/master/taxes" },
      { label: "Syarat Pembayaran", to: "/master/payment_terms" },
      { label: "Pengguna & Hak Akses", to: "/settings/users", admin: true },
    ],
  },
];
