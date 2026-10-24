import { Money, DataTable, Panel } from "../components/common";
import { fdate, num } from "../lib/format";

const Row = ({ label, value, bold, indent, testid }) => (
  <div className={`flex justify-between py-1.5 text-sm ${bold ? "border-t border-slate-300 font-bold" : ""} ${indent ? "pl-5" : ""}`}>
    <span>{label}</span><Money value={value} testid={testid} />
  </div>
);

const Group = ({ g, testid }) => (
  <div className="mb-3">
    <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">{g.title}</p>
    {g.rows.map((r) => <Row key={r.code + r.name} indent label={<><span className="mr-2 font-mono text-xs text-slate-400">{r.code}</span>{r.name}</>} value={r.amount} />)}
    {!g.rows.length && <p className="pl-5 text-xs text-slate-400">Tidak ada saldo</p>}
    <Row bold label={`Total ${g.title}`} value={g.total} testid={testid} />
  </div>
);

export function BalanceSheet({ d }) {
  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
      <div>
        <h3 className="font-heading mb-3 text-lg font-bold">ASET</h3>
        {d.assets.map((g) => <Group key={g.title} g={g} />)}
        <Row bold label="TOTAL ASET" value={d.total_assets} testid="bs-total-assets" />
      </div>
      <div>
        <h3 className="font-heading mb-3 text-lg font-bold">KEWAJIBAN & EKUITAS</h3>
        {d.liabilities.map((g) => <Group key={g.title} g={g} />)}
        <Group g={d.equity} testid="bs-total-equity" />
        <Row bold label="TOTAL KEWAJIBAN & EKUITAS" value={d.total_liabilities_equity} testid="bs-total-le" />
        <p data-testid="bs-balanced" className={`mt-2 text-xs font-semibold ${d.balanced ? "text-green-700" : "text-red-600"}`}>{d.balanced ? "✓ Neraca seimbang" : "Neraca tidak seimbang"}</p>
      </div>
    </div>
  );
}

export function IncomeStatement({ d }) {
  return (
    <div className="max-w-3xl">
      <Group g={d.revenue} />
      <Group g={d.cogs} />
      <Row bold label="LABA KOTOR" value={d.gross_profit} testid="is-gross" />
      <div className="mt-4"><Group g={d.opex} /></div>
      <Row bold label="LABA OPERASIONAL" value={d.operating_profit} />
      <div className="mt-4"><Group g={d.other_income} /><Group g={d.other_expense} /></div>
      <div className="mt-2 rounded-sm bg-slate-900 px-4 py-3 text-white"><div className="flex justify-between font-bold"><span>LABA (RUGI) BERSIH</span><Money value={d.net_profit} testid="is-net-profit" /></div></div>
    </div>
  );
}

export function CashFlow({ d }) {
  return (
    <div className="max-w-3xl">
      <Row label="Saldo Kas & Bank Awal Periode" value={d.opening} testid="cf-opening" />
      {d.sections.map((s) => (
        <div key={s.key} className="mt-4">
          <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">{s.title}</p>
          {s.rows.map((r) => <Row key={r.name} indent label={r.name} value={r.amount} />)}
          {!s.rows.length && <p className="pl-5 text-xs text-slate-400">—</p>}
          <Row bold label={`Kas Bersih ${s.title.replace("Arus Kas dari ", "")}`} value={s.total} />
        </div>
      ))}
      <div className="mt-4"><Row bold label="Kenaikan (Penurunan) Kas Bersih" value={d.net_change} /></div>
      <div className="mt-2 rounded-sm bg-slate-900 px-4 py-3 text-white"><div className="flex justify-between font-bold"><span>SALDO KAS & BANK AKHIR</span><Money value={d.closing} testid="cf-closing" /></div></div>
    </div>
  );
}

export function TrialBalance({ d }) {
  return (
    <DataTable testid="tb-table" rows={[...d.rows, { code: "", name: "TOTAL", debit: d.total_debit, credit: d.total_credit, _t: true }]} rowKey="code" columns={[
      { key: "code", label: "Kode", className: "font-mono text-xs" }, { key: "name", label: "Akun", render: (r) => r._t ? <b>{r.name}</b> : r.name },
      { key: "type", label: "Tipe" },
      { key: "debit", label: "Debit", align: "right", render: (r) => <Money value={r.debit} className={r._t ? "font-bold" : ""} /> },
      { key: "credit", label: "Kredit", align: "right", render: (r) => <Money value={r.credit} className={r._t ? "font-bold" : ""} /> },
    ]} />
  );
}

export function Ledger({ d }) {
  if (!d.account) return <p className="text-sm text-slate-500">Pilih akun untuk melihat buku besar.</p>;
  return (
    <>
      <p className="mb-3 text-sm">Akun <b>{d.account.code} · {d.account.name}</b> ({d.account.type}) · Saldo awal <Money value={d.opening} className="font-semibold" /></p>
      <DataTable testid="ledger-table" rows={d.rows} rowKey="number" columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) }, { key: "number", label: "No. Jurnal", className: "font-mono text-xs" },
        { key: "description", label: "Keterangan" }, { key: "debit", label: "Debit", align: "right", money: true },
        { key: "credit", label: "Kredit", align: "right", money: true }, { key: "balance", label: "Saldo", align: "right", money: true },
      ]} />
      <div className="mt-3 flex justify-end gap-6 text-sm"><span>Total Debit <Money value={d.total_debit} className="font-bold" /></span><span>Total Kredit <Money value={d.total_credit} className="font-bold" /></span><span>Saldo Akhir <Money value={d.closing} className="font-bold" testid="ledger-closing" /></span></div>
    </>
  );
}

export function DocReport({ d, side }) {
  const who = side === "sales" ? "Pelanggan" : "Pemasok";
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {[["Subtotal", d.subtotal], ["PPN", d.tax], ["Total Faktur", d.total], ["Total Retur", d.returns]].map(([l, v]) => (
          <Panel key={l} className="p-3"><p className="text-[11px] uppercase tracking-wider text-slate-500">{l}</p><Money value={v} className="font-bold" testid={`docrep-${l.toLowerCase().replace(" ", "-")}`} /></Panel>))}
      </div>
      <DataTable testid="docrep-table" rows={d.rows} rowKey="number" columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) }, { key: "number", label: "Faktur", className: "font-mono text-xs" },
        { key: "partner_name", label: who }, { key: "subtotal", label: "Subtotal", align: "right", money: true },
        { key: "tax", label: "PPN", align: "right", money: true }, { key: "total", label: "Total", align: "right", money: true },
        { key: "status", label: "Status" },
      ]} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div><h4 className="font-heading mb-2 font-semibold">Per {who}</h4><DataTable testid="docrep-partner" rows={d.by_partner} rowKey="name" columns={[{ key: "name", label: who }, { key: "amount", label: "Total", align: "right", money: true }]} /></div>
        <div><h4 className="font-heading mb-2 font-semibold">Per Barang/Jasa</h4><DataTable testid="docrep-item" rows={d.by_item} rowKey="name" columns={[{ key: "name", label: "Barang/Jasa" }, { key: "qty", label: "Qty", align: "right", render: (r) => num(r.qty) }, { key: "amount", label: "Nilai", align: "right", money: true }]} /></div>
      </div>
    </div>
  );
}

export function Aging({ d, side }) {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
        {d.buckets.map((b) => <Panel key={b.name} className="p-3"><p className="text-[11px] uppercase tracking-wider text-slate-500">{b.name}</p><Money value={b.amount} className="text-sm font-bold" /></Panel>)}
        <Panel className="bg-slate-900 p-3 text-white"><p className="text-[11px] uppercase tracking-wider text-slate-400">Total</p><Money value={d.total} className="text-sm font-bold" testid="aging-total" /></Panel>
      </div>
      <DataTable testid="aging-table" rows={d.rows} rowKey="number" columns={[
        { key: "number", label: "Faktur", className: "font-mono text-xs" }, { key: "partner_name", label: side === "sales" ? "Pelanggan" : "Pemasok" },
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) }, { key: "due_date", label: "Jatuh Tempo", render: (r) => fdate(r.due_date) },
        { key: "days_overdue", label: "Hari Lewat", align: "right" }, { key: "bucket", label: "Umur" },
        { key: "total", label: "Total", align: "right", money: true }, { key: "balance", label: "Sisa", align: "right", money: true },
      ]} />
    </div>
  );
}
