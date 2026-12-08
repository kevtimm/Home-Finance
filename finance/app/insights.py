"""Budgets, cash flow, recurring bills and net worth: all computed from the local database."""
import calendar
import datetime as dt
import statistics
import time
from collections import defaultdict

from . import db

SPEND_GROUPS = ("fixed", "flexible")


def month_bounds(month: str):
    y, m = map(int, month.split("-"))
    start = dt.datetime(y, m, 1)
    end = dt.datetime(y + (m == 12), m % 12 + 1, 1)
    return int(start.timestamp()), int(end.timestamp())


def current_month():
    return dt.date.today().strftime("%Y-%m")


def shift_month(month: str, n: int):
    y, m = map(int, month.split("-"))
    m += n
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def budget_amounts(month: str) -> dict:
    """Budget per category for a month: the latest amount set on or before that month."""
    rows = db.q("SELECT category_id, amount FROM budgets b WHERE month = ("
                "SELECT MAX(month) FROM budgets b2 WHERE b2.category_id=b.category_id AND b2.month<=?)", (month,))
    return {r["category_id"]: r["amount"] for r in rows if r["amount"] > 0}


def spending_by_category(start: int, end: int) -> dict:
    rows = db.q("SELECT t.category_id, -SUM(t.amount) spent FROM transactions t "
                "JOIN accounts a ON a.id=t.account_id AND a.hidden=0 "
                "JOIN categories c ON c.id=t.category_id AND c.grp IN ('fixed','flexible') "
                "WHERE t.posted>=? AND t.posted<? GROUP BY t.category_id", (start, end))
    return {r["category_id"]: r["spent"] for r in rows}


def budget_month(month: str) -> dict:
    start, end = month_bounds(month)
    budgets = budget_amounts(month)
    spent = spending_by_category(start, end)
    cats = db.q("SELECT id, name, grp FROM categories WHERE archived=0 AND grp IN ('fixed','flexible') ORDER BY sort, name")
    rows = []
    for c in cats:
        b = budgets.get(c["id"], 0)
        s = round(spent.get(c["id"], 0), 2)
        if b == 0 and abs(s) < 0.005:
            continue
        rows.append({"category_id": c["id"], "name": c["name"], "grp": c["grp"], "budget": b, "spent": s})
    total_budget = sum(r["budget"] for r in rows)
    total_spent = sum(max(r["spent"], 0) for r in rows)
    fixed = sum(max(r["spent"], 0) for r in rows if r["grp"] == "fixed")
    flexible = sum(max(r["spent"], 0) for r in rows if r["grp"] == "flexible")
    # suggest where to cover overspending from
    room = sorted([r for r in rows if r["budget"] > r["spent"]], key=lambda r: r["budget"] - r["spent"], reverse=True)
    for r in rows:
        if r["budget"] > 0 and r["spent"] > r["budget"] and room:
            r["cover_from"] = room[0]["name"]
    today = dt.date.today()
    y, m = map(int, month.split("-"))
    days_in = calendar.monthrange(y, m)[1]
    if (y, m) == (today.year, today.month):
        days_left = days_in - today.day + 1
        elapsed = today.day / days_in
    else:
        days_left = 0
        elapsed = 1.0 if (y, m) < (today.year, today.month) else 0.0
    # flexible spending is what pace is judged on; fixed bills land on fixed dates
    flex_budget = sum(r["budget"] for r in rows if r["grp"] == "flexible")
    on_pace = flex_budget == 0 or flexible <= flex_budget * max(elapsed, 0.05) * 1.05
    return {
        "month": month, "categories": rows, "total_budget": round(total_budget, 2),
        "total_spent": round(total_spent, 2), "fixed_spent": round(fixed, 2), "flexible_spent": round(flexible, 2),
        "left": round(total_budget - total_spent, 2), "days_left": days_left, "on_pace": on_pace,
        "has_budgets": bool(budgets),
    }


def suggest_budgets(months: int = 3) -> dict:
    """Average monthly spend per category over the last full months, rounded up to $10."""
    cur = current_month()
    start, _ = month_bounds(shift_month(cur, -months))
    end, _ = month_bounds(cur)
    spent = spending_by_category(start, end)
    out = {}
    for cid, s in spent.items():
        avg = s / months
        if avg > 5:
            out[cid] = float(int((avg + 9.99) // 10 * 10))
    return out


def cash_flow(month: str) -> dict:
    start, end = month_bounds(month)
    r = db.q1("SELECT "
              "SUM(CASE WHEN c.grp='income' OR (t.category_id IS NULL AND t.amount>0 AND a.type='cash') "
              "    THEN t.amount ELSE 0 END) inc, "
              "SUM(CASE WHEN c.grp IN ('fixed','flexible') OR (t.category_id IS NULL AND t.amount<0) "
              "    THEN -t.amount ELSE 0 END) out "
              "FROM transactions t JOIN accounts a ON a.id=t.account_id AND a.hidden=0 "
              "LEFT JOIN categories c ON c.id=t.category_id WHERE t.posted>=? AND t.posted<?", (start, end))
    inc, out = round(r["inc"] or 0, 2), round(r["out"] or 0, 2)
    return {"income": inc, "spending": out, "net": round(inc - out, 2)}


# ---------- recurring ----------

def _cadence(days: float):
    for name, lo, hi, step in (("weekly", 6, 8, 7), ("every 2 weeks", 13, 16, 14), ("monthly", 26, 35, None),
                               ("quarterly", 85, 97, 91), ("yearly", 355, 375, 365)):
        if lo <= days <= hi:
            return name
    return None


def recurring(lookback_days: int = 400) -> list:
    since = int(time.time()) - lookback_days * 86400
    rows = db.q("SELECT t.payee, t.posted, t.amount, t.account_id, t.category_id, c.name cat, c.grp, "
                "coalesce(a.display_name, a.name) account, a.type account_type "
                "FROM transactions t JOIN accounts a ON a.id=t.account_id AND a.hidden=0 "
                "LEFT JOIN categories c ON c.id=t.category_id "
                "WHERE t.amount<0 AND t.posted>=? AND t.pending=0 AND (c.grp='fixed' OR t.category_id IS NULL) "
                "ORDER BY t.posted", (since,))
    ignored = {r["payee"] for r in db.q("SELECT payee FROM recurring_ignore")}
    by = defaultdict(list)
    for r in rows:
        if r["payee"] not in ignored:
            by[r["payee"]].append(r)
    out = []
    now = time.time()
    for payee, txs in by.items():
        # collapse same-day duplicates
        days = sorted({dt.date.fromtimestamp(t["posted"]) for t in txs})
        if len(days) < 2:
            continue
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        med = statistics.median(gaps)
        cad = _cadence(med)
        if not cad:
            continue
        if cad in ("weekly", "every 2 weeks", "monthly") and len(days) < 3:
            continue
        # gaps must be consistent
        if sum(1 for g in gaps if abs(g - med) <= max(4, med * 0.2)) < len(gaps) * 0.7:
            continue
        amounts = [-t["amount"] for t in txs]
        med_amt = statistics.median(amounts)
        if sum(1 for a in amounts[-6:] if abs(a - med_amt) <= max(3, med_amt * 0.25)) < len(amounts[-6:]) * 0.6:
            continue
        last = days[-1]
        nxt = last + dt.timedelta(days=round(med))
        # stopped? (missed by more than half a cycle)
        if (dt.date.today() - nxt).days > max(10, med * 0.5):
            continue
        while nxt < dt.date.today():
            nxt += dt.timedelta(days=round(med))
        latest = txs[-1]
        out.append({
            "payee": payee, "cadence": cad, "amount": round(-latest["amount"], 2), "typical": round(med_amt, 2),
            "next": nxt.isoformat(), "last": last.isoformat(), "category": latest["cat"],
            "account": latest["account"], "account_type": latest["account_type"],
            "monthly_cost": round(med_amt * 30.44 / med, 2),
        })
    out.sort(key=lambda r: r["next"])
    return out


# ---------- net worth ----------

def _signed(balance: float, atype: str) -> float:
    # SimpleFIN reports debts as negative balances; some banks report them positive
    if atype in ("credit", "loan") and balance > 0:
        return -balance
    return balance


def net_worth() -> dict:
    accts = db.q("SELECT id, type, balance FROM accounts WHERE hidden=0")
    total = sum(_signed(a["balance"] or 0, a["type"]) for a in accts)
    return {"total": round(total, 2)}


def net_worth_history(days: int = 180) -> list:
    accts = {a["id"]: a["type"] for a in db.q("SELECT id, type FROM accounts WHERE hidden=0")}
    if not accts:
        return []
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rows = db.q("SELECT account_id, date, balance FROM balance_history WHERE date>=? ORDER BY date", (start,))
    # carry each account's last known balance forward
    prior = db.q("SELECT h.account_id, h.balance FROM balance_history h WHERE h.date = ("
                 "SELECT MAX(date) FROM balance_history h2 WHERE h2.account_id=h.account_id AND h2.date<?)", (start,))
    last = {r["account_id"]: r["balance"] for r in prior}
    by_date = defaultdict(dict)
    for r in rows:
        by_date[r["date"]][r["account_id"]] = r["balance"]
    out = []
    for d in sorted(by_date):
        last.update(by_date[d])
        out.append({"date": d, "total": round(sum(_signed(b, accts[a]) for a, b in last.items() if a in accts), 2)})
    return out


def change_since(history: list, days: int):
    if len(history) < 2:
        return None
    cutoff = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    base = next((h for h in history if h["date"] >= cutoff), history[0])
    return round(history[-1]["total"] - base["total"], 2)
