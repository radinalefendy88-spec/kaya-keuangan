import { useMemo, useState } from "react";
import { Plus, Pencil, Search } from "lucide-react";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";
import { Checkbox } from "./ui/checkbox";
import { PageHeader, DataTable, DeleteButton, Field, Pick } from "./common";
import { api } from "../lib/api";
import { useFetch, useList, submit } from "../lib/hooks";
import { useAuth } from "../context/AuthContext";

function FieldInput({ f, value, onChange, editing }) {
  const src = useList(f.source || null);
  const tid = `field-${f.key}`;
  if (f.type === "checkbox")
    return <div className="flex h-10 items-center gap-2"><Checkbox data-testid={tid} checked={!!value} onCheckedChange={(v) => onChange(!!v)} /><span className="text-sm text-slate-600">{f.checkLabel || "Ya"}</span></div>;
  if (f.type === "select") {
    const opts = f.options || src.filter(f.filter || (() => true)).map(f.map);
    return <Pick testid={tid} value={value} options={opts} onChange={onChange} />;
  }
  if (f.type === "textarea") return <Textarea data-testid={tid} value={value || ""} onChange={(e) => onChange(e.target.value)} />;
  return (
    <Input data-testid={tid} type={f.type || "text"} value={value ?? ""} disabled={editing && f.lockOnEdit}
      placeholder={f.placeholder} onChange={(e) => onChange(f.type === "number" ? e.target.value : e.target.value)} />
  );
}

export default function MasterPage({ cfg }) {
  const { can } = useAuth();
  const { data, loading, reload } = useFetch(cfg.endpoint);
  const [q, setQ] = useState("");
  const [form, setForm] = useState(null);
  const writable = can(cfg.module);
  const rows = useMemo(
    () => (data || []).filter((r) => !q || JSON.stringify(r).toLowerCase().includes(q.toLowerCase())),
    [data, q]
  );

  const save = async () => {
    const body = { ...form };
    cfg.fields.forEach((f) => { if (f.type === "number") body[f.key] = Number(body[f.key] || 0); });
    if (form.id && !body.password) delete body.password;
    const ok = await submit(() => (form.id ? api.put(`${cfg.endpoint}/${form.id}`, body) : api.post(cfg.endpoint, body)), "Data tersimpan");
    if (ok) { setForm(null); reload(); }
  };
  const remove = async (r) => { if (await submit(() => api.delete(`${cfg.endpoint}/${r.id}`), "Data dihapus")) reload(); };

  const columns = [
    ...cfg.columns,
    ...(writable ? [{ key: "_act", label: "", align: "right", render: (r, i) => (
      <div className="flex justify-end gap-1">
        <Button variant="ghost" size="icon" className="h-8 w-8" data-testid={`edit-btn-${i}`} onClick={() => setForm({ ...r })}><Pencil className="h-4 w-4" /></Button>
        <DeleteButton testid={`delete-btn-${i}`} onConfirm={() => remove(r)} desc="Data yang sudah dipakai di transaksi tidak dapat dihapus." />
      </div>) }] : []),
  ];

  return (
    <div>
      <PageHeader title={cfg.title} subtitle={cfg.group} actions={writable && (
        <Button data-testid="add-btn" className="bg-slate-900 hover:bg-slate-800" onClick={() => setForm({ ...(cfg.defaults || {}) })}><Plus className="mr-1 h-4 w-4" /> Tambah</Button>
      )} />
      {cfg.info}
      <div className="relative mb-4 max-w-sm">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
        <Input data-testid="search-input" placeholder="Cari..." className="bg-white pl-9" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <DataTable testid={`${cfg.key}-table`} columns={columns} rows={rows} loading={loading} />
      <Dialog open={!!form} onOpenChange={(o) => !o && setForm(null)}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader><DialogTitle className="font-heading">{form?.id ? "Ubah" : "Tambah"} {cfg.title}</DialogTitle></DialogHeader>
          {form && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {cfg.fields.map((f) => (
                <Field key={f.key} label={f.label + (f.required ? " *" : "")} className={f.wide ? "sm:col-span-2" : ""}>
                  <FieldInput f={f} value={form[f.key]} editing={!!form.id} onChange={(v) => setForm({ ...form, [f.key]: v })} />
                  {f.hint && <p className="text-[11px] text-slate-400">{f.hint}</p>}
                </Field>
              ))}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setForm(null)} data-testid="form-cancel-btn">Batal</Button>
            <Button className="bg-slate-900 hover:bg-slate-800" onClick={save} data-testid="form-save-btn">Simpan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
