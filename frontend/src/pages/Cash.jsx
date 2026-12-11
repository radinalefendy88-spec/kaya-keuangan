import { useState } from "react";
import { useParams } from "react-router-dom";
import { Plus, Camera } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, DeleteButton, Field, Money, Pick } from "../components/common";
import { AccountLines } from "../components/LineEditors";
import { AttachmentUploader, AttachmentLink, ReceiptScan, ExtractedInfo } from "../components/ReceiptScan";
import { AddEvidence } from "../components/MissingEvidence";
import { api } from "../lib/api";
import { useFetch, useList, submit, useOpenParam } from "../lib/hooks";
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
  const [detail, setDetail] = useState(null);
  useOpenParam(data, setDetail);
  const [scanning, setScanning] = useState(false);
  const fromScan = (d) => {
    setScanning(false);
    setForm((x) => ({ ...x, date: d.date || x.date, description: d.description || x.description, cash_account: d.cash_account || x.cash_account,
      lines: d.lines.length ? d.lines : x.lines, attachments: [...x.attachments, d.attachment], extracted: d.extracted }));
  };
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
        { key: "number", label: "No. Bukti", render: (r) => <button data-testid={`cash-detail-${r.number}`} className="font-mono text-xs hover:text-amber-700 hover:underline" onClick={() => setDetail(r)}>{r.number}</button> },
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
            {kind === "payment" && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50/50 p-3">
                <p className="text-sm text-slate-600">Punya foto nota/kwitansi? AI mengisi akun beban, nominal dan kas/bank.</p>
                <Button type="button" variant="outline" data-testid="scan-expense-btn" className="border-amber-400 text-amber-800 hover:bg-amber-50" onClick={() => setScanning(true)}><Camera className="mr-1 h-4 w-4" /> Scan Nota</Button>
              </div>
            )}
            <ExtractedInfo ex={form.extracted} />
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
      <Dialog open={!!detail} onOpenChange={(o) => !o && setDetail(null)}>
        <DialogContent className="sm:max-w-2xl" data-testid="cash-detail-dialog">
          <DialogHeader><DialogTitle className="font-heading">{cfg.title} · <span className="font-mono">{detail?.number}</span></DialogTitle></DialogHeader>
          {detail && <div className="space-y-3 text-sm">
            <div className="grid grid-cols-2 gap-2">
              <p>Tanggal: <b>{fdate(detail.date)}</b></p>
              <p>{kind === "transfer" ? "Dari" : "Kas/Bank"}: <b>{detail.cash_account_name}</b>{kind === "transfer" && <> → <b>{amap[detail.to_account]}</b></>}</p>
              <p className="col-span-2">Keterangan: {detail.description || "-"}</p>
            </div>
            {detail.lines.length > 0 && <div className="rounded-md border border-slate-200">
              {detail.lines.map((l, i) => (
                <div key={i} className="flex justify-between border-b border-slate-100 px-3 py-1.5 last:border-0">
                  <span><span className="font-mono text-xs text-slate-400">{l.account_code}</span> {amap[l.account_code]} {l.memo && <i className="text-slate-400">— {l.memo}</i>}</span><Money value={l.amount} />
                </div>))}
            </div>}
            <p className="text-right">Total: <Money value={detail.total} className="font-bold" /></p>
            <div className="flex flex-wrap items-center gap-1">Bukti: {detail.attachments?.length ? detail.attachments.map((a) => <AttachmentLink key={a.id} a={a} testid={`cash-detail-attachment-${a.id}`} />) : <span className="text-red-600">belum ada lampiran</span>}</div>
            {can("cash") && <AddEvidence targetType="cash" targetId={detail.id} onSaved={(attachments) => { setDetail({ ...detail, attachments }); reload(); }} />}
          </div>}
        </DialogContent>
      </Dialog>
      <ReceiptScan open={scanning} onClose={() => setScanning(false)} onResult={fromScan} endpoint="/receipts/scan-expense" title="Scan Nota Biaya"
        desc="Unggah foto atau PDF nota/kwitansi biaya. AI mengisi akun beban, PPN dan nominal; periksa lalu simpan. File disimpan sebagai bukti transaksi." />
    </div>
  );
}
