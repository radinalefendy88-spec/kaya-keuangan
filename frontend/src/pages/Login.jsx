import { useState } from "react";
import { Navigate } from "react-router-dom";
import { HardHat, Loader2 } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Field } from "../components/common";
import { useAuth } from "../context/AuthContext";
import { errMsg } from "../lib/api";

export default function Login() {
  const { user, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  const onSubmit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      await login(email, password);
    } catch (ex) {
      setErr(errMsg(ex));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden bg-slate-950 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="absolute inset-0 opacity-[0.07]" style={{ backgroundImage: "linear-gradient(#fff 1px,transparent 1px),linear-gradient(90deg,#fff 1px,transparent 1px)", backgroundSize: "48px 48px" }} />
        <div className="absolute -right-24 top-1/3 h-72 w-72 rotate-12 border-[28px] border-amber-500/80" />
        <div className="relative flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-sm bg-amber-500 text-slate-950"><HardHat className="h-6 w-6" /></div>
          <p className="font-heading text-lg font-bold">LSP Gatensi Kaya Konstruksi</p>
        </div>
        <div className="relative max-w-lg">
          <p className="mb-4 text-xs font-semibold uppercase tracking-[0.25em] text-amber-400">Sistem Informasi Keuangan</p>
          <h1 className="font-heading text-5xl font-extrabold leading-[1.05] tracking-tight">Pembukuan yang tertata, sekokoh struktur yang kami sertifikasi.</h1>
          <p className="mt-6 text-sm leading-relaxed text-slate-400">Buku besar, kas & bank, penjualan, pembelian, persediaan, aset tetap dan laporan keuangan dalam satu tempat.</p>
        </div>
        <p className="relative text-xs text-slate-500">© {new Date().getFullYear()} LSP Gatensi Kaya Konstruksi</p>
      </div>
      <div className="flex items-center justify-center bg-slate-50 px-6">
        <form onSubmit={onSubmit} className="w-full max-w-sm space-y-5" data-testid="login-form">
          <div className="flex items-center gap-3 lg:hidden">
            <div className="flex h-10 w-10 items-center justify-center rounded-sm bg-amber-500 text-slate-950"><HardHat className="h-5 w-5" /></div>
            <p className="font-heading font-bold text-slate-900">LSP Gatensi Kaya Konstruksi</p>
          </div>
          <div>
            <h2 className="font-heading text-2xl font-bold text-slate-900">Masuk</h2>
            <p className="mt-1 text-sm text-slate-500">Gunakan akun yang diberikan oleh admin.</p>
          </div>
          <Field label="Email"><Input data-testid="login-email-input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="bg-white" /></Field>
          <Field label="Kata Sandi"><Input data-testid="login-password-input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} className="bg-white" /></Field>
          {err && <p data-testid="login-error" className="rounded-sm border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{err}</p>}
          <Button data-testid="login-submit-button" disabled={busy} className="w-full bg-slate-900 hover:bg-slate-800">
            {busy && <Loader2 className="mr-2 h-4 w-4 animate-spin" />} Masuk
          </Button>
        </form>
      </div>
    </div>
  );
}
