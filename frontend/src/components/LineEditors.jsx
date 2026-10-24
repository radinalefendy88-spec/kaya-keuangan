import { Plus, X } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Pick, Money } from "./common";
import { accOpts } from "../lib/format";

const th = "px-2 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-500";

export function ItemLines({ lines, setLines, items, priceKey = "price", testid = "lines", qtyLabel = "Qty", signed = false, withPrice = true }) {
  const upd = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const opts = items.map((it) => ({ value: it.id, label: `${it.code} · ${it.name}` }));
  return (
    <div className="overflow-x-auto rounded-md border border-slate-200">
      <table className="w-full min-w-[640px] text-sm">
        <thead className="bg-slate-50"><tr>
          <th className={th}>Barang / Jasa</th><th className={`${th} w-24`}>{qtyLabel}</th>
          {withPrice && <><th className={`${th} w-36`}>Harga</th><th className={`${th} w-20`}>Disk %</th><th className={`${th} w-36 text-right`}>Jumlah</th></>}
          <th className="w-10" />
        </tr></thead>
        <tbody>
          {lines.map((l, i) => {
            const amt = Number(l.qty || 0) * Number(l.price || 0) * (1 - Number(l.discount_pct || 0) / 100);
            return (
              <tr key={i} className="border-t border-slate-100">
                <td className="p-1.5"><Pick testid={`${testid}-item-${i}`} value={l.item_id} options={opts}
                  onChange={(v) => { const it = items.find((x) => x.id === v); upd(i, { item_id: v, price: it?.[priceKey] || 0 }); }} /></td>
                <td className="p-1.5"><Input data-testid={`${testid}-qty-${i}`} type="number" min={signed ? undefined : 0} value={l.qty} onChange={(e) => upd(i, { qty: e.target.value })} /></td>
                {withPrice && <>
                  <td className="p-1.5"><Input data-testid={`${testid}-price-${i}`} type="number" min={0} value={l.price} onChange={(e) => upd(i, { price: e.target.value })} /></td>
                  <td className="p-1.5"><Input data-testid={`${testid}-disc-${i}`} type="number" min={0} max={100} value={l.discount_pct} onChange={(e) => upd(i, { discount_pct: e.target.value })} /></td>
                  <td className="p-1.5 text-right"><Money value={amt} /></td>
                </>}
                <td className="p-1.5"><Button type="button" variant="ghost" size="icon" data-testid={`${testid}-remove-${i}`} onClick={() => setLines(lines.filter((_, j) => j !== i))}><X className="h-4 w-4" /></Button></td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="border-t border-slate-100 p-2">
        <Button type="button" variant="ghost" size="sm" data-testid={`${testid}-add`} onClick={() => setLines([...lines, { item_id: "", qty: 1, price: 0, discount_pct: 0 }])}>
          <Plus className="mr-1 h-4 w-4" /> Tambah Baris
        </Button>
      </div>
    </div>
  );
}

export function AccountLines({ lines, setLines, accounts, mode = "journal", testid = "acc-lines", filter }) {
  const upd = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const opts = accOpts(accounts, filter);
  const blank = mode === "journal" ? { account_code: "", memo: "", debit: "", credit: "" } : { account_code: "", memo: "", amount: "" };
  return (
    <div className="overflow-x-auto rounded-md border border-slate-200">
      <table className="w-full min-w-[640px] text-sm">
        <thead className="bg-slate-50"><tr>
          <th className={th}>Akun</th><th className={th}>Keterangan</th>
          {mode === "journal" ? <><th className={`${th} w-40`}>Debit</th><th className={`${th} w-40`}>Kredit</th></> : <th className={`${th} w-44`}>Nominal</th>}
          <th className="w-10" />
        </tr></thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={i} className="border-t border-slate-100">
              <td className="w-72 p-1.5"><Pick testid={`${testid}-account-${i}`} value={l.account_code} options={opts} onChange={(v) => upd(i, { account_code: v })} /></td>
              <td className="p-1.5"><Input data-testid={`${testid}-memo-${i}`} value={l.memo} onChange={(e) => upd(i, { memo: e.target.value })} /></td>
              {mode === "journal" ? <>
                <td className="p-1.5"><Input data-testid={`${testid}-debit-${i}`} type="number" min={0} value={l.debit} onChange={(e) => upd(i, { debit: e.target.value, credit: e.target.value ? "" : l.credit })} /></td>
                <td className="p-1.5"><Input data-testid={`${testid}-credit-${i}`} type="number" min={0} value={l.credit} onChange={(e) => upd(i, { credit: e.target.value, debit: e.target.value ? "" : l.debit })} /></td>
              </> : <td className="p-1.5"><Input data-testid={`${testid}-amount-${i}`} type="number" min={0} value={l.amount} onChange={(e) => upd(i, { amount: e.target.value })} /></td>}
              <td className="p-1.5"><Button type="button" variant="ghost" size="icon" data-testid={`${testid}-remove-${i}`} onClick={() => setLines(lines.filter((_, j) => j !== i))}><X className="h-4 w-4" /></Button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="border-t border-slate-100 p-2">
        <Button type="button" variant="ghost" size="sm" data-testid={`${testid}-add`} onClick={() => setLines([...lines, { ...blank }])}><Plus className="mr-1 h-4 w-4" /> Tambah Baris</Button>
      </div>
    </div>
  );
}
