import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { FileText, Download, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { PageHeader, Panel, Field, Money } from "../components/common";
import { openAttachment } from "../components/ReceiptScan";
import { downloadBlob } from "../components/JournalImport";
import { MissingEvidence } from "../components/MissingEvidence";
import { api, errMsg } from "../lib/api";
import { useFetch } from "../lib/hooks";
import { fdate, today } from "../lib/format";

const monthName = (p, opt = "long") => new Date(`${p}-01T00:00:00`).toLocaleDateString("id-ID", { month: opt, year: "numeric" });

function Thumb({ a }) {
  const [src, setSrc] = useState(null);
  useEffect(() => {
    if (!a.content_type.startsWith("image/")) return undefined;
    let url;
    api.get(`/attachments/${a.id}`, { responseType: "blob" }).then((r) => { url = URL.createObjectURL(r.data); setSrc(url); }).catch(() => {});
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [a.id, a.content_type]);
  return (
    <div className="flex h-40 items-center justify-center overflow-hidden bg-slate-100">
      {src ? <img src={src} alt={a.filename} className="h-full w-full object-contain" />
        : a.content_type === "application/pdf" ? <FileText className="h-10 w-10 text-red-500" /> : <Loader2 className="h-5 w-5 animate-spin text-slate-300" />}
    </div>
  );
}

export default function Gallery() {
  const [params] = useSearchParams();
  const [month, setMonth] = useState(/^\d{4}-\d{2}$/.test(params.get("month") || "") ? params.get("month") : today().slice(0, 7));
  const [busy, setBusy] = useState(false);
  const { data, loading, reload } = useFetch(`/attachment-gallery?year=${month.slice(0, 4)}&month=${month}`);
  const d = data || { items: [], months: [] };
  const zip = async () => {
    setBusy(true);
    try {
      await downloadBlob(`/attachment-gallery/zip?month=${month}`, `Bukti_Transaksi_${month}.zip`);
      toast.success("File ZIP bukti diunduh");
    } catch (e) {
      toast.error(e?.response?.status === 404 ? "Tidak ada lampiran pada periode ini" : errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div>
      <PageHeader title="Galeri Bukti Transaksi" subtitle="Laporan" actions={
        <Button data-testid="gallery-zip-btn" disabled={busy || !d.items.length} className="bg-slate-900 hover:bg-slate-800" onClick={zip}>
          {busy ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Download className="mr-1 h-4 w-4" />} Unduh Semua (ZIP)
        </Button>} />
      <p className="-mt-3 mb-5 text-sm text-slate-500">Semua foto/PDF bukti dari jurnal, kas & bank, penjualan dan pembelian, dikelompokkan per bulan transaksi. ZIP berisi semua file beserta daftar_bukti.csv untuk auditor.</p>
      <Panel className="mb-5 flex flex-wrap items-end gap-4 p-4">
        <Field label="Bulan"><Input data-testid="gallery-month" type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} className="w-48" /></Field>
        <div className="flex flex-wrap gap-1.5">
          {d.months.map((m) => (
            <button key={m.period} data-testid={`gallery-month-${m.period}`} onClick={() => setMonth(m.period)}
              className={`rounded-sm border px-2.5 py-1 text-xs capitalize transition-colors ${m.period === month ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white hover:bg-slate-50"}`}>
              {monthName(m.period, "short")} <b className={m.count ? "text-amber-500" : "text-slate-300"}>{m.count}</b>
            </button>
          ))}
        </div>
      </Panel>
      <MissingEvidence key={month} month={month} onChanged={reload} />
      <p data-testid="gallery-count" className="mb-3 text-sm font-semibold"><span className="capitalize">{monthName(month)}</span> · {d.items.length} bukti</p>
      {loading ? <p className="py-10 text-center text-sm text-slate-400">Memuat...</p> : !d.items.length ? (
        <Panel className="py-14 text-center text-sm text-slate-400" data-testid="gallery-empty">Belum ada bukti pada bulan ini</Panel>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {d.items.map((a, i) => (
            <Panel key={a.id} className="overflow-hidden transition-shadow hover:shadow-md" data-testid={`gallery-item-${i}`}>
              <button className="block w-full" onClick={() => openAttachment(a.id)} data-testid={`gallery-open-${i}`}><Thumb a={a} /></button>
              <div className="space-y-1 p-3 text-xs">
                <div className="flex items-center justify-between"><span className="font-semibold text-amber-700">{a.source}</span><span className="text-slate-500">{fdate(a.date)}</span></div>
                <Link to={`${a.link}?open=${a.journal_id}`} data-testid={`gallery-link-${i}`} className="block font-mono text-slate-900 hover:underline">{a.number}</Link>
                <p className="line-clamp-2 text-slate-600">{a.description}</p>
                <div className="flex items-center justify-between pt-1"><span className="truncate text-slate-400">{a.filename}</span>{a.amount ? <Money value={a.amount} className="font-semibold" /> : null}</div>
              </div>
            </Panel>
          ))}
        </div>
      )}
    </div>
  );
}
