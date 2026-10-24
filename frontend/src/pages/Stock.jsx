import { useState } from "react";
import { History } from "lucide-react";
import { Button } from "../components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, Money, Stat } from "../components/common";
import { useFetch } from "../lib/hooks";
import { fdate, num } from "../lib/format";

export function StockTable({ d, onCard }) {
  return (
    <DataTable testid="stock-table" rows={d.rows} rowKey="item_id" columns={[
      { key: "code", label: "Kode", className: "font-mono text-xs" },
      { key: "name", label: "Barang", className: "font-medium" },
      ...d.warehouses.map((w) => ({ key: w.id, label: w.name, align: "right", render: (r) => num(r.per_warehouse[w.id]) })),
      { key: "qty", label: "Total", align: "right", render: (r) => <b>{num(r.qty)} {r.unit}</b> },
      { key: "cost", label: "HPP Rata-rata", align: "right", money: true },
      { key: "value", label: "Nilai", align: "right", money: true },
      ...(onCard ? [{ key: "_c", label: "", render: (r, i) => <Button variant="ghost" size="sm" data-testid={`stock-card-btn-${i}`} onClick={() => onCard(r)}><History className="mr-1 h-4 w-4" /> Kartu</Button> }] : []),
    ]} />
  );
}

export default function Stock() {
  const { data } = useFetch("/inventory/stock");
  const [item, setItem] = useState(null);
  const { data: card } = useFetch(item ? `/inventory/card?item_id=${item.item_id}` : null);
  const d = data || { rows: [], warehouses: [], total_value: 0 };
  return (
    <div>
      <PageHeader title="Stok & Kartu Stok" subtitle="Persediaan" />
      <div className="mb-4 max-w-xs"><Stat label="Total Nilai Persediaan" value={d.total_value} testid="stock-total-value" /></div>
      <StockTable d={d} onCard={setItem} />
      <Dialog open={!!item} onOpenChange={(o) => !o && setItem(null)}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
          <DialogHeader><DialogTitle className="font-heading">Kartu Stok · {item?.name}</DialogTitle></DialogHeader>
          <DataTable testid="stock-card-table" rows={card?.rows} columns={[
            { key: "date", label: "Tanggal", render: (r) => fdate(r.date) },
            { key: "ref_number", label: "Referensi", className: "font-mono text-xs" },
            { key: "warehouse", label: "Gudang" },
            { key: "in", label: "Masuk", align: "right", render: (r) => r.in ? num(r.in) : "" },
            { key: "out", label: "Keluar", align: "right", render: (r) => r.out ? num(r.out) : "" },
            { key: "balance", label: "Saldo", align: "right", render: (r) => <b>{num(r.balance)}</b> },
            { key: "cost", label: "Harga", align: "right", render: (r) => <Money value={r.cost} /> },
          ]} />
        </DialogContent>
      </Dialog>
    </div>
  );
}
