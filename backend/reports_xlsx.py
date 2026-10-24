from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

NUM = "#,##0;[Red]-#,##0"
HEAD = PatternFill("solid", fgColor="0F172A")


class Sheet:
    def __init__(self, ws, company, title, period):
        self.ws, self.r = ws, 1
        for text, size in ((company, 13), (title, 12), (period, 10)):
            ws.cell(self.r, 1, text).font = Font(bold=size > 10, size=size)
            self.r += 1
        self.r += 1

    def header(self, cols):
        for i, c in enumerate(cols, 1):
            cell = self.ws.cell(self.r, i, c)
            cell.font, cell.fill = Font(bold=True, color="FFFFFF"), HEAD
        self.r += 1

    def row(self, vals, bold=False):
        for i, v in enumerate(vals, 1):
            cell = self.ws.cell(self.r, i, v)
            if bold:
                cell.font = Font(bold=True)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cell.number_format = NUM
        self.r += 1

    def blank(self):
        self.r += 1


def _groups(s, groups):
    for g in groups:
        s.row([g["title"]], True)
        for r in g["rows"]:
            s.row([r.get("code", ""), r["name"], r["amount"]])
        s.row(["", f"Total {g['title']}", g["total"]], True)
        s.blank()


def _docs(s, d, who):
    s.header(["Tanggal", "Faktur", who, "Subtotal", "PPN", "Total", "Sisa", "Status"])
    for r in d["rows"]:
        s.row([r["date"], r["number"], r["partner_name"], r["subtotal"], r["tax"], r["total"], r["balance"], r["status"]])
    s.row(["", "TOTAL", "", d["subtotal"], d["tax"], d["total"]], True)
    s.row(["", "Total Retur", "", "", "", d["returns"]], True)
    s.blank()
    s.header([f"Per {who}", "Total"])
    for r in d["by_partner"]:
        s.row([r["name"], r["amount"]])
    s.blank()
    s.header(["Per Barang/Jasa", "Qty", "Nilai"])
    for r in d["by_item"]:
        s.row([r["name"], r["qty"], r["amount"]])


def _aging(s, d, who):
    s.header(["Faktur", who, "Tanggal", "Jatuh Tempo", "Hari Lewat", "Umur", "Total", "Sisa"])
    for r in d["rows"]:
        s.row([r["number"], r["partner_name"], r["date"], r["due_date"], r["days_overdue"], r["bucket"], r["total"], r["balance"]])
    s.row(["TOTAL", "", "", "", "", "", "", d["total"]], True)
    s.blank()
    s.header(["Umur", "Jumlah"])
    for b in d["buckets"]:
        s.row([b["name"], b["amount"]])


def build(name, d, company, title, period):
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    s = Sheet(ws, company, title, period)
    if name == "balance-sheet":
        s.header(["Kode", "Akun", "Jumlah"])
        s.row(["ASET"], True)
        _groups(s, d["assets"])
        s.row(["", "TOTAL ASET", d["total_assets"]], True)
        s.blank()
        s.row(["KEWAJIBAN & EKUITAS"], True)
        _groups(s, d["liabilities"] + [d["equity"]])
        s.row(["", "TOTAL KEWAJIBAN & EKUITAS", d["total_liabilities_equity"]], True)
    elif name == "income-statement":
        s.header(["Kode", "Akun", "Jumlah"])
        _groups(s, [d["revenue"], d["cogs"]])
        s.row(["", "LABA KOTOR", d["gross_profit"]], True)
        s.blank()
        _groups(s, [d["opex"]])
        s.row(["", "LABA OPERASIONAL", d["operating_profit"]], True)
        s.blank()
        _groups(s, [d["other_income"], d["other_expense"]])
        s.row(["", "LABA (RUGI) BERSIH", d["net_profit"]], True)
    elif name == "cash-flow":
        s.header(["Keterangan", "Jumlah"])
        s.row(["Saldo Kas & Bank Awal Periode", d["opening"]], True)
        s.blank()
        for sec in d["sections"]:
            s.row([sec["title"]], True)
            for r in sec["rows"]:
                s.row([r["name"], r["amount"]])
            s.row([f"Total {sec['title']}", sec["total"]], True)
            s.blank()
        s.row(["Kenaikan (Penurunan) Kas Bersih", d["net_change"]], True)
        s.row(["Saldo Kas & Bank Akhir", d["closing"]], True)
    elif name == "trial-balance":
        s.header(["Kode", "Akun", "Tipe", "Debit", "Kredit"])
        for r in d["rows"]:
            s.row([r["code"], r["name"], r["type"], r["debit"], r["credit"]])
        s.row(["", "TOTAL", "", d["total_debit"], d["total_credit"]], True)
    elif name == "ledger":
        if d.get("account"):
            s.row([f"Akun {d['account']['code']} - {d['account']['name']}"], True)
            s.header(["Tanggal", "No. Jurnal", "Keterangan", "Debit", "Kredit", "Saldo"])
            s.row(["", "", "Saldo Awal", "", "", d["opening"]])
            for r in d["rows"]:
                s.row([r["date"], r["number"], r["description"], r["debit"], r["credit"], r["balance"]])
            s.row(["", "", "TOTAL / SALDO AKHIR", d["total_debit"], d["total_credit"], d["closing"]], True)
    elif name in ("sales", "purchase"):
        _docs(s, d, "Pelanggan" if name == "sales" else "Pemasok")
    elif name in ("receivables", "payables"):
        _aging(s, d, "Pelanggan" if name == "receivables" else "Pemasok")
    elif name == "inventory":
        whs = d["warehouses"]
        s.header(["Kode", "Barang", "Satuan"] + [w["name"] for w in whs] + ["Total Qty", "HPP Rata-rata", "Nilai"])
        for r in d["rows"]:
            s.row([r["code"], r["name"], r["unit"]] + [r["per_warehouse"].get(w["id"], 0) for w in whs] + [r["qty"], r["cost"], r["value"]])
        s.row(["", "TOTAL NILAI PERSEDIAAN"] + [""] * (len(whs) + 3) + [d["total_value"]], True)
    for col in ws.columns:
        width = max((len(str(c.value)) for c in col if c.value is not None and c.row > 4), default=8)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(width + 2, 10), 55)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
