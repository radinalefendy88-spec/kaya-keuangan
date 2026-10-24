import { useState } from "react";
import { useParams } from "react-router-dom";
import { Plus, ChevronRight, FileSpreadsheet, Camera } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, DeleteButton, Field, Money, Panel } from "../components/common";
import { AccountLines } from "../components/LineEditors";
import { JournalImport } from "../components/JournalImport";
import { ReceiptScan, AttachmentLink, ExtractedInfo } from "../components/ReceiptScan";
import { api } from "../lib/api";
import { useFetch, useList, submit, useOpenParam } from "../lib/hooks";
import { fdate, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

const TITLES = {
  general: ["Jurnal Umum", "Pencatatan transaksi umum di luar modul lain."],
  adjustment: ["Jurnal Penyesuaian", "Penyesuaian akhir periode (akrual, beban dibayar dimuka, dll)."],
  reclass: ["Reklasifikasi Akun", "Memindahkan saldo dari satu akun ke akun lain."],
};

function JournalDetail({ j }) {
  return (
    <div className="mt-2 rounded-sm border border-slate-100 bg-slate-50 p-2">
      {j.lines.map((l, i) => (
        <div key={i} className="grid grid-cols-[1fr_120px_120px] gap-2 py-0.5 text-xs">
          <span className={l.credit ? "pl-6" : ""}><span className="font-mono text-slate-400">{l.account_code}</span> {l.account_name} {l.memo && <i className="text-slate-400">— {l.memo}</i>}</span>
          <span className="text-right">{l.debit ? <Money value={l.debit} /> : ""}</span>
          <span className="text-right">{l.credit ? <Money value={l.credit} /> : ""}</span>
        </div>
      ))}
    </div>
  );
}

export default function Journals() {
  const { type } = useParams();
  const { can } = useAuth();
  const [all, setAll] = useState(false);
  const { data, loading, reload } = useFetch(all ? "/journals" : `/journals?type=${type}`);
  const accounts = useList("/master/accounts");
  const [open, setOpen] = useState(null);
  useOpenParam(data, (r) => {
    setOpen(r.id);
    setTimeout(() => document.querySelector(`[data-testid="journal-expand-${r.number}"]`)?.scrollIntoView({ block: "center" }), 300);
  });
  const [form, setForm] = useState(null);
  const [importing, setImporting] = useState(false);
  const [scanning, setScanning] = useState(false);
  const fromReceipt = (d) => {
    setScanning(false);
    const lines = d.lines.length ? d.lines : [{ account_code: "", memo: "", debit: "", credit: "" }, { account_code: "", memo: "", debit: "", credit: "" }];
    setForm({ date: d.date || today(), description: d.description, lines, attachment: d.attachment, extracted: d.extracted });
  };
  const [title, desc] = TITLES[type] || TITLES.general;

  const newForm = () => setForm({ date: today(), description: "", lines: [
    { account_code: "", memo: "", debit: "", credit: "" }, { account_code: "", memo: "", debit: "", credit: "" }] });
  const td = form ? form.lines.reduce((s, l) => s + Number(l.debit || 0), 0) : 0;
  const tc = form ? form.lines.reduce((s, l) => s + Number(l.credit || 0), 0) : 0;
  const save = async () => {
    const body = { date: form.date, description: form.description, lines: form.lines, type, attachment_ids: form.attachment ? [form.attachment.id] : [] };
    const ok = await submit(() => api.post("/journals", body), "Jurnal tersimpan");
    if (ok) { setForm(null); reload(); }
  };

  return (
    <div>
      <PageHeader title={title} subtitle="Buku Besar" actions={<>
        {type === "general" && <Button variant="outline" data-testid="toggle-all-journals" onClick={() => setAll(!all)}>{all ? "Hanya jurnal umum" : "Tampilkan semua jurnal"}</Button>}
        {can("gl") && <>
          <Button variant="outline" data-testid="import-journal-btn" onClick={() => setImporting(true)}><FileSpreadsheet className="mr-1 h-4 w-4" /> Impor Excel</Button>
          <Button variant="outline" data-testid="scan-receipt-btn" className="border-amber-400 text-amber-800 hover:bg-amber-50" onClick={() => setScanning(true)}><Camera className="mr-1 h-4 w-4" /> Scan Nota</Button>
        </>}
        {can("gl") && <Button data-testid="add-journal-btn" className="bg-slate-900 hover:bg-slate-800" onClick={newForm}><Plus className="mr-1 h-4 w-4" /> Buat Jurnal</Button>}
      </>} />
      <p className="-mt-3 mb-5 text-sm text-slate-500">{desc}</p>
      <DataTable testid="journals-table" loading={loading} rows={data} columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
        { key: "number", label: "No. Jurnal", className: "font-mono text-xs" },
        { key: "description", label: "Keterangan", render: (r) => (
          <div>
            <button className="flex items-center gap-1 text-left hover:text-amber-700" data-testid={`journal-expand-${r.number}`} onClick={() => setOpen(open === r.id ? null : r.id)}>
              <ChevronRight className={`h-3.5 w-3.5 transition-transform ${open === r.id ? "rotate-90" : ""}`} /> {r.description}
            </button>
            {open === r.id && <JournalDetail j={r} />}
            {r.attachments?.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{r.attachments.map((a) => <AttachmentLink key={a.id} a={a} testid={`attachment-${r.number}`} />)}</div>}
          </div>) },
        { key: "source_number", label: "Sumber", render: (r) => <span className="text-xs text-slate-500">{{ manual: "Manual", receipt: "Scan Nota", import: `Impor ${r.source_number || ""}` }[r.source_type] || r.source_number || "-"}</span> },
        { key: "total", label: "Total", align: "right", money: true },
        { key: "_a", label: "", render: (r) => can("gl") && ["general", "adjustment", "reclass"].includes(r.type) && (
          <DeleteButton testid={`delete-journal-${r.number}`} onConfirm={async () => { if (await submit(() => api.delete(`/journals/${r.id}`), "Jurnal dihapus")) reload(); }} />) },
      ]} />
      <Dialog open={!!form} onOpenChange={(o) => !o && setForm(null)}>
        <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-4xl">
          <DialogHeader><DialogTitle className="font-heading">Buat {title}</DialogTitle></DialogHeader>
          {form && <div className="space-y-4">
            <ExtractedInfo ex={form.extracted} />
            {form.attachment && <p className="text-xs text-slate-500">Lampiran: <AttachmentLink a={form.attachment} testid="form-attachment" /></p>}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-[180px_1fr]">
              <Field label="Tanggal"><Input data-testid="journal-date" type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></Field>
              <Field label="Keterangan *"><Input data-testid="journal-description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
            </div>
            <AccountLines testid="journal-lines" lines={form.lines} setLines={(lines) => setForm({ ...form, lines })} accounts={accounts} />
            <Panel className="flex flex-wrap items-center justify-end gap-6 bg-slate-50 px-4 py-3 text-sm">
              <span>Debit: <Money value={td} className="font-semibold" testid="journal-total-debit" /></span>
              <span>Kredit: <Money value={tc} className="font-semibold" testid="journal-total-credit" /></span>
              <span data-testid="journal-balance-status" className={Math.abs(td - tc) < 0.01 && td > 0 ? "font-semibold text-green-700" : "font-semibold text-red-600"}>
                {Math.abs(td - tc) < 0.01 && td > 0 ? "Seimbang" : "Belum seimbang"}
              </span>
            </Panel>
          </div>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setForm(null)}>Batal</Button>
            <Button data-testid="journal-save-btn" disabled={!(Math.abs(td - tc) < 0.01 && td > 0)} className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan Jurnal</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <JournalImport open={importing} type={type} onClose={() => setImporting(false)} onDone={() => { setImporting(false); reload(); }} />
      <ReceiptScan open={scanning} onClose={() => setScanning(false)} onResult={fromReceipt} />
    </div>
  );
}
