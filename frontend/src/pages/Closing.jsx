import { useState } from "react";
import { Link } from "react-router-dom";
import { Checkbox } from "../components/ui/checkbox";
import { Lock, LockOpen } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "../components/ui/alert-dialog";
import { PageHeader, Panel, Field, DataTable } from "../components/common";
import { api } from "../lib/api";
import { useFetch, submit } from "../lib/hooks";
import { fdate, today } from "../lib/format";
import { useAuth } from "../context/AuthContext";

const monthName = (p) => new Date(`${p}-01T00:00:00`).toLocaleDateString("id-ID", { month: "long", year: "numeric" });

function MonthCard({ m, canClose, canReopen, onAction }) {
  const future = m.period > today().slice(0, 7);
  return (
    <Panel data-testid={`month-card-${m.period}`} className={`p-4 ${m.closed ? "!border-slate-900 !bg-slate-900 text-white" : ""}`}>
      <div className="flex items-start justify-between">
        <p className="font-heading font-semibold capitalize">{monthName(m.period)}</p>
        {m.closed ? <Lock className="h-4 w-4 text-amber-400" /> : <LockOpen className="h-4 w-4 text-slate-400" />}
      </div>
      <p className={`mt-1 text-xs ${m.closed ? "text-slate-300" : "text-slate-500"}`}>{m.journals} jurnal</p>
      {m.missing > 0 && (
        <Link to={`/gallery?month=${m.period}`} data-testid={`month-missing-${m.period}`} className={`mt-1 block text-xs font-semibold hover:underline ${m.closed ? "text-amber-300" : "text-amber-700"}`}>
          {m.missing} transaksi tanpa bukti
        </Link>
      )}
      <p data-testid={`month-status-${m.period}`} className={`mt-2 text-[11px] font-semibold uppercase tracking-wider ${m.closed ? "text-amber-400" : "text-green-700"}`}>
        {m.closed ? "Ditutup" : future ? "Belum berjalan" : "Terbuka"}
      </p>
      {!m.closed && !future && canClose && (
        <Button size="sm" data-testid={`close-btn-${m.period}`} className="mt-3 w-full bg-slate-900 hover:bg-slate-800" onClick={() => onAction("close", m.period)}>Tutup s/d bulan ini</Button>
      )}
      {m.closed && canReopen && (
        <Button size="sm" variant="outline" data-testid={`reopen-btn-${m.period}`} className="mt-3 w-full border-slate-600 bg-transparent text-white hover:bg-slate-800 hover:text-white" onClick={() => onAction("reopen", m.period)}>Buka kembali</Button>
      )}
    </Panel>
  );
}

export default function Closing() {
  const { can } = useAuth();
  const [year, setYear] = useState(today().slice(0, 4));
  const { data, reload } = useFetch(`/period-lock?year=${year}`);
  const [act, setAct] = useState(null);
  const [notes, setNotes] = useState("");
  const [force, setForce] = useState(false);
  const d = data || { months: [], log: [], locked_until: "" };
  const isAdmin = can("users");
  const blocked = act?.type === "close" && act.missing?.length > 0 && !(isAdmin && force && notes.trim());

  const onAction = async (type, period) => {
    setForce(false);
    setNotes("");
    if (type === "reopen") return setAct({ type, period });
    const r = await submit(() => api.get(`/period-lock/check?period=${period}`));
    if (r) setAct({ type, period, missing: r.missing });
  };

  const run = async () => {
    const ok = await submit(() => api.post(`/period-lock/${act.type}`, { period: act.period, notes, force }),
      act.type === "close" ? `Buku ditutup s/d ${monthName(act.period)}` : `Periode mulai ${monthName(act.period)} dibuka kembali`);
    setAct(null);
    setNotes("");
    if (ok) reload();
  };

  return (
    <div>
      <PageHeader title="Tutup Buku Bulanan" subtitle="Buku Besar" />
      <Panel className="mb-5 flex flex-wrap items-end justify-between gap-4 p-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Status Penguncian</p>
          <p data-testid="lock-status" className="mt-1 text-sm font-semibold text-slate-900">
            {d.locked_until ? `Transaksi terkunci sampai ${fdate(d.locked_until)}` : "Belum ada periode yang ditutup"}
          </p>
          <p className="mt-1 max-w-xl text-xs text-slate-500">Transaksi bertanggal pada periode yang ditutup tidak dapat dibuat, diubah atau dihapus. Akuntan & Admin dapat menutup buku; hanya Admin yang dapat membuka kembali.</p>
        </div>
        <Field label="Tahun"><Input data-testid="closing-year" type="number" className="w-28" value={year} onChange={(e) => setYear(e.target.value)} /></Field>
      </Panel>
      <div className="mb-8 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {d.months.map((m) => <MonthCard key={m.period} m={m} canClose={can("gl")} canReopen={can("users")} onAction={onAction} />)}
      </div>
      <h3 className="font-heading mb-3 text-base font-semibold">Riwayat Tutup Buku</h3>
      <DataTable testid="closing-log" rows={d.log} empty="Belum ada riwayat" columns={[
        { key: "created_at", label: "Waktu", render: (r) => new Date(r.created_at).toLocaleString("id-ID") },
        { key: "action", label: "Tindakan", className: "font-medium" },
        { key: "period", label: "Periode", render: (r) => <span className="capitalize">{monthName(r.period)}</span> },
        { key: "locked_until", label: "Terkunci s/d", render: (r) => fdate(r.locked_until) },
        { key: "by", label: "Oleh" }, { key: "notes", label: "Catatan" },
      ]} />
      <AlertDialog open={!!act} onOpenChange={(o) => !o && setAct(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{act?.type === "close" ? `Tutup buku s/d ${act && monthName(act.period)}?` : `Buka kembali mulai ${act && monthName(act.period)}?`}</AlertDialogTitle>
            <AlertDialogDescription>
              {act?.type === "close"
                ? "Semua bulan sampai periode ini akan dikunci. Pastikan rekonsiliasi bank, penyusutan dan jurnal penyesuaian sudah selesai."
                : "Periode ini dan bulan-bulan setelahnya akan terbuka kembali untuk diubah."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {act?.type === "close" && act.missing?.length > 0 && (
            <div data-testid="closing-missing-warning" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm">
              <p className="font-semibold text-amber-800">{act.missing.length} transaksi belum memiliki bukti</p>
              <ul className="mt-1 max-h-32 overflow-y-auto text-xs text-slate-700">
                {act.missing.slice(0, 8).map((m) => <li key={m.id}><span className="font-mono">{m.number}</span> · {m.source} · {m.description}</li>)}
                {act.missing.length > 8 && <li>dan {act.missing.length - 8} lainnya...</li>}
              </ul>
              <Link to={`/gallery?month=${act.missing[0].date.slice(0, 7)}`} data-testid="closing-missing-link" className="mt-2 inline-block text-xs font-semibold text-amber-700 hover:underline">Lengkapi di Galeri Bukti →</Link>
              {isAdmin ? (
                <label className="mt-2 flex items-center gap-2 text-xs"><Checkbox data-testid="closing-force" checked={force} onCheckedChange={(v) => setForce(!!v)} /> Tetap tutup paksa (wajib isi catatan alasan)</label>
              ) : <p className="mt-2 text-xs text-slate-600">Lengkapi bukti terlebih dahulu, atau minta Admin menutup paksa.</p>}
            </div>
          )}
          <Input data-testid="closing-notes" placeholder={force ? "Alasan tutup paksa (wajib)" : "Catatan (opsional)"} value={notes} onChange={(e) => setNotes(e.target.value)} />
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="closing-cancel">Batal</AlertDialogCancel>
            <AlertDialogAction data-testid="closing-confirm" disabled={blocked} className="bg-slate-900 hover:bg-slate-800" onClick={run}>{act?.type === "close" ? (force && act.missing?.length ? "Tutup Paksa" : "Tutup Buku") : "Buka Kembali"}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
