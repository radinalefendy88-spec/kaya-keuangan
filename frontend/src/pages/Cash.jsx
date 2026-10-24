import { useState } from "react";
import { useParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, DeleteButton, Field, Money, Pick } from "../components/common";
import { AccountLines } from "../components/LineEditors";
import { AttachmentUploader, AttachmentLink } from "../components/ReceiptScan";
import { api } from "../lib/api";
import { useFetch, useList, submit } from "../lib/hooks";
import { accOpts, fdate, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

const CFG = {
  receipt: { title: "Penerimaan Uang", hint: "Uang masuk ke kas/bank dari sumber selain pelanggan (setoran modal, pendapatan lain, dll).", counter: "Dari Akun (Kredit)" },
  payment: { title: "Pembayaran Biaya", hint: "Pengeluaran kas/bank untuk biaya operasional.", counter: "Untuk Akun Beban (Debit)" },
  transfer: { title: "Perpindahan Dana", hint: "Memindahkan dana antar akun kas & bank." },
};

export default function Cash() {
  const { kind } = useParams();
  const cfg = CFG[kind];
  const { can } = useAuth();
  const { data, loading, reload } = useFetch(`/cash?kind=${kind}`);
  const accounts = useList("/master/accounts");
  const cashOpts = accOpts(accounts, (a) => a.is_cash);
  const amap = Object.fromEntries(accounts.map((a) => [a.code, a.name]));
  const [form, setForm] = useState(null);
  const total = form ? (kind === "transfer" ? Number(form.amount || 0) : form.lines.reduce((s, l) => s + Number(l.amount || 0), 0)) : 0;

  const save = async () => {
    const ok = await submit(() => api.post("/cash", { ...form, kind, amount: Number(form.amount || 0), attachment_ids: form.attachments.map((a) => a.id) }), "Transaksi tersimpan & jurnal dibuat");
    if (ok) { setForm(null); reload(); }
  };

  return (
    <div>
      <PageHeader title={cfg.title} subtitle="Kas & Bank" actions={can("cash") && (
        <Button data-testid="add-cash-btn" className="bg-slate-900 hover:bg-slate-800" onClick={() => setForm({ date: today(), cash_account: "", to_account: "", amount: "", description: "", attachments: [], lines: [{ account_code: "", memo: "", amount: "" }] })}>
          <Plus className="mr-1 h-4 w-4" /> Transaksi Baru
        </Button>)} />
      <p className="-mt-3 mb-5 text-sm text-slate-500">{cfg.hint}</p>
      <DataTable testid="cash-table" loading={loading} rows={data} columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
        { key: "number", label: "No. Bukti", className: "font-mono text-xs" },
        { key: "cash_account_name", label: kind === "transfer" ? "Dari" : "Kas/Bank" },
        ...(kind === "transfer" ? [{ key: "to_account", label: "Ke", render: (r) => amap[r.to_account] || r.to_account }]
          : [{ key: "lines", label: "Akun Lawan", render: (r) => r.lines.map((l) => amap[l.account_code] || l.account_code).join(", ") }]),
        { key: "description", label: "Keterangan", render: (r) => <div>{r.description}{r.attachments?.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{r.attachments.map((a) => <AttachmentLink key={a.id} a={a} testid={`cash-attachment-${r.number}`} />)}</div>}</div> },
        { key: "total", label: "Nominal", align: "right", money: true },
        { key: "_a", label: "", render: (r) => can("cash") && <DeleteButton testid={`delete-cash-${r.number}`} onConfirm={async () => { if (await submit(() => api.delete(`/cash/${r.id}`), "Transaksi dihapus")) reload(); }} /> },
      ]} />
      <Dialog open={!!form} onOpenChange={(o) => !o && setForm(null)}>
        <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-3xl">
          <DialogHeader><DialogTitle className="font-heading">{cfg.title}</DialogTitle></DialogHeader>
          {form && <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Tanggal"><Input data-testid="cash-date" type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></Field>
              <Field label={kind === "transfer" ? "Dari Akun Kas/Bank" : "Akun Kas/Bank"}><Pick testid="cash-account" value={form.cash_account} options={cashOpts} onChange={(v) => setForm({ ...form, cash_account: v })} /></Field>
              {kind === "transfer" && <>
                <Field label="Ke Akun Kas/Bank"><Pick testid="cash-to-account" value={form.to_account} options={cashOpts} onChange={(v) => setForm({ ...form, to_account: v })} /></Field>
                <Field label="Nominal"><Input data-testid="cash-amount" type="number" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></Field>
              </>}
              <Field label="Keterangan" className="sm:col-span-2"><Input data-testid="cash-description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
            </div>
            {kind !== "transfer" && <>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{cfg.counter}</p>
              <AccountLines testid="cash-lines" mode="amount" lines={form.lines} setLines={(lines) => setForm({ ...form, lines })} accounts={accounts} filter={(a) => !a.is_cash} />
            </>}
            <div className="text-right text-sm">Total: <Money value={total} className="text-base font-bold" testid="cash-total" /></div>
            {kind !== "transfer" && <Field label="Foto / PDF Bukti"><AttachmentUploader value={form.attachments} onChange={(attachments) => setForm({ ...form, attachments })} /></Field>}
          </div>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setForm(null)}>Batal</Button>
            <Button data-testid="cash-save-btn" className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
