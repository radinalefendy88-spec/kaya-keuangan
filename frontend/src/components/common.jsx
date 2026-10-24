import { useState } from "react";
import { Trash2 } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./ui/table";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "./ui/alert-dialog";
import { Button } from "./ui/button";
import { Label } from "./ui/label";
import { rupiah } from "../lib/format";

export const PageHeader = ({ title, subtitle, actions }) => (
  <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between print:hidden">
    <div>
      {subtitle && <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.2em] text-amber-600">{subtitle}</p>}
      <h1 data-testid="page-title" className="font-heading text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">{title}</h1>
    </div>
    <div className="flex flex-wrap gap-2">{actions}</div>
  </div>
);

export const Money = ({ value, className = "", testid }) => (
  <span data-testid={testid} className={`font-mono tabular-nums ${Number(value) < 0 ? "text-red-600" : ""} ${className}`}>
    {rupiah(value)}
  </span>
);

export const Panel = ({ children, className = "", ...rest }) => (
  <div className={`rounded-md border border-slate-200 bg-white ${className}`} {...rest}>{children}</div>
);

export const Field = ({ label, children, className = "" }) => (
  <div className={`space-y-1.5 ${className}`}>
    <Label className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</Label>
    {children}
  </div>
);

export function Pick({ value, onChange, options, placeholder = "Pilih...", testid, disabled, className = "" }) {
  return (
    <Select value={value ? String(value) : undefined} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger data-testid={testid} className={`bg-white ${className}`}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent className="max-h-72">
        {options.map((o) => (
          <SelectItem key={o.value} value={String(o.value)} data-testid={`${testid}-opt-${o.value}`}>{o.label}</SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

const STATUS = {
  Terbuka: "bg-blue-50 text-blue-700 border-blue-200", Diproses: "bg-amber-50 text-amber-700 border-amber-200",
  Ditagih: "bg-amber-50 text-amber-700 border-amber-200", Selesai: "bg-slate-100 text-slate-700 border-slate-200",
  "Belum Lunas": "bg-red-50 text-red-700 border-red-200", Sebagian: "bg-amber-50 text-amber-700 border-amber-200",
  Lunas: "bg-green-50 text-green-700 border-green-200", Aktif: "bg-green-50 text-green-700 border-green-200",
  Dijual: "bg-slate-100 text-slate-700 border-slate-200", Dihapus: "bg-red-50 text-red-700 border-red-200",
};

export const StatusBadge = ({ status, testid }) => (
  <span data-testid={testid} className={`inline-flex rounded-sm border px-2 py-0.5 text-[11px] font-semibold ${STATUS[status] || STATUS.Selesai}`}>
    {status}
  </span>
);

export function DataTable({ columns, rows, testid, empty = "Belum ada data", loading, rowKey = "id" }) {
  return (
    <Panel className="overflow-x-auto">
      <Table data-testid={testid}>
        <TableHeader>
          <TableRow className="bg-slate-50 hover:bg-slate-50">
            {columns.map((c) => (
              <TableHead key={c.key} className={`whitespace-nowrap text-[11px] font-semibold uppercase tracking-wider text-slate-500 ${c.align === "right" ? "text-right" : ""}`}>
                {c.label}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {(rows || []).map((r, i) => (
            <TableRow key={r[rowKey] ?? i} data-testid={`${testid}-row-${i}`} className="hover:bg-amber-50/40">
              {columns.map((c) => (
                <TableCell key={c.key} className={`py-2.5 text-sm ${c.align === "right" ? "text-right" : ""} ${c.className || ""}`}>
                  {c.render ? c.render(r, i) : c.money ? <Money value={r[c.key]} /> : r[c.key]}
                </TableCell>
              ))}
            </TableRow>
          ))}
          {!loading && !(rows || []).length && (
            <TableRow><TableCell colSpan={columns.length} className="py-10 text-center text-sm text-slate-400">{empty}</TableCell></TableRow>
          )}
          {loading && (
            <TableRow><TableCell colSpan={columns.length} className="py-10 text-center text-sm text-slate-400">Memuat data...</TableCell></TableRow>
          )}
        </TableBody>
      </Table>
    </Panel>
  );
}

export function DeleteButton({ onConfirm, testid, label = "Hapus data ini?", desc = "Tindakan ini tidak dapat dibatalkan. Jurnal terkait juga akan dihapus." }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="ghost" size="icon" data-testid={testid} onClick={() => setOpen(true)} className="h-8 w-8 text-slate-400 hover:text-red-600">
        <Trash2 className="h-4 w-4" />
      </Button>
      <AlertDialog open={open} onOpenChange={setOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{label}</AlertDialogTitle>
            <AlertDialogDescription>{desc}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid={`${testid}-cancel`}>Batal</AlertDialogCancel>
            <AlertDialogAction data-testid={`${testid}-confirm`} className="bg-red-600 hover:bg-red-700" onClick={onConfirm}>Hapus</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}

export const Stat = ({ label, value, testid, tone = "" }) => (
  <Panel className="p-4">
    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p>
    <p data-testid={testid} className={`mt-1 font-mono text-lg font-bold tabular-nums ${tone}`}>{rupiah(value)}</p>
  </Panel>
);
