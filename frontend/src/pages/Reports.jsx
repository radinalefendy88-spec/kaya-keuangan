import { useState } from "react";
import { useParams } from "react-router-dom";
import { Printer, FileSpreadsheet, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { api, errMsg } from "../lib/api";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { PageHeader, Panel, Field, Pick, Stat } from "../components/common";
import { useFetch, useList } from "../lib/hooks";
import { accOpts, fdate, today, yearStart } from "../lib/format";
import { BalanceSheet, IncomeStatement, CashFlow, TrialBalance, Ledger, DocReport, Aging } from "./ReportViews";
import { StockTable } from "./Stock";

const R = {
  neraca: { title: "Neraca", api: "balance-sheet", asOf: true },
  "laba-rugi": { title: "Laporan Laba Rugi", api: "income-statement" },
  "arus-kas": { title: "Laporan Arus Kas", api: "cash-flow" },
  "neraca-saldo": { title: "Neraca Saldo", api: "trial-balance", asOf: true },
  "buku-besar": { title: "Buku Besar", api: "ledger", account: true },
  penjualan: { title: "Laporan Penjualan", api: "sales" },
  pembelian: { title: "Laporan Pembelian", api: "purchase" },
  piutang: { title: "Laporan Piutang (Umur Piutang)", api: "receivables", asOf: true },
  utang: { title: "Laporan Utang (Umur Utang)", api: "payables", asOf: true },
  persediaan: { title: "Laporan Persediaan", api: "inventory", none: true },
};

function Body({ k, d }) {
  if (k === "neraca") return <BalanceSheet d={d} />;
  if (k === "laba-rugi") return <IncomeStatement d={d} />;
  if (k === "arus-kas") return <CashFlow d={d} />;
  if (k === "neraca-saldo") return <TrialBalance d={d} />;
  if (k === "buku-besar") return <Ledger d={d} />;
  if (k === "penjualan") return <DocReport d={d} side="sales" />;
  if (k === "pembelian") return <DocReport d={d} side="purchase" />;
  if (k === "piutang") return <Aging d={d} side="sales" />;
  if (k === "utang") return <Aging d={d} side="purchase" />;
  return <><div className="mb-4 max-w-xs"><Stat label="Total Nilai Persediaan" value={d.total_value} testid="inv-report-total" /></div><StockTable d={d} /></>;
}

export default function Reports() {
  const { key } = useParams();
  const cfg = R[key];
  const [start, setStart] = useState(yearStart());
  const [end, setEnd] = useState(today());
  const [account, setAccount] = useState("1-1200");
  const accounts = useList("/master/accounts");
  const { data: company } = useFetch("/company");
  const qs = `start=${start}&end=${end}${cfg?.account ? `&account=${account}` : ""}`;
  const { data, loading } = useFetch(cfg ? `/reports/${cfg.api}?${qs}` : null);
  const [busy, setBusy] = useState(false);
  if (!cfg) return <p>Laporan tidak ditemukan</p>;
  const download = async () => {
    setBusy(true);
    try {
      const r = await api.get(`/reports/${cfg.api}/xlsx?${qs}`, { responseType: "blob" });
      const name = (r.headers["content-disposition"] || "").match(/filename="(.+)"/)?.[1] || `${cfg.title}.xlsx`;
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
      toast.success("File Excel diunduh");
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  const period = cfg.none ? `Per ${fdate(today())}` : cfg.asOf ? `Per ${fdate(end)}` : `Periode ${fdate(start)} s/d ${fdate(end)}`;
  return (
    <div>
      <PageHeader title={cfg.title} subtitle="Laporan" actions={<>
        <Button data-testid="download-excel-btn" disabled={busy} className="bg-green-700 hover:bg-green-800" onClick={download}>
          {busy ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <FileSpreadsheet className="mr-1 h-4 w-4" />} Unduh Excel
        </Button>
        <Button variant="outline" data-testid="print-report-btn" onClick={() => window.print()}><Printer className="mr-1 h-4 w-4" /> Cetak</Button>
      </>} />
      {!cfg.none && (
        <Panel className="mb-5 flex flex-wrap items-end gap-4 p-4 print:hidden">
          {!cfg.asOf && <Field label="Dari Tanggal"><Input data-testid="report-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} className="w-44" /></Field>}
          <Field label={cfg.asOf ? "Per Tanggal" : "Sampai Tanggal"}><Input data-testid="report-end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} className="w-44" /></Field>
          {cfg.account && <Field label="Akun" className="w-80"><Pick testid="report-account" value={account} options={accOpts(accounts)} onChange={setAccount} /></Field>}
        </Panel>
      )}
      <Panel className="print-area p-5 sm:p-8" data-testid="report-content">
        <div className="mb-6 border-b-2 border-slate-900 pb-3 text-center">
          <p className="font-heading text-lg font-bold">{company?.name}</p>
          <p className="font-heading text-base font-semibold uppercase tracking-wide">{cfg.title}</p>
          <p className="text-xs text-slate-500">{period} · dalam Rupiah</p>
        </div>
        {loading || !data ? <p className="py-10 text-center text-sm text-slate-400">Memuat laporan...</p> : <Body k={key} d={data} />}
      </Panel>
    </div>
  );
}
