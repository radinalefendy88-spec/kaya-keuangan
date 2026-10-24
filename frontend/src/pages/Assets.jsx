import { useState } from "react";
import { useParams } from "react-router-dom";
import { Plus, Calculator, LogOut as Exit } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { PageHeader, DataTable, DeleteButton, Field, Money, Pick, StatusBadge, Panel } from "../components/common";
import { api } from "../lib/api";
import { useFetch, useList, submit } from "../lib/hooks";
import { accOpts, fdate, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

const NEW = { name: "", category: "", acquisition_date: today(), cost: "", useful_life_months: 48, salvage_value: 0,
  asset_account: "1-2100", accum_account: "1-2110", expense_account: "6-1500", pay_account: "1-1200" };

function AssetForm({ accounts, onClose, onSaved }) {
  const [f, setF] = useState(NEW);
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e });
  const save = async () => {
    const body = { ...f, cost: Number(f.cost), useful_life_months: Number(f.useful_life_months), salvage_value: Number(f.salvage_value || 0) };
    if (await submit(() => api.post("/assets", body), "Aset tercatat & jurnal perolehan dibuat")) onSaved();
  };
  const monthly = (Number(f.cost || 0) - Number(f.salvage_value || 0)) / Math.max(Number(f.useful_life_months || 1), 1);
  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Nama Aset *"><Input data-testid="asset-name" value={f.name} onChange={set("name")} /></Field>
        <Field label="Kategori"><Input data-testid="asset-category" value={f.category} onChange={set("category")} /></Field>
        <Field label="Tanggal Perolehan"><Input data-testid="asset-date" type="date" value={f.acquisition_date} onChange={set("acquisition_date")} /></Field>
        <Field label="Harga Perolehan *"><Input data-testid="asset-cost" type="number" value={f.cost} onChange={set("cost")} /></Field>
        <Field label="Umur Manfaat (bulan)"><Input data-testid="asset-life" type="number" value={f.useful_life_months} onChange={set("useful_life_months")} /></Field>
        <Field label="Nilai Sisa"><Input data-testid="asset-salvage" type="number" value={f.salvage_value} onChange={set("salvage_value")} /></Field>
        <Field label="Akun Aset"><Pick testid="asset-acc" value={f.asset_account} options={accOpts(accounts, (a) => a.code.startsWith("1-2"))} onChange={set("asset_account")} /></Field>
        <Field label="Akun Akumulasi Penyusutan"><Pick testid="asset-accum" value={f.accum_account} options={accOpts(accounts, (a) => a.code.startsWith("1-2"))} onChange={set("accum_account")} /></Field>
        <Field label="Akun Beban Penyusutan"><Pick testid="asset-exp" value={f.expense_account} options={accOpts(accounts, (a) => "68".includes(a.code[0]))} onChange={set("expense_account")} /></Field>
        <Field label="Dibayar dari / Akun Lawan"><Pick testid="asset-pay" value={f.pay_account} options={accOpts(accounts, (a) => a.is_cash || "23".includes(a.code[0]))} onChange={set("pay_account")} /></Field>
      </div>
      <p className="mt-3 text-sm text-slate-500">Metode garis lurus · penyusutan per bulan: <Money value={monthly} className="font-semibold text-slate-900" /></p>
      <DialogFooter className="mt-4"><Button variant="outline" onClick={onClose}>Batal</Button><Button data-testid="asset-save-btn" className="bg-slate-900 hover:bg-slate-800" onClick={save}>Simpan</Button></DialogFooter>
    </>
  );
}

function DisposeForm({ asset, accounts, onClose, onSaved }) {
  const [f, setF] = useState({ date: today(), price: 0, cash_account: "1-1200", notes: "" });
  const gain = Number(f.price || 0) - asset.book_value;
  const save = async () => {
    if (await submit(() => api.post(`/assets/${asset.id}/dispose`, { ...f, price: Number(f.price || 0) }), "Aset dilepas & jurnal dibuat")) onSaved();
  };
  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Tanggal"><Input data-testid="dispose-date" type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
        <Field label="Harga Jual (0 = dihapuskan)"><Input data-testid="dispose-price" type="number" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} /></Field>
        {Number(f.price) > 0 && <Field label="Diterima ke Kas/Bank"><Pick testid="dispose-cash" value={f.cash_account} options={accOpts(accounts, (a) => a.is_cash)} onChange={(v) => setF({ ...f, cash_account: v })} /></Field>}
        <Field label="Catatan"><Input data-testid="dispose-notes" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
      </div>
      <Panel className="mt-4 space-y-1 bg-slate-50 p-4 text-sm">
        <div className="flex justify-between"><span>Nilai Buku</span><Money value={asset.book_value} /></div>
        <div className="flex justify-between font-semibold"><span>{gain >= 0 ? "Laba" : "Rugi"} Pelepasan</span><Money value={gain} testid="dispose-gain" /></div>
      </Panel>
      <DialogFooter className="mt-4"><Button variant="outline" onClick={onClose}>Batal</Button><Button data-testid="dispose-save-btn" className="bg-red-600 hover:bg-red-700" onClick={save}>Lepas Aset</Button></DialogFooter>
    </>
  );
}

function Depreciation({ writable }) {
  const { data, loading, reload } = useFetch("/assets/depreciation");
  const [period, setPeriod] = useState(today().slice(0, 7));
  const run = async () => { if (await submit(() => api.post("/assets/depreciation", { period }), `Penyusutan ${period} dibukukan`)) reload(); };
  return (
    <>
      {writable && <Panel className="mb-4 flex flex-wrap items-end gap-3 p-4">
        <Field label="Periode"><Input data-testid="depr-period" type="month" value={period} onChange={(e) => setPeriod(e.target.value)} className="w-48" /></Field>
        <Button data-testid="run-depr-btn" className="bg-slate-900 hover:bg-slate-800" onClick={run}><Calculator className="mr-1 h-4 w-4" /> Hitung & Jurnal Penyusutan</Button>
      </Panel>}
      <DataTable testid="depr-table" loading={loading} rows={data} columns={[
        { key: "period", label: "Periode", className: "font-mono text-xs" }, { key: "asset_name", label: "Aset" },
        { key: "amount", label: "Penyusutan", align: "right", money: true },
      ]} />
    </>
  );
}

export default function Assets() {
  const { tab } = useParams();
  const { can } = useAuth();
  const writable = can("assets");
  const { data, loading, reload } = useFetch("/assets");
  const accounts = useList("/master/accounts");
  const [creating, setCreating] = useState(false);
  const [disposing, setDisposing] = useState(null);
  const rows = (data || []).filter((a) => (tab === "disposal" ? true : tab === "list" ? true : false));
  const title = { list: "Daftar Aset Tetap", depreciation: "Penyusutan Aset", disposal: "Pelepasan Aset" }[tab];
  return (
    <div>
      <PageHeader title={title} subtitle="Aset Tetap" actions={tab === "list" && writable && (
        <Button data-testid="add-asset-btn" className="bg-slate-900 hover:bg-slate-800" onClick={() => setCreating(true)}><Plus className="mr-1 h-4 w-4" /> Catat Aset</Button>)} />
      {tab === "depreciation" ? <Depreciation writable={writable} /> : (
        <>
          {tab === "disposal" && <p className="-mt-3 mb-5 text-sm text-slate-500">Pilih aset aktif untuk dijual atau dihapuskan. Laba/rugi dibukukan otomatis.</p>}
          <DataTable testid="assets-table" loading={loading} rows={tab === "disposal" ? rows.sort((a, b) => (a.status === "Aktif" ? 1 : -1)) : rows} columns={[
            { key: "code", label: "Kode", className: "font-mono text-xs" }, { key: "name", label: "Nama Aset", className: "font-medium" },
            { key: "acquisition_date", label: "Perolehan", render: (r) => fdate(r.acquisition_date) },
            { key: "cost", label: "Harga Perolehan", align: "right", money: true },
            { key: "accumulated", label: "Akum. Penyusutan", align: "right", money: true },
            { key: "book_value", label: "Nilai Buku", align: "right", money: true },
            { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
            ...(tab === "disposal" ? [{ key: "disp", label: "Pelepasan", render: (r) => r.disposal ? <span className="text-xs">{fdate(r.disposal.date)} · <Money value={r.disposal.gain} /></span> : "" }] : []),
            { key: "_a", label: "", align: "right", render: (r, i) => writable && r.status === "Aktif" && (
              tab === "disposal"
                ? <Button size="sm" variant="outline" data-testid={`dispose-btn-${i}`} onClick={() => setDisposing(r)}><Exit className="mr-1 h-4 w-4" /> Lepas</Button>
                : r.accumulated === 0 && <DeleteButton testid={`delete-asset-${i}`} onConfirm={async () => { if (await submit(() => api.delete(`/assets/${r.id}`), "Aset dihapus")) reload(); }} />) },
          ]} />
        </>
      )}
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader><DialogTitle className="font-heading">Catat Aset Tetap</DialogTitle></DialogHeader>
          {creating && <AssetForm accounts={accounts} onClose={() => setCreating(false)} onSaved={() => { setCreating(false); reload(); }} />}
        </DialogContent>
      </Dialog>
      <Dialog open={!!disposing} onOpenChange={(o) => !o && setDisposing(null)}>
        <DialogContent className="sm:max-w-xl">
          <DialogHeader><DialogTitle className="font-heading">Pelepasan · {disposing?.name}</DialogTitle></DialogHeader>
          {disposing && <DisposeForm asset={disposing} accounts={accounts} onClose={() => setDisposing(null)} onSaved={() => { setDisposing(null); reload(); }} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
