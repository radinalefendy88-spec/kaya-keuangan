from datetime import datetime
from core import db, r2
from accounting import account_map, debit_normal, acc_type


async def sums(start=None, end=None, before=None):
    m = {}
    if start or end or before:
        m["date"] = {}
        if start:
            m["date"]["$gte"] = start
        if end:
            m["date"]["$lte"] = end
        if before:
            m["date"]["$lt"] = before
    rows = await db.journals.aggregate([
        {"$match": m}, {"$unwind": "$lines"},
        {"$group": {"_id": "$lines.account_code", "d": {"$sum": "$lines.debit"}, "c": {"$sum": "$lines.credit"}}},
    ]).to_list(5000)
    return {r["_id"]: (r["d"], r["c"]) for r in rows}


def signed(code, d, c):
    return r2(d - c if debit_normal(code) else c - d)


async def trial_balance(end):
    s, amap = await sums(end=end), await account_map()
    rows = []
    for code in sorted(amap):
        d, c = s.get(code, (0, 0))
        net = r2(d - c)
        if net == 0:
            continue
        rows.append({"code": code, "name": amap[code]["name"], "type": acc_type(code),
                     "debit": net if net > 0 else 0, "credit": -net if net < 0 else 0})
    return {"rows": rows, "total_debit": r2(sum(r["debit"] for r in rows)),
            "total_credit": r2(sum(r["credit"] for r in rows))}


def _rows(amap, s, prefix):
    out = []
    for code in sorted(amap):
        if code.startswith(prefix):
            amt = signed(code, *s.get(code, (0, 0)))
            if amt:
                out.append({"code": code, "name": amap[code]["name"], "amount": amt})
    return out


def _group(title, rows):
    return {"title": title, "rows": rows, "total": r2(sum(r["amount"] for r in rows))}


async def balance_sheet(end):
    s, amap = await sums(end=end), await account_map()
    earn = sum(signed(c, *s.get(c, (0, 0))) * (1 if c[0] in "47" else -1) for c in amap if c[0] in "45678")
    assets = [_group("Aset Lancar", _rows(amap, s, "1-1")), _group("Aset Tetap", _rows(amap, s, "1-2"))]
    liab = [_group("Kewajiban Jangka Pendek", _rows(amap, s, "2-1")),
            _group("Kewajiban Jangka Panjang", _rows(amap, s, "2-2"))]
    eq = _rows(amap, s, "3") + [{"code": "", "name": "Laba (Rugi) Berjalan", "amount": r2(earn)}]
    ta = r2(sum(g["total"] for g in assets))
    tl = r2(sum(g["total"] for g in liab))
    te = r2(sum(r["amount"] for r in eq))
    return {"end": end, "assets": assets, "liabilities": liab, "equity": _group("Ekuitas", eq),
            "total_assets": ta, "total_liabilities": tl, "total_equity": te,
            "total_liabilities_equity": r2(tl + te), "balanced": abs(ta - tl - te) < 0.01}


async def income_statement(start, end):
    s, amap = await sums(start, end), await account_map()
    rev, cogs = _group("Pendapatan", _rows(amap, s, "4")), _group("Beban Pokok Pendapatan", _rows(amap, s, "5"))
    opx = _group("Beban Operasional", _rows(amap, s, "6"))
    oi, oe = _group("Pendapatan Lain-lain", _rows(amap, s, "7")), _group("Beban Lain-lain", _rows(amap, s, "8"))
    gross = r2(rev["total"] - cogs["total"])
    op = r2(gross - opx["total"])
    return {"start": start, "end": end, "revenue": rev, "cogs": cogs, "gross_profit": gross, "opex": opx,
            "operating_profit": op, "other_income": oi, "other_expense": oe,
            "net_profit": r2(op + oi["total"] - oe["total"])}


async def cash_flow(start, end):
    amap = await account_map()
    cash = {c for c, a in amap.items() if a.get("is_cash")}
    before = await sums(before=start)
    opening = r2(sum(before.get(c, (0, 0))[0] - before.get(c, (0, 0))[1] for c in cash))
    cats = {"operasi": {}, "investasi": {}, "pendanaan": {}}
    for j in await db.journals.find({"date": {"$gte": start, "$lte": end}, "lines.account_code": {"$in": list(cash)}},
                                    {"_id": 0}).to_list(20000):
        net = sum(ln["debit"] - ln["credit"] for ln in j["lines"] if ln["account_code"] in cash)
        if j["type"] == "opening":
            opening = r2(opening + net)
            continue
        others = [ln for ln in j["lines"] if ln["account_code"] not in cash]
        if not others or abs(net) < 0.005:
            continue
        main = max(others, key=lambda ln: ln["debit"] + ln["credit"])["account_code"]
        cat = "investasi" if main.startswith("1-2") else "pendanaan" if main[0] == "3" or main.startswith("2-2") else "operasi"
        label = amap.get(main, {}).get("name", main)
        cats[cat][label] = cats[cat].get(label, 0) + net
    sections = []
    for key, title in [("operasi", "Arus Kas dari Aktivitas Operasi"), ("investasi", "Arus Kas dari Aktivitas Investasi"),
                       ("pendanaan", "Arus Kas dari Aktivitas Pendanaan")]:
        rows = [{"name": k, "amount": r2(v)} for k, v in sorted(cats[key].items())]
        sections.append({"key": key, "title": title, "rows": rows, "total": r2(sum(r["amount"] for r in rows))})
    change = r2(sum(x["total"] for x in sections))
    return {"start": start, "end": end, "opening": opening, "sections": sections, "net_change": change,
            "closing": r2(opening + change)}


async def ledger(account, start, end):
    amap = await account_map()
    acc = amap.get(account)
    if not acc:
        return {"account": None, "rows": []}
    d, c = (await sums(before=start)).get(account, (0, 0))
    bal = opening = signed(account, d, c)
    rows = []
    for j in await db.journals.find({"date": {"$gte": start, "$lte": end}, "lines.account_code": account},
                                    {"_id": 0}).sort([("date", 1), ("number", 1)]).to_list(20000):
        for ln in j["lines"]:
            if ln["account_code"] != account:
                continue
            bal = r2(bal + signed(account, ln["debit"], ln["credit"]))
            rows.append({"date": j["date"], "number": j["number"], "description": ln.get("memo") or j["description"],
                         "debit": ln["debit"], "credit": ln["credit"], "balance": bal})
    return {"account": {"code": account, "name": acc["name"], "type": acc_type(account)}, "opening": opening,
            "rows": rows, "closing": bal, "total_debit": r2(sum(r["debit"] for r in rows)),
            "total_credit": r2(sum(r["credit"] for r in rows))}


async def doc_report(side, start, end):
    docs = await db.documents.find({"doctype": f"{side}_invoice", "date": {"$gte": start, "$lte": end}},
                                   {"_id": 0}).sort("date", 1).to_list(20000)
    rets = await db.documents.find({"doctype": f"{side}_return", "date": {"$gte": start, "$lte": end}},
                                   {"_id": 0}).to_list(20000)
    by_partner, by_item = {}, {}
    for d in docs:
        by_partner[d["partner_name"]] = by_partner.get(d["partner_name"], 0) + d["total"]
        for ln in d["lines"]:
            k = ln["item_name"]
            cur = by_item.setdefault(k, {"name": k, "qty": 0, "amount": 0})
            cur["qty"] += ln["qty"]
            cur["amount"] = r2(cur["amount"] + ln["amount"])
    return {"rows": [{k: d[k] for k in ("number", "date", "partner_name", "subtotal", "tax", "total", "balance", "status")}
                     for d in docs],
            "by_partner": sorted([{"name": k, "amount": r2(v)} for k, v in by_partner.items()], key=lambda x: -x["amount"]),
            "by_item": sorted(by_item.values(), key=lambda x: -x["amount"]),
            "subtotal": r2(sum(d["subtotal"] for d in docs)), "tax": r2(sum(d["tax"] for d in docs)),
            "total": r2(sum(d["total"] for d in docs)), "returns": r2(sum(d["total"] for d in rets))}


async def aging(side, end):
    ref = datetime.strptime(end, "%Y-%m-%d")
    buckets = ["Belum Jatuh Tempo", "1-30 Hari", "31-60 Hari", "61-90 Hari", "> 90 Hari"]
    rows, totals = [], {b: 0 for b in buckets}
    for d in await db.documents.find({"doctype": f"{side}_invoice", "date": {"$lte": end}, "balance": {"$gt": 0.009}},
                                     {"_id": 0}).sort("due_date", 1).to_list(20000):
        days = (ref - datetime.strptime(d["due_date"], "%Y-%m-%d")).days
        b = buckets[0] if days <= 0 else buckets[1] if days <= 30 else buckets[2] if days <= 60 else \
            buckets[3] if days <= 90 else buckets[4]
        totals[b] = r2(totals[b] + d["balance"])
        rows.append({"number": d["number"], "date": d["date"], "due_date": d["due_date"], "partner_name": d["partner_name"],
                     "total": d["total"], "balance": d["balance"], "days_overdue": max(days, 0), "bucket": b})
    return {"rows": rows, "buckets": [{"name": b, "amount": totals[b]} for b in buckets],
            "total": r2(sum(r["balance"] for r in rows))}


async def stock_report():
    items = await db.items.find({"type": "barang"}, {"_id": 0}).sort("code", 1).to_list(5000)
    whs = await db.warehouses.find({}, {"_id": 0}).sort("code", 1).to_list(500)
    agg = await db.stock_moves.aggregate([{"$group": {"_id": {"i": "$item_id", "w": "$warehouse_id"},
                                                      "q": {"$sum": "$qty"}}}]).to_list(20000)
    q = {(a["_id"]["i"], a["_id"]["w"]): a["q"] for a in agg}
    rows = []
    for it in items:
        per = {w["id"]: r2(q.get((it["id"], w["id"]), 0)) for w in whs}
        total = r2(sum(per.values()))
        rows.append({"item_id": it["id"], "code": it["code"], "name": it["name"], "unit": it.get("unit", ""),
                     "cost": it.get("cost", 0), "per_warehouse": per, "qty": total,
                     "value": r2(total * float(it.get("cost") or 0)), "min_stock": it.get("min_stock", 0)})
    return {"warehouses": [{"id": w["id"], "name": w["name"]} for w in whs], "rows": rows,
            "total_value": r2(sum(r["value"] for r in rows))}


async def stock_card(item_id, wh=None):
    m = {"item_id": item_id}
    if wh:
        m["warehouse_id"] = wh
    whs = {w["id"]: w["name"] for w in await db.warehouses.find({}, {"_id": 0}).to_list(500)}
    bal, rows = 0, []
    for mv in await db.stock_moves.find(m, {"_id": 0}).sort([("date", 1), ("created_at", 1)]).to_list(20000):
        bal += mv["qty"]
        rows.append({"date": mv["date"], "ref_number": mv.get("ref_number") or "Saldo Awal", "ref_type": mv.get("ref_type"),
                     "warehouse": whs.get(mv["warehouse_id"], "-"), "in": mv["qty"] if mv["qty"] > 0 else 0,
                     "out": -mv["qty"] if mv["qty"] < 0 else 0, "balance": r2(bal), "cost": mv["cost"]})
    return {"rows": rows, "balance": r2(bal)}


async def dashboard(today):
    amap = await account_map()
    s = await sums(end=today)
    cash = [{"code": c, "name": a["name"], "balance": signed(c, *s.get(c, (0, 0)))}
            for c, a in sorted(amap.items()) if a.get("is_cash")]
    month = today[:7]
    y, m = int(month[:4]), int(month[5:])
    series = []
    for i in range(5, -1, -1):
        mm, yy = m - i, y
        while mm <= 0:
            mm, yy = mm + 12, yy - 1
        p = f"{yy}-{mm:02d}"
        ms = await sums(f"{p}-01", f"{p}-31")
        rev = sum(signed(c, *v) for c, v in ms.items() if c[0] in "47")
        exp = sum(signed(c, *v) for c, v in ms.items() if c[0] in "568")
        series.append({"period": p, "pendapatan": r2(rev), "beban": r2(exp)})
    ar, ap = await aging("sales", today), await aging("purchase", today)
    recent = await db.journals.find({}, {"_id": 0, "lines": 0}).sort([("date", -1), ("created_at", -1)]).to_list(8)
    return {"cash_accounts": cash, "cash_total": r2(sum(x["balance"] for x in cash)),
            "receivable": ar["total"], "payable": ap["total"], "month_revenue": series[-1]["pendapatan"],
            "month_expense": series[-1]["beban"], "series": series, "recent_journals": recent,
            "overdue": [r for r in ar["rows"] if r["days_overdue"] > 0][:6]}
