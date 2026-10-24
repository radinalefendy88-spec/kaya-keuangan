import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { PageHeader, Panel, Field, Money } from "../components/common";
import { api } from "../lib/api";
import { useFetch, useList, submit } from "../lib/hooks";
import { ACC_TYPES } from "../lib/format";
import { useAuth } from "../context/AuthContext";

const debitNormal = (c) => "1568".includes(c[0]);

export default function Opening() {
  const { can } = useAuth();
  const accounts = useList("/master/accounts");
  const { data } = useFetch("/opening-balance");
  const [date, setDate] = useState("");
  const [bal, setBal] = useState({});
  useEffect(() => {
    if (data) { setDate(data.date); setBal(data.balances || {}); }
  }, [data]);

  let diff = 0;
  Object.entries(bal).forEach(([c, v]) => { if (c !== "3-3000") diff += (debitNormal(c) ? 1 : -1) * Number(v || 0); });
  const save = () => submit(() => api.post("/opening-balance", { date, balances: Object.fromEntries(Object.entries(bal).map(([k, v]) => [k, Number(v || 0)])) }), "Saldo awal tersimpan & jurnal saldo awal diperbarui");

  return (
    <div>
      <PageHeader title="Saldo Awal Akun" subtitle="Buku Besar" actions={can("gl") && <Button data-testid="save-opening-btn" className="bg-slate-900 hover:bg-slate-800" onClick={save}><Save className="mr-1 h-4 w-4" /> Simpan Saldo Awal</Button>} />
      <Panel className="mb-4 flex flex-wrap items-end gap-6 p-4">
        <Field label="Tanggal Saldo Awal"><Input data-testid="opening-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-48" /></Field>
        <div className="text-sm">Selisih dibukukan ke <b>3-3000 Ekuitas Saldo Awal</b>: <Money value={diff} className="font-semibold" testid="opening-diff" /></div>
        <p className="max-w-md text-xs text-slate-500">Isi saldo sesuai saldo normal akun (Aset & Beban di sisi debit; Kewajiban, Ekuitas & Pendapatan di sisi kredit). Nilai persediaan sebaiknya sesuai stok awal barang.</p>
      </Panel>
      <Panel className="overflow-x-auto">
        <table className="w-full min-w-[600px] text-sm" data-testid="opening-table">
          <thead className="bg-slate-50"><tr className="text-[11px] uppercase tracking-wider text-slate-500">
            <th className="px-4 py-2 text-left">Kode</th><th className="px-4 py-2 text-left">Nama Akun</th><th className="px-4 py-2 text-left">Tipe</th><th className="w-56 px-4 py-2 text-right">Saldo</th>
          </tr></thead>
          <tbody>
            {accounts.filter((a) => a.code !== "3-3000").map((a) => (
              <tr key={a.code} className="border-t border-slate-100">
                <td className="px-4 py-1.5 font-mono text-xs">{a.code}</td><td className="px-4 py-1.5">{a.name}</td>
                <td className="px-4 py-1.5 text-xs text-slate-500">{ACC_TYPES[a.code[0]]} · {debitNormal(a.code) ? "Debit" : "Kredit"}</td>
                <td className="px-4 py-1.5"><Input data-testid={`opening-input-${a.code}`} type="number" className="text-right font-mono" disabled={!can("gl")}
                  value={bal[a.code] ?? ""} onChange={(e) => setBal({ ...bal, [a.code]: e.target.value })} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}
