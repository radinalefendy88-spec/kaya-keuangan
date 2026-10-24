import { useParams } from "react-router-dom";
import MasterPage from "../components/MasterPage";
import { Money, Panel, StatusBadge } from "../components/common";
import { ACC_TYPES, ROLE_LABEL } from "../lib/format";

const yes = (k) => (r) => (r[k] ? <StatusBadge status="Aktif" /> : <span className="text-slate-300">—</span>);
const accSel = (key, label, filter) => ({
  key, label, type: "select", source: "/master/accounts", filter,
  map: (a) => ({ value: a.code, label: `${a.code} · ${a.name}` }),
});
const termSel = { key: "payment_term_id", label: "Syarat Pembayaran", type: "select", source: "/master/payment_terms", map: (t) => ({ value: t.id, label: t.name }) };
const partnerFields = [
  { key: "code", label: "Kode", required: true }, { key: "name", label: "Nama", required: true },
  { key: "contact", label: "Kontak" }, { key: "phone", label: "Telepon" }, { key: "email", label: "Email" },
  { key: "npwp", label: "NPWP" }, termSel, { key: "address", label: "Alamat", type: "textarea", wide: true },
];
const partnerCols = [
  { key: "code", label: "Kode", className: "font-mono text-xs" }, { key: "name", label: "Nama", className: "font-medium" },
  { key: "contact", label: "Kontak" }, { key: "phone", label: "Telepon" }, { key: "address", label: "Alamat" },
];

const ROLE_INFO = (
  <Panel className="mb-4 grid grid-cols-1 gap-3 p-4 text-xs text-slate-600 sm:grid-cols-4">
    <p><b className="text-slate-900">Admin</b> — akses penuh termasuk pengguna & identitas perusahaan.</p>
    <p><b className="text-slate-900">Akuntan</b> — semua transaksi, jurnal, master data & laporan.</p>
    <p><b className="text-slate-900">Kasir</b> — kas & bank, penerimaan & pembayaran; lainnya hanya lihat.</p>
    <p><b className="text-slate-900">Viewer</b> — hanya melihat data dan laporan.</p>
  </Panel>
);

export const MASTERS = {
  accounts: {
    title: "Daftar Akun", group: "Buku Besar", module: "gl", endpoint: "/master/accounts",
    columns: [
      { key: "code", label: "Kode", className: "font-mono text-xs" }, { key: "name", label: "Nama Akun", className: "font-medium" },
      { key: "type", label: "Tipe", render: (r) => ACC_TYPES[r.code?.[0]] }, { key: "is_cash", label: "Kas/Bank", render: yes("is_cash") },
    ],
    fields: [
      { key: "code", label: "Kode Akun", required: true, lockOnEdit: true, placeholder: "1-1220", hint: "Awalan: 1 Aset, 2 Kewajiban, 3 Ekuitas, 4 Pendapatan, 5 HPP, 6 Beban, 7/8 Lain-lain" },
      { key: "name", label: "Nama Akun", required: true }, { key: "is_cash", label: "Akun Kas / Bank", type: "checkbox" },
      { key: "description", label: "Keterangan", type: "textarea", wide: true },
    ],
  },
  customers: { title: "Pelanggan", group: "Data Master", module: "master", endpoint: "/master/customers", columns: partnerCols, fields: partnerFields },
  suppliers: { title: "Pemasok", group: "Data Master", module: "master", endpoint: "/master/suppliers", columns: partnerCols, fields: partnerFields },
  currencies: {
    title: "Mata Uang", group: "Data Master", module: "master", endpoint: "/master/currencies",
    columns: [{ key: "code", label: "Kode" }, { key: "name", label: "Nama" }, { key: "symbol", label: "Simbol" },
      { key: "rate", label: "Kurs ke IDR", align: "right", money: true }, { key: "is_base", label: "Mata Uang Dasar", render: yes("is_base") }],
    fields: [{ key: "code", label: "Kode", required: true }, { key: "name", label: "Nama", required: true }, { key: "symbol", label: "Simbol" },
      { key: "rate", label: "Kurs ke IDR", type: "number" }, { key: "is_base", label: "Mata Uang Dasar", type: "checkbox" }],
  },
  taxes: {
    title: "Pajak", group: "Data Master", module: "master", endpoint: "/master/taxes",
    columns: [{ key: "code", label: "Kode" }, { key: "name", label: "Nama" }, { key: "rate", label: "Tarif (%)", align: "right" },
      { key: "is_default", label: "Default", render: yes("is_default") }],
    fields: [{ key: "code", label: "Kode", required: true }, { key: "name", label: "Nama", required: true },
      { key: "rate", label: "Tarif (%)", type: "number" }, { key: "is_default", label: "Jadikan default transaksi", type: "checkbox" }],
  },
  payment_terms: {
    title: "Syarat Pembayaran", group: "Data Master", module: "master", endpoint: "/master/payment_terms",
    columns: [{ key: "code", label: "Kode" }, { key: "name", label: "Nama" }, { key: "days", label: "Jangka (hari)", align: "right" }],
    fields: [{ key: "code", label: "Kode", required: true }, { key: "name", label: "Nama", required: true }, { key: "days", label: "Jangka waktu (hari)", type: "number" }],
  },
  warehouses: {
    title: "Gudang", group: "Persediaan", module: "inventory", endpoint: "/master/warehouses",
    columns: [{ key: "code", label: "Kode" }, { key: "name", label: "Nama Gudang", className: "font-medium" }, { key: "address", label: "Alamat" }],
    fields: [{ key: "code", label: "Kode", required: true }, { key: "name", label: "Nama", required: true }, { key: "address", label: "Alamat", type: "textarea", wide: true }],
  },
  items: {
    title: "Barang & Jasa", group: "Persediaan", module: "inventory", endpoint: "/master/items", defaults: { type: "jasa" },
    columns: [
      { key: "code", label: "Kode", className: "font-mono text-xs" }, { key: "name", label: "Nama", className: "font-medium" },
      { key: "type", label: "Tipe", render: (r) => <span className="text-xs uppercase tracking-wider text-slate-500">{r.type}</span> },
      { key: "unit", label: "Satuan" }, { key: "price", label: "Harga Jual", align: "right", money: true },
      { key: "cost", label: "Harga Pokok", align: "right", render: (r) => <Money value={r.cost} /> },
    ],
    fields: [
      { key: "code", label: "Kode", required: true }, { key: "name", label: "Nama", required: true },
      { key: "type", label: "Tipe", type: "select", options: [{ value: "barang", label: "Barang (berstok)" }, { value: "jasa", label: "Jasa" }] },
      { key: "unit", label: "Satuan" }, { key: "price", label: "Harga Jual", type: "number" },
      { key: "cost", label: "Harga Pokok / Beli", type: "number", hint: "Barang: diperbarui otomatis (rata-rata) saat pembelian" },
      accSel("income_account", "Akun Pendapatan", (a) => "47".includes(a.code[0])),
      accSel("expense_account", "Akun Beban (jasa dibeli)", (a) => "1568".includes(a.code[0])),
    ],
  },
  users: {
    title: "Pengguna & Hak Akses", group: "Pengaturan", module: "users", endpoint: "/users", info: ROLE_INFO,
    defaults: { role: "viewer", active: true },
    columns: [
      { key: "name", label: "Nama", className: "font-medium" }, { key: "email", label: "Email" },
      { key: "role", label: "Peran", render: (r) => <span className="rounded-sm bg-slate-900 px-2 py-0.5 text-[11px] font-semibold text-amber-400">{ROLE_LABEL[r.role]}</span> },
      { key: "active", label: "Status", render: (r) => <StatusBadge status={r.active ? "Aktif" : "Dihapus"} /> },
    ],
    fields: [
      { key: "name", label: "Nama", required: true }, { key: "email", label: "Email", required: true, lockOnEdit: true },
      { key: "role", label: "Peran", type: "select", options: Object.entries(ROLE_LABEL).map(([value, label]) => ({ value, label })) },
      { key: "password", label: "Kata Sandi", type: "password", hint: "Minimal 8 karakter. Kosongkan saat ubah jika tidak diganti." },
      { key: "active", label: "Akun aktif", type: "checkbox" },
    ],
  },
};

export default function Masters({ entity }) {
  const params = useParams();
  const key = entity || params.entity;
  const cfg = MASTERS[key];
  if (!cfg) return <p>Halaman tidak ditemukan</p>;
  return <MasterPage cfg={{ ...cfg, key }} />;
}
