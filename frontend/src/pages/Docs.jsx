import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Plus, Eye, Printer, Camera, Paperclip } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, DeleteButton, Field, Money, Pick, StatusBadge, Panel } from "../components/common";
import { ItemLines } from "../components/LineEditors";
import { ReceiptScan, AttachmentLink, ExtractedInfo, AttachmentUploader } from "../components/ReceiptScan";
import { AddEvidence } from "../components/MissingEvidence";
import { api } from "../lib/api";
import { useFetch, useList, submit, useOpenParam } from "../lib/hooks";
import { fdate, num, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

export const DOCS = {
  sales_quote: { title: "Penawaran Harga", refs: [] },
  sales_order: { title: "Pesanan Penjualan", refs: ["sales_quote"] },
  sales_delivery: { title: "Pengiriman", refs: ["sales_order"], wh: true, hint: "Mengurangi stok barang & mencatat HPP." },
  sales_invoice: { title: "Faktur Penjualan", refs: ["sales_order", "sales_delivery"], wh: true, invoice: true, hint: "Mencatat piutang, pendapatan & PPN Keluaran." },
  sales_return: { title: "Retur Penjualan", ret: true, wh: true, hint: "Mengurangi piutang faktur & mengembalikan stok." },
  purchase_order: { title: "Pesanan Pembelian", refs: [] },
  purchase_receipt: { title: "Penerimaan Barang", refs: ["purchase_order"], wh: true, hint: "Menambah stok & mencatat barang diterima belum ditagih." },
  purchase_invoice: { title: "Faktur Pemasok", refs: ["purchase_order", "purchase_receipt"], wh: true, invoice: true, scan: true, hint: "Mencatat utang usaha & PPN Masukan. Gunakan Scan Nota untuk mengisi faktur otomatis dari foto." },
  purchase_return: { title: "Retur Pembelian", ret: true, wh: true, hint: "Mengurangi utang faktur & stok barang." },
};

function RefPicker({ cfg, side, partner, onPick, value }) {
  const [opts, setOpts] = useState([]);
  useEffect(() => {
    if (!partner) { setOpts([]); return; }
    const types = cfg.ret ? [`${side}_invoice`] : cfg.refs;
    Promise.all(types.map((t) => api.get(`/docs/${t}?partner_id=${partner}`))).then((rs) => {
      const all = rs.flatMap((r) => r.data);
      setOpts(all.filter((d) => (cfg.ret ? d.balance > 0 : ["Terbuka", "Selesai"].includes(d.status))));
    });
  }, [partner, cfg, side]);
  return (
    <Pick testid={cfg.ret ? "doc-invoice" : "doc-ref"} value={value} placeholder={opts.length ? "Pilih dokumen..." : "Tidak ada dokumen"}
      options={opts.map((d) => ({ value: d.id, label: `${d.number} · ${fdate(d.date)}` }))}
      onChange={(v) => onPick(opts.find((d) => d.id === v))} />
  );
}

export function DocPrint({ doc, title, company }) {
  return (
    <div className="print-area space-y-5 text-sm" data-testid="doc-print">
      <div className="flex items-start justify-between border-b-2 border-slate-900 pb-3">
        <div><p className="font-heading text-lg font-bold">{company?.name}</p><p className="text-xs text-slate-500">{company?.address} {company?.city} · {company?.phone}</p><p className="text-xs text-slate-500">NPWP: {company?.npwp}</p></div>
        <div className="text-right"><p className="font-heading text-xl font-bold uppercase tracking-wide">{title}</p><p className="font-mono">{doc.number}</p></div>
      </div>
      <div className="grid grid-cols-2 gap-4 text-xs">
        <div><p className="text-slate-500">Kepada</p><p className="text-sm font-semibold">{doc.partner_name}</p></div>
        <div className="text-right">
          <p>Tanggal: <b>{fdate(doc.date)}</b></p>
          {doc.doctype?.endsWith("invoice") && <p>Jatuh tempo: <b>{fdate(doc.due_date)}</b></p>}
          {doc.ref_number && <p>Referensi: {doc.ref_number}</p>}{doc.invoice_number && <p>Faktur: {doc.invoice_number}</p>}
        </div>
      </div>
      <table className="w-full text-xs">
        <thead><tr className="border-b border-slate-300 text-left"><th className="py-1">Kode</th><th>Uraian</th><th className="text-right">Qty</th><th className="text-right">Harga</th><th className="text-right">Disk</th><th className="text-right">Jumlah</th></tr></thead>
        <tbody>{doc.lines.map((l, i) => (
          <tr key={i} className="border-b border-slate-100"><td className="py-1 font-mono">{l.item_code}</td><td>{l.item_name}</td><td className="text-right">{num(l.qty)} {l.unit}</td>
            <td className="text-right"><Money value={l.price} /></td><td className="text-right">{l.discount_pct}%</td><td className="text-right"><Money value={l.amount} /></td></tr>))}
        </tbody>
      </table>
      <div className="ml-auto w-64 space-y-1 text-xs">
        <div className="flex justify-between"><span>Subtotal</span><Money value={doc.subtotal} /></div>
        <div className="flex justify-between"><span>PPN {doc.tax_rate}%</span><Money value={doc.tax} /></div>
        <div className="flex justify-between border-t border-slate-900 pt-1 text-sm font-bold"><span>Total</span><Money value={doc.total} /></div>
        {doc.doctype?.endsWith("invoice") && <div className="flex justify-between text-slate-500"><span>Sisa tagihan</span><Money value={doc.balance} /></div>}
      </div>
      {doc.notes && <p className="text-xs text-slate-500">Catatan: {doc.notes}</p>}
      {doc.attachments?.length > 0 && <div className="flex flex-wrap gap-1 print:hidden">{doc.attachments.map((a) => <AttachmentLink key={a.id} a={a} testid={`doc-attachment-${a.id}`} />)}</div>}
    </div>
  );
}

function DocForm({ doctype, cfg, side, onClose, onSaved }) {
  const partners = useList(side === "sales" ? "/master/customers" : "/master/suppliers");
  const items = useList("/master/items");
  const taxes = useList("/master/taxes");
  const whs = useList("/master/warehouses");
  const [f, setF] = useState({ date: today(), partner_id: "", warehouse_id: "", ref_id: "", invoice_id: "", tax_rate: "", notes: "", due_date: "",
    lines: [{ item_id: "", qty: 1, price: 0, discount_pct: 0 }] });
  const [atts, setAtts] = useState([]);
  const [scan, setScan] = useState(null);
  const [scanning, setScanning] = useState(false);
  const fromScan = (d) => {
    setScanning(false);
    setScan(d);
    setAtts([...atts, d.attachment]);
    setF((x) => ({ ...x, partner_id: d.partner_id || x.partner_id, date: d.date || x.date, due_date: d.due_date || x.due_date,
      tax_rate: String(d.tax_rate ?? x.tax_rate), notes: d.notes || x.notes,
      lines: d.lines.length ? d.lines.map(({ item_id, qty, price, discount_pct }) => ({ item_id, qty, price, discount_pct })) : x.lines }));
  };
  useEffect(() => {
    const d = taxes.find((t) => t.is_default);
    if (d && f.tax_rate === "") setF((x) => ({ ...x, tax_rate: String(d.rate) }));
  }, [taxes, f.tax_rate]);
  const sub = f.lines.reduce((s, l) => s + Number(l.qty || 0) * Number(l.price || 0) * (1 - Number(l.discount_pct || 0) / 100), 0);
  const tax = Math.round(sub * Number(f.tax_rate || 0)) / 100;
  const fromRef = (d) => d && setF({ ...f, [cfg.ret ? "invoice_id" : "ref_id"]: d.id, tax_rate: String(d.tax_rate), warehouse_id: d.warehouse_id || f.warehouse_id,
    lines: d.lines.map((l) => ({ item_id: l.item_id, qty: l.qty, price: l.price, discount_pct: l.discount_pct })) });
  const taxOpts = useMemo(() => {
    const o = taxes.map((t) => ({ value: String(t.rate), label: t.name }));
    return f.tax_rate !== "" && !o.some((x) => x.value === f.tax_rate) ? [...o, { value: f.tax_rate, label: `Pajak ${f.tax_rate}%` }] : o;
  }, [taxes, f.tax_rate]);
  const save = async () => {
    const body = { ...f, attachment_ids: atts.map((a) => a.id), tax_rate: Number(f.tax_rate || 0), lines: f.lines.map((l) => ({ ...l, qty: Number(l.qty), price: Number(l.price), discount_pct: Number(l.discount_pct || 0) })) };
    if (await submit(() => api.post(`/docs/${doctype}`, body), `${cfg.title} tersimpan`)) onSaved();
  };
  return (
    <>
      <div className="space-y-4">
        {cfg.scan && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50/50 p-3">
            <p className="text-sm text-slate-600">Punya foto/PDF faktur dari pemasok? Biarkan AI mengisi form ini.</p>
            <Button type="button" variant="outline" data-testid="scan-purchase-btn" className="border-amber-400 text-amber-800 hover:bg-amber-50" onClick={() => setScanning(true)}><Camera className="mr-1 h-4 w-4" /> Scan Nota Pemasok</Button>
          </div>
        )}
        {scan && <ExtractedInfo ex={scan.extracted} />}
        {scan && !f.partner_id && <p data-testid="scan-supplier-warning" className="text-xs font-semibold text-red-600">Pemasok "{scan.extracted?.vendor || "-"}" belum ada di data master — pilih pemasok atau tambahkan di menu Pemasok.</p>}
        {scan && f.lines.some((l, i) => !l.item_id && scan.lines[i]) && <p data-testid="scan-item-warning" className="text-xs font-semibold text-red-600">Barang/jasa belum dikenali: {f.lines.map((l, i) => (!l.item_id && scan.lines[i] ? `baris ${i + 1} "${scan.lines[i].name}"` : null)).filter(Boolean).join(", ")} — pilih barang/jasa di baris tersebut.</p>}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label={side === "sales" ? "Pelanggan *" : "Pemasok *"}>
            <Pick testid="doc-partner" value={f.partner_id} options={partners.map((p) => ({ value: p.id, label: p.name }))} onChange={(v) => setF({ ...f, partner_id: v, ref_id: "", invoice_id: "" })} />
          </Field>
          <Field label="Tanggal"><Input data-testid="doc-date" type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
          {cfg.invoice && <Field label="Jatuh Tempo (opsional)"><Input data-testid="doc-due-date" type="date" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></Field>}
          {(cfg.refs?.length > 0 || cfg.ret) && (
            <Field label={cfg.ret ? "Faktur yang diretur *" : "Salin dari dokumen (opsional)"}>
              <RefPicker cfg={cfg} side={side} partner={f.partner_id} value={cfg.ret ? f.invoice_id : f.ref_id} onPick={fromRef} />
            </Field>)}
          {cfg.wh && <Field label="Gudang"><Pick testid="doc-warehouse" value={f.warehouse_id} options={whs.map((w) => ({ value: w.id, label: w.name }))} onChange={(v) => setF({ ...f, warehouse_id: v })} /></Field>}
          <Field label="Pajak"><Pick testid="doc-tax" value={f.tax_rate} options={taxOpts} onChange={(v) => setF({ ...f, tax_rate: v })} /></Field>
        </div>
        <ItemLines testid="doc-lines" lines={f.lines} setLines={(lines) => setF({ ...f, lines })} items={items} priceKey={side === "sales" ? "price" : "cost"} />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_280px]">
          <Field label="Catatan"><Textarea data-testid="doc-notes" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
          <Panel className="space-y-1.5 bg-slate-50 p-4 text-sm">
            <div className="flex justify-between"><span>Subtotal</span><Money value={sub} testid="doc-subtotal" /></div>
            <div className="flex justify-between"><span>Pajak {f.tax_rate || 0}%</span><Money value={tax} testid="doc-tax-amount" /></div>
            <div className="flex justify-between border-t border-slate-300 pt-1.5 font-bold"><span>Total</span><Money value={sub + tax} testid="doc-total" /></div>
          </Panel>
        </div>
        <Field label="Lampiran Bukti"><AttachmentUploader value={atts} onChange={setAtts} /></Field>
      </div>
      {cfg.scan && <ReceiptScan open={scanning} onClose={() => setScanning(false)} onResult={fromScan} endpoint="/receipts/scan-purchase" title="Scan Nota Pemasok"
        desc="Unggah foto atau PDF faktur pemasok. AI mengisi pemasok, tanggal, barang/jasa, harga dan PPN. Periksa lalu simpan; file disimpan sebagai lampiran faktur." />}
      <DialogFooter className="mt-4">
        <Button variant="outline" onClick={onClose}>Batal</Button>
        <Button data-testid="doc-save-btn" className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan</Button>
      </DialogFooter>
    </>
  );
}

export default function Docs() {
  const { doctype } = useParams();
  const cfg = DOCS[doctype];
  const side = doctype.split("_")[0];
  const { can } = useAuth();
  const { data, loading, reload } = useFetch(`/docs/${doctype}`);
  const { data: company } = useFetch("/company");
  const [creating, setCreating] = useState(false);
  const [view, setView] = useState(null);
  useOpenParam(data, setView);
  if (!cfg) return <p>Halaman tidak ditemukan</p>;
  return (
    <div>
      <PageHeader title={cfg.title} subtitle={side === "sales" ? "Penjualan" : "Pembelian"} actions={can(side) && (
        <Button data-testid="add-doc-btn" className="bg-slate-900 hover:bg-slate-800" onClick={() => setCreating(true)}><Plus className="mr-1 h-4 w-4" /> Buat {cfg.title}</Button>)} />
      {cfg.hint && <p className="-mt-3 mb-5 text-sm text-slate-500">{cfg.hint}</p>}
      <DataTable testid="docs-table" loading={loading} rows={data} columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
        { key: "number", label: "Nomor", render: (r) => <span className="inline-flex items-center gap-1 font-mono text-xs">{r.number}{r.attachments?.length > 0 && <Paperclip data-testid={`doc-has-attachment-${r.number}`} className="h-3 w-3 text-amber-600" />}</span> },
        { key: "partner_name", label: side === "sales" ? "Pelanggan" : "Pemasok", className: "font-medium" },
        { key: "ref", label: "Referensi", render: (r) => <span className="text-xs text-slate-500">{r.ref_number || r.invoice_number || "-"}</span> },
        ...(cfg.invoice ? [{ key: "due_date", label: "Jatuh Tempo", render: (r) => fdate(r.due_date) }] : []),
        { key: "total", label: "Total", align: "right", money: true },
        ...(cfg.invoice ? [{ key: "balance", label: "Sisa", align: "right", money: true }] : []),
        { key: "status", label: "Status", render: (r, i) => <StatusBadge status={r.status} testid={`doc-status-${i}`} /> },
        { key: "_a", label: "", align: "right", render: (r, i) => (
          <div className="flex justify-end gap-1">
            <Button variant="ghost" size="icon" className="h-8 w-8" data-testid={`view-doc-${i}`} onClick={() => setView(r)}><Eye className="h-4 w-4" /></Button>
            {can(side) && <DeleteButton testid={`delete-doc-${i}`} onConfirm={async () => { if (await submit(() => api.delete(`/docs/${doctype}/${r.id}`), "Dokumen dihapus")) reload(); }} />}
          </div>) },
      ]} />
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-5xl">
          <DialogHeader><DialogTitle className="font-heading">Buat {cfg.title}</DialogTitle></DialogHeader>
          {creating && <DocForm doctype={doctype} cfg={cfg} side={side} onClose={() => setCreating(false)} onSaved={() => { setCreating(false); reload(); }} />}
        </DialogContent>
      </Dialog>
      <Dialog open={!!view} onOpenChange={(o) => !o && setView(null)}>
        <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-3xl">
          <DialogHeader className="sr-only"><DialogTitle>{cfg.title} {view?.number}</DialogTitle></DialogHeader>
          {view && <DocPrint doc={view} title={cfg.title} company={company} />}
          {view && can(side) && <AddEvidence targetType="doc" targetId={view.id} onSaved={(attachments) => { setView({ ...view, attachments }); reload(); }} />}
          <DialogFooter className="print:hidden"><Button data-testid="print-doc-btn" variant="outline" onClick={() => window.print()}><Printer className="mr-1 h-4 w-4" /> Cetak</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
