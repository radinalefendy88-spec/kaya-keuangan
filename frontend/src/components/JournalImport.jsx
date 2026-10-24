import { useState } from "react";
import { Download, FileUp, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";
import { Money } from "./common";
import { api, errMsg } from "../lib/api";
import { fdate } from "../lib/format";

export async function downloadBlob(url, fallback) {
  const r = await api.get(url, { responseType: "blob" });
  const name = (r.headers["content-disposition"] || "").match(/filename="(.+)"/)?.[1] || fallback;
  const href = URL.createObjectURL(r.data);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  a.click();
  URL.revokeObjectURL(href);
}

function Preview({ rows }) {
  return (
    <div className="max-h-[50vh] space-y-3 overflow-y-auto" data-testid="import-preview">
      {rows.map((g, i) => (
        <div key={i} className={`rounded-md border p-3 text-xs ${g.errors.length ? "border-red-300 bg-red-50" : "border-slate-200"}`} data-testid={`import-journal-${i}`}>
          <div className="mb-1 flex flex-wrap justify-between gap-2 text-sm">
            <span><b className="font-mono">{g.ref}</b> · {g.date ? fdate(g.date) : "-"} · {g.description}</span>
            <span>D <Money value={g.total_debit} /> / K <Money value={g.total_credit} /></span>
          </div>
          {g.lines.map((l, j) => (
            <div key={j} className="grid grid-cols-[1fr_110px_110px] gap-2 text-slate-600">
              <span><span className="font-mono">{l.account_code}</span> {l.account_name} {l.memo && <i>— {l.memo}</i>}</span>
              <span className="text-right">{l.debit ? <Money value={l.debit} /> : ""}</span>
              <span className="text-right">{l.credit ? <Money value={l.credit} /> : ""}</span>
            </div>
          ))}
          {g.errors.map((e, j) => <p key={j} className="mt-1 font-semibold text-red-700">{e}</p>)}
        </div>
      ))}
    </div>
  );
}

export function JournalImport({ open, onClose, type, onDone }) {
  const [file, setFile] = useState(null);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const send = async (f, commit) => {
    const fd = new FormData();
    fd.append("file", f);
    setBusy(true);
    try {
      const { data } = await api.post(`/journals/import?type=${type}&commit=${commit}`, fd);
      return data;
    } catch (e) {
      toast.error(errMsg(e));
      return null;
    } finally {
      setBusy(false);
    }
  };
  const pick = async (f) => {
    setFile(f);
    setRes(f ? await send(f, false) : null);
  };
  const commit = async () => {
    const d = await send(file, true);
    if (d) {
      toast.success(`${d.imported} jurnal berhasil diimpor`);
      setFile(null);
      setRes(null);
      onDone();
    }
  };
  const close = () => { setFile(null); setRes(null); onClose(); };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader><DialogTitle className="font-heading">Impor Jurnal dari Excel</DialogTitle></DialogHeader>
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-600">
          <li>Unduh template, isi satu baris per akun. Baris dengan <b>No Jurnal</b> sama menjadi satu jurnal.</li>
          <li>Tanggal format YYYY-MM-DD atau DD/MM/YYYY; isi Debit <i>atau</i> Kredit. Kode akun lihat sheet "Daftar Akun".</li>
          <li>Unggah file, periksa pratinjau, lalu klik Impor.</li>
        </ol>
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="outline" data-testid="download-template-btn" onClick={() => downloadBlob("/journals/import-template", "Template_Impor_Jurnal.xlsx").catch((e) => toast.error(errMsg(e)))}>
            <Download className="mr-1 h-4 w-4" /> Unduh Template
          </Button>
          <label className="inline-flex cursor-pointer items-center rounded-md border border-dashed border-slate-400 px-4 py-2 text-sm hover:bg-slate-50">
            <FileUp className="mr-2 h-4 w-4" /> {file ? file.name : "Pilih file .xlsx"}
            <input data-testid="import-file-input" type="file" accept=".xlsx" className="hidden" onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
          </label>
          {busy && <Loader2 className="h-4 w-4 animate-spin text-slate-400" />}
        </div>
        {res && <>
          <p data-testid="import-summary" className={`text-sm font-semibold ${res.valid ? "text-green-700" : "text-red-600"}`}>
            {res.journals.length} jurnal terbaca · {res.valid ? "siap diimpor" : `${res.journals.filter((g) => g.errors.length).length} jurnal bermasalah, perbaiki file lalu unggah ulang`}
          </p>
          <Preview rows={res.journals} />
        </>}
        <DialogFooter>
          <Button variant="outline" onClick={close}>Batal</Button>
          <Button data-testid="import-commit-btn" disabled={!res?.valid || busy} className="bg-slate-900 hover:bg-slate-800" onClick={commit}>
            Impor {res?.valid ? res.journals.length : ""} Jurnal
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
