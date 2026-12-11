import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Paperclip, CheckCircle2 } from "lucide-react";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";
import { DataTable, Money, Panel } from "./common";
import { AttachmentUploader } from "./ReceiptScan";
import { api } from "../lib/api";
import { useFetch, submit } from "../lib/hooks";
import { fdate } from "../lib/format";
import { useAuth } from "../context/AuthContext";

const canAttach = (can, r) => (r.target_type === "cash" ? can("cash") : can(r.link.includes("sales") ? "sales" : "purchase"));

export function AddEvidence({ targetType, targetId, onSaved }) {
  const [atts, setAtts] = useState([]);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    const r = await submit(() => api.post("/attachments/link", { target_type: targetType, target_id: targetId, attachment_ids: atts.map((a) => a.id) }), "Bukti tersimpan");
    setBusy(false);
    if (r) { setAtts([]); onSaved(r.attachments); }
  };
  return (
    <div className="space-y-2 rounded-md border border-dashed border-slate-300 p-3 print:hidden" data-testid="add-evidence">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Tambah Bukti</p>
      <AttachmentUploader value={atts} onChange={setAtts} />
      {atts.length > 0 && <Button size="sm" data-testid="add-evidence-save-btn" disabled={busy} className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan Bukti</Button>}
    </div>
  );
}

export function MissingEvidence({ month, onChanged }) {
  const { can } = useAuth();
  const { data, loading, reload } = useFetch(`/attachment-gallery/missing?month=${month}`);
  const [target, setTarget] = useState(null);
  const [atts, setAtts] = useState([]);
  const rows = data || [];
  const save = async () => {
    const ok = await submit(() => api.post("/attachments/link", { target_type: target.target_type, target_id: target.id, attachment_ids: atts.map((a) => a.id) }), `Bukti ${target.number} tersimpan`);
    if (ok) { setTarget(null); setAtts([]); reload(); onChanged(); }
  };
  return (
    <Panel className={`mb-6 p-4 ${rows.length ? "border-amber-300" : "border-green-300"}`} data-testid="missing-evidence">
      <div className="mb-3 flex items-center gap-2">
        {rows.length ? <AlertTriangle className="h-4 w-4 text-amber-600" /> : <CheckCircle2 className="h-4 w-4 text-green-600" />}
        <h3 className="font-heading text-base font-semibold">Cek Kelengkapan Bukti</h3>
        <span data-testid="missing-count" className={`rounded-sm px-2 py-0.5 text-xs font-semibold ${rows.length ? "bg-amber-100 text-amber-800" : "bg-green-100 text-green-800"}`}>
          {loading ? "..." : rows.length ? `${rows.length} transaksi belum ada bukti` : "Semua transaksi sudah ada bukti / tidak ada transaksi"}
        </span>
      </div>
      <p className="mb-3 text-xs text-slate-500">Transaksi kas (penerimaan & pembayaran) serta faktur penjualan & pemasok bulan ini yang belum memiliki lampiran. Lengkapi sebelum tutup buku.</p>
      {rows.length > 0 && <DataTable testid="missing-table" rows={rows} columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
        { key: "source", label: "Jenis", className: "font-medium" },
        { key: "number", label: "Nomor", render: (r, i) => <Link data-testid={`missing-link-${i}`} to={`${r.link}?open=${r.id}`} className="font-mono text-xs hover:text-amber-700 hover:underline">{r.number}</Link> },
        { key: "description", label: "Keterangan" },
        { key: "amount", label: "Nilai", align: "right", money: true },
        { key: "_a", label: "", align: "right", render: (r, i) => canAttach(can, r) && (
          <Button size="sm" variant="outline" data-testid={`missing-attach-btn-${i}`} onClick={() => { setAtts([]); setTarget(r); }}><Paperclip className="mr-1 h-3.5 w-3.5" /> Lampirkan</Button>) },
      ]} />}
      <Dialog open={!!target} onOpenChange={(o) => !o && setTarget(null)}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader><DialogTitle className="font-heading">Lampirkan Bukti · <span className="font-mono">{target?.number}</span></DialogTitle></DialogHeader>
          {target && <p className="text-sm text-slate-600">{target.source} · {fdate(target.date)} · {target.description} · <Money value={target.amount} /></p>}
          <AttachmentUploader value={atts} onChange={setAtts} />
          <DialogFooter>
            <Button variant="outline" onClick={() => setTarget(null)}>Batal</Button>
            <Button data-testid="missing-save-btn" disabled={!atts.length} className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan Bukti</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  );
}
