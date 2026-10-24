import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";
import { PageHeader, Panel, Stat, Money, DataTable } from "../components/common";
import { useFetch } from "../lib/hooks";
import { fdate, rupiah } from "../lib/format";

export default function Dashboard() {
  const { data } = useFetch("/dashboard");
  const d = data || { series: [], cash_accounts: [], recent_journals: [], overdue: [] };
  return (
    <div>
      <PageHeader title="Ringkasan Keuangan" subtitle="Dashboard" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Stat label="Saldo Kas & Bank" value={d.cash_total} testid="kpi-cash" />
        <Stat label="Piutang Usaha" value={d.receivable} testid="kpi-receivable" tone="text-blue-700" />
        <Stat label="Utang Usaha" value={d.payable} testid="kpi-payable" tone="text-red-700" />
        <Stat label="Pendapatan Bulan Ini" value={d.month_revenue} testid="kpi-revenue" tone="text-green-700" />
        <Stat label="Beban Bulan Ini" value={d.month_expense} testid="kpi-expense" />
      </div>
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Panel className="p-5 lg:col-span-8">
          <h3 className="font-heading mb-4 text-base font-semibold">Pendapatan vs Beban · 6 Bulan</h3>
          <div className="h-72" data-testid="chart-revenue-expense">
            <ResponsiveContainer>
              <BarChart data={d.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${(v / 1e6).toFixed(0)} jt`} />
                <Tooltip formatter={(v) => rupiah(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="pendapatan" name="Pendapatan" fill="#0F172A" radius={[2, 2, 0, 0]} />
                <Bar dataKey="beban" name="Beban" fill="#F59E0B" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel className="p-5 lg:col-span-4">
          <h3 className="font-heading mb-4 text-base font-semibold">Saldo per Akun Kas/Bank</h3>
          <div className="divide-y divide-slate-100">
            {d.cash_accounts.map((c) => (
              <div key={c.code} className="flex items-center justify-between py-2.5 text-sm">
                <span><span className="mr-2 font-mono text-xs text-slate-400">{c.code}</span>{c.name}</span>
                <Money value={c.balance} className="font-semibold" />
              </div>
            ))}
          </div>
        </Panel>
        <div className="lg:col-span-7">
          <h3 className="font-heading mb-3 text-base font-semibold">Jurnal Terbaru</h3>
          <DataTable testid="recent-journals" rows={d.recent_journals} columns={[
            { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
            { key: "number", label: "No.", className: "font-mono text-xs" },
            { key: "description", label: "Keterangan" },
            { key: "total", label: "Nilai", align: "right", money: true },
          ]} />
        </div>
        <div className="lg:col-span-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-heading text-base font-semibold">Piutang Jatuh Tempo</h3>
            <Link to="/reports/piutang" className="text-xs font-semibold text-amber-600 hover:underline" data-testid="link-ar-report">Lihat laporan</Link>
          </div>
          <DataTable testid="overdue-invoices" rows={d.overdue} rowKey="number" empty="Tidak ada piutang jatuh tempo" columns={[
            { key: "number", label: "Faktur", className: "font-mono text-xs" },
            { key: "partner_name", label: "Pelanggan" },
            { key: "days_overdue", label: "Hari", align: "right" },
            { key: "balance", label: "Sisa", align: "right", money: true },
          ]} />
        </div>
      </div>
    </div>
  );
}
