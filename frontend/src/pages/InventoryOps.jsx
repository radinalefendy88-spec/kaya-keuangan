import { useState } from "react";
import { Plus } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, Field, Money, Pick } from "../components/common";
import { ItemLines } from "../components/LineEditors";
import { api } from "../lib/api";
import { useFetch, useList, submit } from "../lib/hooks";
import { fdate, num, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

export default function InventoryOps({ mode }) {
  const adj = mode === "adjustments";
  const { can } = useAuth();
  const { data, loading, reload } = useFetch(`/inventory/${mode}`);
  const whs = useList("/master/warehouses");
  const items = useList("/master/items").filter((i) => i.type === "barang");
  const wname = Object.fromEntries(whs.map((w) => [w.id, w.name]));
  const whOpts = whs.map((w) => ({ value: w.id, label: w.name }));
  const [f, setF] = useState(null);
  const blank = { date: today(), warehouse_id: "", from_warehouse: "", to_warehouse: "", reason: "", notes: "", lines: [{ item_id: "", qty: adj ? "" : 1 }] };
  const save = async () => {
    const body = { ...f, lines: f.lines.map((l) => ({ item_id: l.item_id, qty: Number(l.qty || 0) })) };
    if (await submit(() => api.post(`/inventory/${mode}`, body), "Tersimpan")) { setF(null); reload(); }
  };
  const title = adj ? "Penyesuaian Persediaan" : "Perpindahan Barang";
  return (
    <div>
      <PageHeader title={title} subtitle="Persediaan" actions={can("inventory") && (
        <Button data-testid="add-invop-btn" className="bg-slate-900 hover:bg-slate-800" onClick={() => setF(blank)}><Plus className="mr-1 h-4 w-4" /> Buat Baru</Button>)} />
      <p className="-mt-3 mb-5 text-sm text-slate-500">{adj ? "Koreksi stok hasil stock opname. Qty positif = tambah, negatif = kurang. Selisih nilai dijurnal ke akun Selisih Persediaan." : "Memindahkan stok antar gudang tanpa mempengaruhi nilai persediaan."}</p>
      <DataTable testid="invop-table" loading={loading} rows={data} columns={[
        { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
        { key: "number", label: "Nomor", className: "font-mono text-xs" },
        ...(adj ? [{ key: "warehouse_id", label: "Gudang", render: (r) => wname[r.warehouse_id] }, { key: "reason", label: "Alasan" }]
          : [{ key: "from", label: "Dari", render: (r) => wname[r.from_warehouse] }, { key: "to", label: "Ke", render: (r) => wname[r.to_warehouse] }]),
        { key: "lines", label: "Barang", render: (r) => r.lines.map((l) => `${l.item_name} (${num(l.qty)})`).join(", ") },
        ...(adj ? [{ key: "value", label: "Nilai", align: "right", money: true }] : []),
      ]} />
      <Dialog open={!!f} onOpenChange={(o) => !o && setF(null)}>
        <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-3xl">
          <DialogHeader><DialogTitle className="font-heading">{title}</DialogTitle></DialogHeader>
          {f && <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <Field label="Tanggal"><Input data-testid="invop-date" type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
              {adj ? <>
                <Field label="Gudang"><Pick testid="invop-warehouse" value={f.warehouse_id} options={whOpts} onChange={(v) => setF({ ...f, warehouse_id: v })} /></Field>
                <Field label="Alasan"><Input data-testid="invop-reason" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field>
              </> : <>
                <Field label="Dari Gudang"><Pick testid="invop-from" value={f.from_warehouse} options={whOpts} onChange={(v) => setF({ ...f, from_warehouse: v })} /></Field>
                <Field label="Ke Gudang"><Pick testid="invop-to" value={f.to_warehouse} options={whOpts} onChange={(v) => setF({ ...f, to_warehouse: v })} /></Field>
              </>}
            </div>
            <ItemLines testid="invop-lines" lines={f.lines} setLines={(lines) => setF({ ...f, lines })} items={items} withPrice={false} signed={adj} qtyLabel={adj ? "Selisih Qty (+/-)" : "Qty"} />
            {adj && <p className="text-right text-sm">Estimasi nilai: <Money value={f.lines.reduce((s, l) => s + Number(l.qty || 0) * (items.find((i) => i.id === l.item_id)?.cost || 0), 0)} className="font-bold" /></p>}
          </div>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setF(null)}>Batal</Button>
            <Button data-testid="invop-save-btn" className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
