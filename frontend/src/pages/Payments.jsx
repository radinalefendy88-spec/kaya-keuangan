import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, DeleteButton, Field, Money, Pick } from "../components/common";
import { api } from "../lib/api";
import { useFetch, useList, submit } from "../lib/hooks";
import { accOpts, fdate, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

function PaymentForm({ kind, onClose, onSaved }) {
  const sales = kind === "sales";
  const partners = useList(sales ? "/master/customers" : "/master/suppliers");
  const accounts = useList("/master/accounts");
  const [f, setF] = useState({ date: today(), partner_id: "", cash_account: "", notes: "" });
  const [invoices, setInvoices] = useState([]);
  const [alloc, setAlloc] = useState({});
  useEffect(() => {
    if (!f.partner_id) return;
    api.get(`/docs/${kind}_invoice?partner_id=${f.partner_id}`).then((r) => setInvoices(r.data.filter((d) => d.balance > 0)));
    setAlloc({});
  }, [f.partner_id, kind]);
  const total = Object.values(alloc).reduce((s, v) => s + Number(v || 0), 0);
  const save = async () => {
    const body = { ...f, allocations: Object.entries(alloc).map(([invoice_id, amount]) => ({ invoice_id, amount: Number(amount || 0) })) };
    if (await submit(() => api.post(`/payments/${kind}`, body), "Pembayaran tersimpan")) onSaved();
  };
  return (
    <>
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label={sales ? "Pelanggan *" : "Pemasok *"}><Pick testid="pay-partner" value={f.partner_id} options={partners.map((p) => ({ value: p.id, label: p.name }))} onChange={(v) => setF({ ...f, partner_id: v })} /></Field>
          <Field label="Tanggal"><Input data-testid="pay-date" type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
          <Field label={sales ? "Masuk ke Kas/Bank *" : "Dibayar dari Kas/Bank *"}><Pick testid="pay-cash-account" value={f.cash_account} options={accOpts(accounts, (a) => a.is_cash)} onChange={(v) => setF({ ...f, cash_account: v })} /></Field>
        </div>
        <div className="overflow-x-auto rounded-md border border-slate-200">
          <table className="w-full min-w-[600px] text-sm" data-testid="pay-invoices-table">
            <thead className="bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500"><tr>
              <th className="px-3 py-2 text-left">Faktur</th><th className="px-3 py-2 text-left">Jatuh Tempo</th><th className="px-3 py-2 text-right">Sisa Tagihan</th><th className="w-48 px-3 py-2 text-right">Dibayar</th>
            </tr></thead>
            <tbody>
              {invoices.map((d) => (
                <tr key={d.id} className="border-t border-slate-100">
                  <td className="px-3 py-1.5 font-mono text-xs">{d.number}</td><td className="px-3 py-1.5">{fdate(d.due_date)}</td>
                  <td className="px-3 py-1.5 text-right"><Money value={d.balance} /></td>
                  <td className="px-3 py-1.5"><div className="flex gap-1">
                    <Input data-testid={`pay-amount-${d.number}`} type="number" className="text-right" value={alloc[d.id] ?? ""} onChange={(e) => setAlloc({ ...alloc, [d.id]: e.target.value })} />
                    <Button type="button" size="sm" variant="outline" data-testid={`pay-full-${d.number}`} onClick={() => setAlloc({ ...alloc, [d.id]: d.balance })}>Lunasi</Button>
                  </div></td>
                </tr>))}
              {!invoices.length && <tr><td colSpan={4} className="py-8 text-center text-slate-400">{f.partner_id ? "Tidak ada faktur terbuka" : "Pilih pihak terlebih dahulu"}</td></tr>}
            </tbody>
          </table>
        </div>
        <Field label="Catatan"><Input data-testid="pay-notes" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
        <div className="text-right text-sm">Total Pembayaran: <Money value={total} className="text-base font-bold" testid="pay-total" /></div>
      </div>
      <DialogFooter className="mt-4">
        <Button variant="outline" onClick={onClose}>Batal</Button>
        <Button data-testid="pay-save-btn" className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan</Button>
      </DialogFooter>
    </>
  );
}

export default function Payments() {
  const { kind } = useParams();
  const sales = kind === "sales";
  const title = sales ? "Penerimaan Pembayaran Pelanggan" : "Pembayaran Utang Pemasok";
  const { can } = useAuth();
  const { data, loading, reload } = useFetch(`/payments/${kind}`);
  const accounts = useList("/master/accounts");
  const amap = Object.fromEntries(accounts.map((a) => [a.code, a.name]));
  const [open, setOpen] = useState(false);
  return (
    <div>
      <PageHeader title={title} subtitle={sales ? "Penjualan" : "Pembelian"} actions={can("payments") && (
        <Button data-testid="add-payment-btn" className="bg-slate-900 hover:bg-slate-800" onClick={() => setOpen(true)}><Plus className="mr-1 h-4 w-4" /> Catat Pembayaran</Button>)} />
      <DataTable testid="payments-table" loading={loading} rows={data} columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
        { key: "number", label: "Nomor", className: "font-mono text-xs" },
        { key: "partner_name", label: sales ? "Pelanggan" : "Pemasok", className: "font-medium" },
        { key: "cash_account", label: "Kas/Bank", render: (r) => amap[r.cash_account] || r.cash_account },
        { key: "alloc", label: "Faktur", render: (r) => <span className="font-mono text-xs">{r.allocations.map((a) => a.invoice_number).join(", ")}</span> },
        { key: "total", label: "Total", align: "right", money: true },
        { key: "_a", label: "", render: (r, i) => can("payments") && <DeleteButton testid={`delete-payment-${i}`} onConfirm={async () => { if (await submit(() => api.delete(`/payments/${kind}/${r.id}`), "Pembayaran dihapus")) reload(); }} /> },
      ]} />
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-3xl">
          <DialogHeader><DialogTitle className="font-heading">{title}</DialogTitle></DialogHeader>
          {open && <PaymentForm kind={kind} onClose={() => setOpen(false)} onSaved={() => { setOpen(false); reload(); }} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
