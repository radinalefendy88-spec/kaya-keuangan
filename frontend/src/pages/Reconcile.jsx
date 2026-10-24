import { useState } from "react";
import { Checkbox } from "../components/ui/checkbox";
import { Input } from "../components/ui/input";
import { PageHeader, Panel, Field, Pick, Money, DataTable } from "../components/common";
import { api } from "../lib/api";
import { useFetch, useList, submit } from "../lib/hooks";
import { accOpts, fdate, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

export default function Reconcile() {
  const { can } = useAuth();
  const accounts = useList("/master/accounts");
  const [account, setAccount] = useState("1-1200");
  const [end, setEnd] = useState(today());
  const [statement, setStatement] = useState("");
  const { data, loading, reload } = useFetch(account ? `/reconcile?account=${account}&end=${end}` : null);
  const d = data || { rows: [], book_balance: 0, cleared_balance: 0 };
  const diff = Number(statement || 0) - d.cleared_balance;

  const toggle = async (r, v) => {
    if (await submit(() => api.post("/reconcile/toggle", { journal_id: r.journal_id, account, value: v }))) reload();
  };

  return (
    <div>
      <PageHeader title="Rekonsiliasi Bank" subtitle="Kas & Bank" />
      <Panel className="mb-4 grid grid-cols-1 gap-4 p-4 sm:grid-cols-3">
        <Field label="Akun Bank"><Pick testid="recon-account" value={account} options={accOpts(accounts, (a) => a.is_cash)} onChange={setAccount} /></Field>
        <Field label="Per Tanggal"><Input data-testid="recon-end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
        <Field label="Saldo Rekening Koran"><Input data-testid="recon-statement" type="number" value={statement} onChange={(e) => setStatement(e.target.value)} placeholder="Saldo menurut bank" /></Field>
      </Panel>
      <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Panel className="p-4"><p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Saldo Buku</p><Money value={d.book_balance} className="text-lg font-bold" testid="recon-book" /></Panel>
        <Panel className="p-4"><p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Saldo Tercocokkan</p><Money value={d.cleared_balance} className="text-lg font-bold" testid="recon-cleared" /></Panel>
        <Panel className={`p-4 ${Math.abs(diff) < 0.01 ? "border-green-300 bg-green-50" : "border-amber-300 bg-amber-50"}`}>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Selisih (Rek. Koran − Tercocokkan)</p>
          <Money value={diff} className="text-lg font-bold" testid="recon-diff" />
        </Panel>
      </div>
      <DataTable testid="recon-table" loading={loading} rows={d.rows} rowKey="journal_id" columns={[
        { key: "ok", label: "Cocok", render: (r) => <Checkbox data-testid={`recon-check-${r.number}`} disabled={!can("cash")} checked={r.reconciled} onCheckedChange={(v) => toggle(r, !!v)} /> },
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
        { key: "number", label: "No. Jurnal", className: "font-mono text-xs" },
        { key: "description", label: "Keterangan" },
        { key: "in", label: "Masuk", align: "right", render: (r) => r.amount > 0 && <Money value={r.amount} /> },
        { key: "out", label: "Keluar", align: "right", render: (r) => r.amount < 0 && <Money value={-r.amount} /> },
      ]} />
    </div>
  );
}
