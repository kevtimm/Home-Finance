"""Manual accounts and loan estimates.

A manual loan starts from a balance you enter (from a statement) on a date.
From there the app estimates today's balance:
  - interest accrues daily at the rate in effect that day (simple daily interest,
    how most student and solar loans work), and
  - each payment it finds in your transactions pays accrued interest first,
    then principal.
Entering a new statement balance resets the starting point, so the estimate
never drifts far.
"""
import datetime as dt
import math
import statistics
import time
import uuid

from . import db

DEBT_TYPES = ("loan", "credit")


def _d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def _add_months(d: dt.date, n: int, day: int | None = None) -> dt.date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    day = day or d.day
    for dd in (day, 30, 29, 28):
        try:
            return dt.date(y, m, dd)
        except ValueError:
            continue
    return dt.date(y, m, 28)


def rates(account_id: str) -> list:
    return db.q("SELECT effective, apr FROM rate_history WHERE account_id=? ORDER BY effective", (account_id,))


def set_rate(account_id: str, apr: float, effective: str | None = None):
    effective = effective or dt.date.today().isoformat()
    db.run("INSERT INTO rate_history(account_id, effective, apr) VALUES (?,?,?) "
           "ON CONFLICT(account_id, effective) DO UPDATE SET apr=excluded.apr", (account_id, effective, apr))


def current_rate(account_id: str, on: dt.date | None = None):
    on = (on or dt.date.today()).isoformat()
    r = [x for x in rates(account_id) if x["effective"] <= on]
    if r:
        return r[-1]["apr"]
    allr = rates(account_id)
    return allr[0]["apr"] if allr else 0.0


def _like_rows(match: str) -> list:
    match = (match or "").strip().lower()
    if len(match) < 3:
        return []
    rows = db.q("SELECT t.id, t.posted, -t.amount amount FROM transactions t JOIN accounts a ON a.id=t.account_id "
                "WHERE t.amount<0 AND t.pending=0 AND coalesce(a.manual,0)=0 "
                "AND (lower(t.payee) LIKE ? OR lower(t.description) LIKE ?) ORDER BY t.posted, t.id",
                (f"%{match}%", f"%{match}%"))
    return rows


def matched_payments(acct: dict, since: str | None = None) -> list:
    """Payments to this loan found in your other accounts' transactions, each split into the
    regular payment and any extra toward principal.

    - payments matching the "extra" text always go entirely to principal;
    - with a regular payment amount set, anything paid above it in a calendar month is extra
      (works for a separate extra payment and for one larger combined payment).
    """
    extra_ids = {r["id"] for r in _like_rows(acct.get("extra_match"))}
    rows = {r["id"]: r for r in _like_rows(acct.get("payment_match"))}
    for r in _like_rows(acct.get("extra_match")):
        rows[r["id"]] = r
    regular_amt = float(acct.get("payment_amount") or 0)
    used = {}
    out = []
    for r in sorted(rows.values(), key=lambda x: (x["posted"], x["id"])):
        d = dt.date.fromtimestamp(r["posted"])
        amt = round(r["amount"], 2)
        if r["id"] in extra_ids:
            reg = 0.0
        elif regular_amt:
            m = d.strftime("%Y-%m")
            reg = min(amt, max(0.0, regular_amt - used.get(m, 0.0)))
            used[m] = used.get(m, 0.0) + reg
        else:
            reg = amt
        out.append({"date": d.isoformat(), "amount": amt, "regular": round(reg, 2), "extra": round(amt - reg, 2)})
    if since:
        # only payments made after the statement date
        out = [p for p in out if p["date"] > since]
    return out


def usual_payment(acct: dict, hist: list | None = None):
    if acct.get("payment_amount"):
        return float(acct["payment_amount"])
    hist = matched_payments(acct) if hist is None else hist
    recent = [p["regular"] for p in hist if p["regular"] > 0][-3:]
    return round(statistics.median(recent), 2) if recent else None


def usual_extra(acct: dict, hist: list | None = None) -> float:
    """Planned extra each month, or what you've added on average over the last 3 months."""
    if acct.get("extra_amount"):
        return float(acct["extra_amount"])
    hist = matched_payments(acct) if hist is None else hist
    cutoff = (dt.date.today() - dt.timedelta(days=92)).isoformat()
    recent = [p["extra"] for p in hist if p["date"] >= cutoff]
    total = sum(recent)
    return round(total / 3, 2) if total > 0 else 0.0


def estimate(acct: dict, today: dt.date | None = None) -> dict:
    """Estimated amount owed today, with how each payment was split."""
    today = today or dt.date.today()
    start = _d(acct["anchor_date"]) if acct.get("anchor_date") else today
    principal = abs(acct.get("anchor_balance") or 0)
    rate_list = rates(acct["id"])
    payments = matched_payments(acct, acct.get("anchor_date"))
    by_day = {}
    for p in payments:
        by_day.setdefault(p["date"], []).append(p)
    accrued = 0.0
    interest_total = 0.0
    extra_total = 0.0
    applied = []
    day = start
    ri = 0
    apr = current_rate(acct["id"], start)
    while day < today:
        day += dt.timedelta(days=1)
        while ri < len(rate_list) and rate_list[ri]["effective"] <= day.isoformat():
            apr = rate_list[ri]["apr"]
            ri += 1
        i = principal * (apr / 100) / 365
        accrued += i
        interest_total += i
        for p in by_day.get(day.isoformat(), []):
            # the regular payment covers interest first, then principal
            to_interest = min(p["regular"], accrued)
            accrued -= to_interest
            to_principal = p["regular"] - to_interest
            # extra goes straight to principal
            principal = max(0.0, principal - to_principal - p["extra"])
            extra_total += p["extra"]
            applied.append({**p, "interest": round(to_interest, 2), "principal": round(to_principal, 2)})
    return {
        "balance": round(principal + accrued, 2),
        "principal": round(principal, 2),
        "accrued_interest": round(accrued, 2),
        "interest_since_statement": round(interest_total, 2),
        "extra_since_statement": round(extra_total, 2),
        "payments": applied,
        "apr": current_rate(acct["id"], today),
    }


def _payoff(bal: float, r: float, pay: float):
    """(months, total interest) paying `pay` a month at monthly rate r; None if it never pays off."""
    if pay <= 0 or (r > 0 and pay <= bal * r):
        return None
    months = math.ceil(-math.log(1 - bal * r / pay) / math.log(1 + r)) if r > 0 else math.ceil(bal / pay)
    # the last payment is smaller; walk the schedule for an exact interest total
    b, interest = bal, 0.0
    for _ in range(months):
        i = b * r
        interest += i
        b = b + i - pay
        if b <= 0:
            break
    return months, round(interest, 2)


def projection(acct: dict, est: dict, today: dt.date | None = None) -> dict:
    """Next payment split, payoff date (with and without extra) and interest left."""
    today = today or dt.date.today()
    bal = est["balance"]
    apr = est["apr"]
    r = apr / 100 / 12
    hist = matched_payments(acct)
    regular_hist = [p for p in hist if p["regular"] > 0]
    # next payment date: a month after the last regular payment, else a month after the statement
    if regular_hist:
        nxt = _add_months(_d(regular_hist[-1]["date"]), 1)
    else:
        nxt = _add_months(_d(acct["anchor_date"]) if acct.get("anchor_date") else today, 1)
    while nxt <= today:
        nxt = _add_months(nxt, 1)
    out = {"next_date": nxt.isoformat(), "apr": apr, "monthly_interest": round(bal * r, 2)}

    # payment that pays it off by the end date at today's rate
    if acct.get("end_month"):
        ey, em = map(int, acct["end_month"].split("-"))
        n = max(1, (ey - nxt.year) * 12 + (em - nxt.month) + 1)
        out["months_left_scheduled"] = n
        out["payment_for_end_date"] = round(bal / n if r == 0 else bal * r / (1 - (1 + r) ** -n), 2)

    pay = usual_payment(acct, hist) or out.get("payment_for_end_date")
    extra = usual_extra(acct, hist)
    out["extra"] = extra
    out["extra_planned"] = bool(acct.get("extra_amount"))
    if not pay or bal <= 0:
        out["payment"] = pay
        return out
    days = (nxt - today).days
    interest_next = est["accrued_interest"] + est["principal"] * (apr / 100) / 365 * max(days, 0)
    out["payment"] = round(pay, 2)
    out["next_interest"] = round(min(pay, interest_next), 2)
    out["next_principal"] = round(max(0.0, pay - interest_next), 2)
    with_extra = _payoff(bal, r, pay + extra)
    if not with_extra:
        out["not_covering_interest"] = True
        return out
    out["months_left"], out["interest_left"] = with_extra
    out["payoff"] = _add_months(nxt, with_extra[0] - 1).strftime("%Y-%m")
    if extra > 0:
        base = _payoff(bal, r, pay)
        if base:
            out["payoff_without_extra"] = _add_months(nxt, base[0] - 1).strftime("%Y-%m")
            out["months_saved"] = base[0] - with_extra[0]
            out["interest_saved"] = round(base[1] - with_extra[1], 2)
    return out


def refresh():
    """Write today's estimate for each manual account into balances and net worth history."""
    today = dt.date.today().isoformat()
    for a in db.q("SELECT * FROM accounts WHERE manual=1"):
        if a["type"] in DEBT_TYPES and a["anchor_date"]:
            bal = -estimate(a)["balance"]
        else:
            bal = a["anchor_balance"] or 0
        db.run("UPDATE accounts SET balance=? WHERE id=?", (bal, a["id"]))
        db.run("INSERT INTO balance_history(account_id, date, balance) VALUES (?,?,?) "
               "ON CONFLICT(account_id, date) DO UPDATE SET balance=excluded.balance", (a["id"], today, bal))


def create(b: dict) -> str:
    name = (b.get("name") or "").strip()[:60]
    atype = b.get("type") if b.get("type") in ("cash", "credit", "investment", "loan", "other") else "loan"
    if not name:
        raise ValueError("Give the account a name.")
    amount = abs(float(b.get("balance") or 0))
    signed = -amount if atype in DEBT_TYPES else amount
    as_of = b.get("as_of") or dt.date.today().isoformat()
    _d(as_of)
    aid = "manual:" + uuid.uuid4().hex[:12]
    db.run("INSERT INTO accounts(id, org, name, type, balance, manual, anchor_balance, anchor_date, payment_match, "
           "payment_amount, end_month, extra_amount, extra_match, updated_at) VALUES (?,?,?,?,?,1,?,?,?,?,?,?,?,?)",
           (aid, (b.get("org") or "").strip()[:60], name, atype, signed, signed, as_of,
            (b.get("payment_match") or "").strip()[:60] or None, b.get("payment_amount") or None,
            b.get("end_month") or None, b.get("extra_amount") or None,
            (b.get("extra_match") or "").strip()[:60] or None, int(time.time())))
    if atype in DEBT_TYPES and b.get("apr") not in (None, ""):
        set_rate(aid, float(b["apr"]), as_of)
    refresh()
    return aid


def update_balance(aid: str, amount: float, as_of: str | None = None):
    a = db.q1("SELECT type FROM accounts WHERE id=? AND manual=1", (aid,))
    if not a:
        raise ValueError("Only manual accounts can be updated by hand.")
    as_of = as_of or dt.date.today().isoformat()
    _d(as_of)
    signed = -abs(amount) if a["type"] in DEBT_TYPES else abs(amount)
    db.run("UPDATE accounts SET anchor_balance=?, anchor_date=?, updated_at=? WHERE id=?",
           (signed, as_of, int(time.time()), aid))
    refresh()


def details(aid: str) -> dict | None:
    a = db.q1("SELECT * FROM accounts WHERE id=?", (aid,))
    if not a or not a["manual"]:
        return None
    out = {"account": a, "rates": rates(aid)}
    if a["type"] in DEBT_TYPES and a["anchor_date"]:
        est = estimate(a)
        out["estimate"] = est
        out["projection"] = projection(a, est)
        out["recent_payments"] = matched_payments(a)[-8:][::-1]
    stale_days = (dt.date.today() - _d(a["anchor_date"])).days if a["anchor_date"] else None
    out["days_since_statement"] = stale_days
    return out
