import { useState } from "react";
import { Camera, Loader2, Paperclip, Sparkles, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";
import { Money } from "./common";
import { api, errMsg } from "../lib/api";

export async function openAttachment(id) {
  const w = window.open("", "_blank");
  try {
    const r = await api.get(`/attachments/${id}`, { responseType: "blob" });
    const url = URL.createObjectURL(r.data);
    if (w) w.location.href = url;
    else window.location.href = url;
  } catch (e) {
    if (w) w.close();
    toast.error(errMsg(e));
  }
}

export const AttachmentLink = ({ a, testid }) => (
  <button type="button" data-testid={testid} onClick={() => openAttachment(a.id)}
    className="inline-flex items-center gap-1 rounded-sm border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 hover:bg-amber-100">
    <Paperclip className="h-3 w-3" /> {a.filename}
  </button>
);

export function ExtractedInfo({ ex }) {
  if (!ex) return null;
  return (
    <div data-testid="receipt-extracted" className="rounded-md border border-amber-200 bg-amber-50/60 p-3 text-xs text-slate-700">
      <p className="mb-1 flex items-center gap-1 font-semibold text-amber-800"><Sparkles className="h-3.5 w-3.5" /> Hasil baca AI — periksa sebelum menyimpan</p>
      <div className="flex flex-wrap gap-x-6 gap-y-1">
        <span>Penjual: <b>{ex.vendor || "-"}</b></span><span>No. Nota: <b>{ex.number || "-"}</b></span>
        <span>Subtotal: <Money value={ex.subtotal} /></span><span>Pajak: <Money value={ex.tax} /></span>
        <span>Total: <b><Money value={ex.total} /></b></span>{ex.paid != null && <span>Status: <b>{ex.paid === false ? "Belum dibayar" : "Lunas"}</b></span>}
      </div>
      {ex.items?.length > 0 && <p className="mt-1 text-slate-500">Item: {ex.items.map((i) => i.name).join(", ")}</p>}
    </div>
  );
}

export function AttachmentUploader({ value, onChange }) {
  const [busy, setBusy] = useState(false);
  const upload = async (f) => {
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    setBusy(true);
    try {
      const { data } = await api.post("/attachments", fd);
      onChange([...value, data]);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="attachment-uploader">
      {value.map((a, i) => (
        <span key={a.id} className="inline-flex items-center gap-1">
          <AttachmentLink a={a} testid={`uploaded-attachment-${i}`} />
          <button type="button" data-testid={`remove-attachment-${i}`} onClick={() => onChange(value.filter((x) => x.id !== a.id))} className="text-slate-400 hover:text-red-600"><X className="h-3.5 w-3.5" /></button>
        </span>
      ))}
      <label className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-dashed border-slate-400 px-3 py-1.5 text-xs hover:bg-slate-50">
        {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Camera className="h-3.5 w-3.5" />} Lampirkan foto/PDF bukti
        <input data-testid="attachment-file-input" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" className="hidden" disabled={busy} onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
      </label>
    </div>
  );
}

export function ReceiptScan({ open, onClose, onResult, endpoint = "/receipts/scan", title = "Scan Nota ke Jurnal", desc = "Unggah foto atau PDF nota/kwitansi. AI akan membaca isinya dan menyiapkan jurnal untuk Anda periksa. File nota disimpan sebagai lampiran jurnal." }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const pick = (f) => {
    setFile(f || null);
    setPreview(f && f.type.startsWith("image/") ? URL.createObjectURL(f) : null);
  };
  const close = () => { pick(null); onClose(); };
  const scan = async () => {
    const fd = new FormData();
    fd.append("file", file);
    setBusy(true);
    try {
      const { data } = await api.post(endpoint, fd);
      toast.success("Nota terbaca. Periksa data sebelum disimpan.");
      pick(null);
      onResult(data);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && !busy && close()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader><DialogTitle className="font-heading">{title}</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-600">{desc}</p>
        <label className="flex cursor-pointer flex-col items-center justify-center rounded-md border-2 border-dashed border-slate-300 p-6 text-center hover:bg-slate-50">
          {preview ? <img src={preview} alt="Pratinjau nota" className="max-h-64 rounded-sm object-contain" />
            : <><Camera className="mb-2 h-8 w-8 text-slate-400" /><span className="text-sm text-slate-600">{file ? file.name : "Pilih foto / PDF nota (maks 10 MB)"}</span></>}
          <input data-testid="receipt-file-input" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" className="hidden" onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
        </label>
        <DialogFooter>
          <Button variant="outline" disabled={busy} onClick={close}>Batal</Button>
          <Button data-testid="receipt-scan-btn" disabled={!file || busy} className="bg-slate-900 hover:bg-slate-800" onClick={scan}>
            {busy ? <><Loader2 className="mr-1 h-4 w-4 animate-spin" /> Membaca nota...</> : <><Sparkles className="mr-1 h-4 w-4" /> Baca Nota</>}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
