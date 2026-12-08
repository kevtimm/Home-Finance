"""HTTP API and static app server."""
import asyncio
import csv
import datetime as dt
import io
import json
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import auth, categorize, db, insights, loans, simplefin

log = logging.getLogger("finance")
STATIC = os.path.join(os.path.dirname(__file__), "static")
OPEN_PATHS = {"/api/session", "/api/login", "/api/setup"}


@asynccontextmanager
async def lifespan(_app):
    db.init()
    task = None if os.environ.get("FINANCE_NO_SCHEDULER") else asyncio.create_task(scheduler())
    yield
    if task:
        task.cancel()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


def options() -> dict:
    try:
        with open(os.path.join(db.DATA_DIR, "options.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def is_ingress(request: Request) -> bool:
    return bool(request.client and request.client.host == auth.INGRESS_PROXY)


def authed(request: Request) -> bool:
    return is_ingress(request) or auth.valid_token(request.cookies.get(auth.COOKIE))


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in OPEN_PATHS and not authed(request):
        return JSONResponse({"detail": "Not signed in"}, status_code=401)
    resp = await call_next(request)
    if path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


async def body(request: Request) -> dict:
    try:
        return await request.json()
    except ValueError:
        return {}


# ---------- session ----------

def _login_response(request: Request):
    resp = JSONResponse({"ok": True})
    resp.set_cookie(auth.COOKIE, auth.make_token(), max_age=auth.SESSION_DAYS * 86400, httponly=True,
                    samesite="lax", secure=request.url.scheme == "https")
    return resp


@app.get("/api/session")
def session(request: Request):
    return {"authed": authed(request), "needs_setup": not auth.has_password() and not is_ingress(request),
            "ingress": is_ingress(request)}


@app.post("/api/setup")
async def setup(request: Request):
    if auth.has_password():
        raise HTTPException(400, "A password is already set.")
    pw = (await body(request)).get("password", "")
    if len(pw) < 8:
        raise HTTPException(400, "Use at least 8 characters.")
    auth.set_password(pw)
    return _login_response(request)


@app.post("/api/login")
async def login(request: Request):
    ip = request.client.host if request.client else "?"
    if auth.throttled(ip):
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
    if not auth.check_password((await body(request)).get("password", "")):
        auth.record_failure(ip)
        await asyncio.sleep(1)
        raise HTTPException(401, "Wrong password.")
    return _login_response(request)


@app.post("/api/logout")
def logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(auth.COOKIE)
    return resp


@app.post("/api/password")
async def change_password(request: Request):
    b = await body(request)
    # from the Home Assistant sidebar you're already signed in, so a forgotten password can be reset there
    if auth.has_password() and not is_ingress(request) and not auth.check_password(b.get("current", "")):
        raise HTTPException(400, "Current password is wrong.")
    if len(b.get("new", "")) < 8:
        raise HTTPException(400, "Use at least 8 characters.")
    auth.set_password(b["new"])
    return _login_response(request)


# ---------- home ----------

TX_SELECT = ("SELECT t.id, t.account_id, t.posted, t.amount, t.description, t.payee, t.memo, t.pending, "
             "t.category_id, t.category_source, t.notes, t.reviewed, c.name category, c.grp, "
             "coalesce(a.display_name, a.name) account FROM transactions t "
             "JOIN accounts a ON a.id=t.account_id LEFT JOIN categories c ON c.id=t.category_id ")


@app.get("/api/home")
def home():
    loans.refresh()
    month = insights.current_month()
    hist = insights.net_worth_history(60)
    bills = [r for r in insights.recurring() if r["next"] <= (dt.date.today() + dt.timedelta(days=10)).isoformat()]
    review = db.q(TX_SELECT + "WHERE t.category_id IS NULL AND a.hidden=0 ORDER BY t.posted DESC LIMIT 5")
    review_count = db.q1("SELECT COUNT(*) n FROM transactions t JOIN accounts a ON a.id=t.account_id "
                         "WHERE t.category_id IS NULL AND a.hidden=0")["n"]
    return {
        "connected": simplefin.is_connected(),
        "has_accounts": bool(db.q1("SELECT 1 x FROM accounts LIMIT 1")),
        "last_sync": int(db.get_setting("last_sync", 0) or 0),
        "budget": insights.budget_month(month),
        "cash_flow": insights.cash_flow(month),
        "net_worth": insights.net_worth()["total"],
        "net_worth_change": insights.change_since(hist, dt.date.today().day - 1 or 1),
        "bills": bills[:5],
        "bills_total": round(sum(b["amount"] for b in bills), 2),
        "review": review,
        "review_count": review_count,
    }


# ---------- transactions ----------

@app.get("/api/transactions")
def transactions(q: str = "", filter: str = "all", account: str = "", category: int = 0, month: str = "",
                 offset: int = 0, limit: int = 100):
    where, args = ["a.hidden=0"], []
    if q:
        like = f"%{q.lower()}%"
        where.append("(lower(t.payee) LIKE ? OR lower(t.description) LIKE ? OR lower(coalesce(c.name,'')) LIKE ? "
                     "OR lower(coalesce(t.notes,'')) LIKE ? OR printf('%.2f', abs(t.amount)) LIKE ?)")
        args += [like, like, like, like, f"%{q.strip('$')}%"]
    if filter == "review":
        where.append("t.category_id IS NULL")
    elif filter == "income":
        where.append("(c.grp='income' OR (t.category_id IS NULL AND t.amount>0))")
    elif filter == "recurring":
        payees = [r["payee"] for r in insights.recurring()]
        where.append(f"t.payee IN ({','.join('?' * len(payees)) or 'NULL'})")
        args += payees
    if account:
        where[0] = "1=1"
        where.append("t.account_id=?")
        args.append(account)
    if category:
        where.append("t.category_id=?")
        args.append(category)
    if month:
        s, e = insights.month_bounds(month)
        where.append("t.posted>=? AND t.posted<?")
        args += [s, e]
    limit = max(1, min(limit, 500))
    rows = db.q(TX_SELECT + "WHERE " + " AND ".join(where) + " ORDER BY t.pending DESC, t.posted DESC, t.id LIMIT ? OFFSET ?",
                args + [limit + 1, offset])
    return {"items": rows[:limit], "more": len(rows) > limit}


@app.patch("/api/transactions/{tid:path}")
async def update_transaction(tid: str, request: Request):
    b = await body(request)
    tx = db.q1("SELECT * FROM transactions WHERE id=?", (tid,))
    if not tx:
        raise HTTPException(404, "Not found")
    suggestion = None
    if "category_id" in b:
        cid = b["category_id"] or None
        db.run("UPDATE transactions SET category_id=?, category_source=?, reviewed=1 WHERE id=?",
               (cid, "user" if cid else None, tid))
        if cid:
            existing_rule = db.q1("SELECT id FROM rules WHERE lower(?) LIKE '%' || lower(match) || '%' AND category_id=?",
                                  (tx["payee"], cid))
            others = db.q1("SELECT COUNT(*) n FROM transactions WHERE payee=? AND id!=? AND "
                           "(category_id IS NULL OR category_id!=?)", (tx["payee"], tid, cid))["n"]
            if not existing_rule:
                suggestion = {"match": tx["payee"], "category_id": cid, "others": others}
    if "notes" in b:
        db.run("UPDATE transactions SET notes=? WHERE id=?", ((b["notes"] or "").strip()[:500] or None, tid))
    if "reviewed" in b:
        db.run("UPDATE transactions SET reviewed=? WHERE id=?", (1 if b["reviewed"] else 0, tid))
    return {"ok": True, "transaction": db.q1(TX_SELECT + "WHERE t.id=?", (tid,)), "suggest_rule": suggestion}


# ---------- categories & rules ----------

@app.get("/api/categories")
def categories():
    return db.q("SELECT id, name, grp, sort, archived FROM categories ORDER BY "
                "CASE grp WHEN 'income' THEN 0 WHEN 'fixed' THEN 1 WHEN 'flexible' THEN 2 ELSE 3 END, sort, name")


@app.post("/api/categories")
async def add_category(request: Request):
    b = await body(request)
    name = (b.get("name") or "").strip()
    if not name or b.get("grp") not in ("income", "fixed", "flexible", "transfer"):
        raise HTTPException(400, "Give the category a name and a group.")
    cur = db.run("INSERT INTO categories(name, grp, sort) VALUES (?,?,(SELECT coalesce(MAX(sort),0)+1 FROM categories))",
                 (name[:40], b["grp"]))
    return {"id": cur.lastrowid}


@app.patch("/api/categories/{cid}")
async def edit_category(cid: int, request: Request):
    b = await body(request)
    for field in ("name", "grp", "archived"):
        if field in b:
            db.run(f"UPDATE categories SET {field}=? WHERE id=?", (b[field], cid))
    return {"ok": True}


@app.get("/api/rules")
def rules():
    return db.q("SELECT r.id, r.match, r.category_id, c.name category FROM rules r "
                "JOIN categories c ON c.id=r.category_id ORDER BY lower(r.match)")


@app.post("/api/rules")
async def add_rule(request: Request):
    b = await body(request)
    match = (b.get("match") or "").strip()
    if len(match) < 2 or not b.get("category_id"):
        raise HTTPException(400, "A rule needs some text to match and a category.")
    db.run("DELETE FROM rules WHERE lower(match)=lower(?)", (match,))
    db.run("INSERT INTO rules(match, category_id, created_at) VALUES (?,?,?)", (match, b["category_id"], int(time.time())))
    n = categorize.apply_rule_to_existing(match, b["category_id"])
    return {"ok": True, "updated": n}


@app.delete("/api/rules/{rid}")
def delete_rule(rid: int):
    db.run("DELETE FROM rules WHERE id=?", (rid,))
    return {"ok": True}


# ---------- budgets ----------

@app.get("/api/budgets")
def budgets(month: str = ""):
    month = month or insights.current_month()
    data = insights.budget_month(month)
    # categories with no budget and no spending, so you can add one
    shown = {r["category_id"] for r in data["categories"]}
    data["unbudgeted"] = [c for c in db.q("SELECT id, name, grp FROM categories WHERE archived=0 AND "
                                          "grp IN ('fixed','flexible') ORDER BY sort, name") if c["id"] not in shown]
    return data


@app.put("/api/budgets")
async def set_budget(request: Request):
    b = await body(request)
    try:
        amount = max(0.0, round(float(b.get("amount") or 0), 2))
        month = b.get("month") or insights.current_month()
        insights.month_bounds(month)
    except (ValueError, TypeError):
        raise HTTPException(400, "Enter an amount.")
    db.run("INSERT INTO budgets(category_id, month, amount) VALUES (?,?,?) "
           "ON CONFLICT(category_id, month) DO UPDATE SET amount=excluded.amount", (b["category_id"], month, amount))
    return {"ok": True}


@app.post("/api/budgets/suggest")
async def suggest(request: Request):
    b = await body(request)
    sug = insights.suggest_budgets()
    if b.get("apply"):
        month = b.get("month") or insights.current_month()
        for cid, amt in sug.items():
            db.run("INSERT OR IGNORE INTO budgets(category_id, month, amount) VALUES (?,?,?)", (cid, month, amt))
    return {"suggested": len(sug)}


# ---------- accounts ----------

@app.get("/api/accounts")
def accounts():
    loans.refresh()
    rows = db.q("SELECT id, org, name, display_name, type, balance, available, balance_date, hidden, updated_at, "
                "manual, anchor_date "
                "FROM accounts ORDER BY CASE type WHEN 'cash' THEN 0 WHEN 'credit' THEN 1 WHEN 'investment' THEN 2 "
                "WHEN 'loan' THEN 3 ELSE 4 END, balance DESC")
    hist = insights.net_worth_history(180)
    return {"accounts": rows, "net_worth": insights.net_worth()["total"], "history": hist,
            "change_month": insights.change_since(hist, dt.date.today().day - 1 or 1)}


@app.patch("/api/accounts/{aid:path}")
async def edit_account(aid: str, request: Request):
    b = await body(request)
    if "display_name" in b:
        db.run("UPDATE accounts SET display_name=? WHERE id=?", ((b["display_name"] or "").strip()[:60] or None, aid))
    if b.get("type") in ("cash", "credit", "investment", "loan", "other"):
        db.run("UPDATE accounts SET type=? WHERE id=?", (b["type"], aid))
    if "hidden" in b:
        db.run("UPDATE accounts SET hidden=? WHERE id=?", (1 if b["hidden"] else 0, aid))
    # payment details only apply to accounts you entered by hand
    if db.q1("SELECT 1 x FROM accounts WHERE id=? AND manual=1", (aid,)):
        if "payment_match" in b:
            db.run("UPDATE accounts SET payment_match=? WHERE id=?", ((b["payment_match"] or "").strip()[:60] or None, aid))
            _loan_rule(b)
        if "payment_amount" in b:
            db.run("UPDATE accounts SET payment_amount=? WHERE id=?", (_money(b["payment_amount"]), aid))
        if "end_month" in b:
            db.run("UPDATE accounts SET end_month=? WHERE id=?", (_month(b["end_month"]), aid))
        if "extra_amount" in b:
            db.run("UPDATE accounts SET extra_amount=? WHERE id=?", (_money(b["extra_amount"]), aid))
        if "extra_match" in b:
            db.run("UPDATE accounts SET extra_match=? WHERE id=?", ((b["extra_match"] or "").strip()[:60] or None, aid))
            if b.get("make_rule"):
                _loan_rule({"payment_match": b["extra_match"], "make_rule": True})
        if "name" in b and (b["name"] or "").strip():
            db.run("UPDATE accounts SET name=? WHERE id=?", (b["name"].strip()[:60], aid))
        loans.refresh()
    return {"ok": True}


# ---------- manual accounts & loans ----------

def _money(v):
    try:
        return round(abs(float(str(v).replace("$", "").replace(",", ""))), 2) if v not in (None, "") else None
    except ValueError:
        raise HTTPException(400, "Enter a number like 245.50.")


def _month(v):
    if not v:
        return None
    try:
        insights.month_bounds(v)
    except (ValueError, TypeError):
        raise HTTPException(400, "Pick a month for the payoff date.")
    return v


def _date(v):
    if not v:
        return None
    try:
        dt.date.fromisoformat(v)
    except (ValueError, TypeError):
        raise HTTPException(400, "Pick a date.")
    return v


def _loan_rule(b: dict):
    """Put this loan's payments in Loan payments, and keep them that way."""
    match = (b.get("payment_match") or "").strip()
    if b.get("make_rule") and len(match) >= 3:
        cid = db.category_id("Loan payments")
        if cid:
            db.run("DELETE FROM rules WHERE lower(match)=lower(?)", (match,))
            db.run("INSERT INTO rules(match, category_id, created_at) VALUES (?,?,?)", (match, cid, int(time.time())))
            categorize.apply_rule_to_existing(match, cid)


@app.post("/api/manual")
async def create_manual(request: Request):
    b = await body(request)
    b["balance"] = _money(b.get("balance")) or 0
    b["payment_amount"] = _money(b.get("payment_amount"))
    b["extra_amount"] = _money(b.get("extra_amount"))
    b["end_month"] = _month(b.get("end_month"))
    b["as_of"] = _date(b.get("as_of"))
    if b.get("apr") not in (None, ""):
        try:
            b["apr"] = float(b["apr"])
            assert 0 <= b["apr"] < 100
        except (ValueError, AssertionError):
            raise HTTPException(400, "Enter the interest rate as a percent, like 6.99.")
    try:
        aid = loans.create(b)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _loan_rule(b)
    if b.get("extra_match"):
        _loan_rule({"payment_match": b["extra_match"], "make_rule": b.get("make_rule")})
    loans.refresh()
    return {"id": aid}


@app.get("/api/manual/details")
def manual_details(id: str):
    d = loans.details(id)
    if not d:
        raise HTTPException(404, "Not a manual account")
    return d


@app.post("/api/manual/balance")
async def manual_balance(request: Request):
    b = await body(request)
    try:
        loans.update_balance(b.get("id", ""), _money(b.get("balance")) or 0, _date(b.get("as_of")))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/api/manual/rate")
async def manual_rate(request: Request):
    b = await body(request)
    if not db.q1("SELECT 1 x FROM accounts WHERE id=? AND manual=1", (b.get("id"),)):
        raise HTTPException(404, "Not a manual account")
    try:
        apr = float(b.get("apr"))
        assert 0 <= apr < 100
    except (TypeError, ValueError, AssertionError):
        raise HTTPException(400, "Enter the interest rate as a percent, like 6.99.")
    loans.set_rate(b["id"], apr, _date(b.get("effective")))
    loans.refresh()
    return {"ok": True}


@app.post("/api/manual/rate/delete")
async def manual_rate_delete(request: Request):
    b = await body(request)
    db.run("DELETE FROM rate_history WHERE account_id=? AND effective=?", (b.get("id"), b.get("effective")))
    loans.refresh()
    return {"ok": True}


@app.post("/api/manual/delete")
async def manual_delete(request: Request):
    aid = (await body(request)).get("id")
    if not db.q1("SELECT 1 x FROM accounts WHERE id=? AND manual=1", (aid,)):
        raise HTTPException(400, "Only accounts you added by hand can be deleted.")
    for sql in ("DELETE FROM rate_history WHERE account_id=?", "DELETE FROM balance_history WHERE account_id=?",
                "DELETE FROM accounts WHERE id=?"):
        db.run(sql, (aid,))
    return {"ok": True}


# ---------- recurring ----------

@app.get("/api/recurring")
def recurring():
    items = insights.recurring()
    return {"items": items, "monthly_total": round(sum(r["monthly_cost"] for r in items), 2)}


@app.post("/api/recurring/ignore")
async def ignore_recurring(request: Request):
    payee = (await body(request)).get("payee")
    db.run("INSERT OR IGNORE INTO recurring_ignore(payee) VALUES (?)", (payee,))
    return {"ok": True}


# ---------- SimpleFIN ----------

@app.get("/api/simplefin")
def simplefin_status():
    return {"connected": simplefin.is_connected(), "last_sync": int(db.get_setting("last_sync", 0) or 0),
            "interval_hours": sync_interval(),
            "log": db.q("SELECT started, finished, ok, message FROM sync_log ORDER BY id DESC LIMIT 8")}


@app.post("/api/simplefin/connect")
async def simplefin_connect(request: Request):
    token = (await body(request)).get("token", "")
    try:
        await asyncio.to_thread(simplefin.claim, token)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Couldn't reach SimpleFIN: {e}")
    result = await asyncio.to_thread(simplefin.sync, True)
    return {"ok": True, "sync": result}


@app.post("/api/simplefin/disconnect")
def simplefin_disconnect():
    simplefin.disconnect()
    return {"ok": True}


@app.post("/api/sync")
async def sync_now(request: Request):
    full = bool((await body(request)).get("full"))
    return await asyncio.to_thread(simplefin.sync, full)


# ---------- export ----------

@app.get("/api/export.csv")
def export_csv():
    rows = db.q(TX_SELECT + "ORDER BY t.posted DESC")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "merchant", "description", "amount", "category", "account", "notes", "pending"])
    for r in rows:
        w.writerow([dt.date.fromtimestamp(r["posted"]).isoformat(), r["payee"], r["description"], f"{r['amount']:.2f}",
                    r["category"] or "", r["account"], r["notes"] or "", r["pending"]])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=transactions-{dt.date.today()}.csv"})


# ---------- background sync ----------

def sync_interval() -> float:
    try:
        return max(1.0, float(options().get("sync_interval_hours", 6)))
    except (TypeError, ValueError):
        return 6.0


async def scheduler():
    await asyncio.sleep(20)
    while True:
        try:
            last = int(db.get_setting("last_sync", 0) or 0)
            if simplefin.is_connected() and time.time() - last >= sync_interval() * 3600:
                result = await asyncio.to_thread(simplefin.sync)
                log.info("sync: %s", result.get("message"))
        except Exception:  # noqa: BLE001
            log.exception("scheduled sync failed")
        await asyncio.sleep(300)


# ---------- the app itself ----------

@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"), headers={"Cache-Control": "no-cache"})


@app.get("/sw.js")
def service_worker():
    return FileResponse(os.path.join(STATIC, "sw.js"), media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=STATIC), name="static")
