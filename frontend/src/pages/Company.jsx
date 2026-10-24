import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Textarea } from "../components/ui/textarea";
import { PageHeader, Panel, Field } from "../components/common";
import { api } from "../lib/api";
import { useFetch, submit } from "../lib/hooks";
import { useAuth } from "../context/AuthContext";

const FIELDS = [
  ["name", "Nama Singkat"], ["legal_name", "Nama Resmi"], ["license", "Nomor Lisensi BNSP"], ["npwp", "NPWP"],
  ["phone", "Telepon"], ["email", "Email"], ["city", "Kota"], ["base_currency", "Mata Uang Dasar"],
];

export default function Company() {
  const { can } = useAuth();
  const { data } = useFetch("/company");
  const [f, setF] = useState(null);
  useEffect(() => {
    if (data) setF(data);
  }, [data]);
  const writable = can("company");
  if (!f) return null;
  return (
    <div>
      <PageHeader title="Identitas Perusahaan" subtitle="Pengaturan" actions={writable && (
        <Button data-testid="save-company-btn" className="bg-slate-900 hover:bg-slate-800" onClick={() => submit(() => api.put("/company", f), "Identitas perusahaan tersimpan")}>
          <Save className="mr-1 h-4 w-4" /> Simpan
        </Button>)} />
      <Panel className="grid max-w-4xl grid-cols-1 gap-5 p-6 sm:grid-cols-2">
        {FIELDS.map(([k, l]) => (
          <Field key={k} label={l}><Input data-testid={`company-${k}`} disabled={!writable} value={f[k] || ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>
        ))}
        <Field label="Alamat" className="sm:col-span-2"><Textarea data-testid="company-address" disabled={!writable} value={f.address || ""} onChange={(e) => setF({ ...f, address: e.target.value })} /></Field>
        {!writable && <p className="text-xs text-slate-500 sm:col-span-2">Hanya Admin yang dapat mengubah identitas perusahaan.</p>}
      </Panel>
    </div>
  );
}
