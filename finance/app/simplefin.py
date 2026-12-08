"""SimpleFIN Bridge client and sync.

Protocol: https://www.simplefin.org/protocol.html
  setup token (base64) -> claim URL -> POST -> access URL (https://user:pass@host/path)
  GET {access}/accounts?start-date=..&end-date=..&pending=1
"""
import base64
import datetime as dt
import os
import time
from urllib.parse import urlsplit, urlunsplit

import httpx
from cryptography.fernet import Fernet

from . import categorize, db, loans

MAX_WINDOW_DAYS = 85          # the Bridge caps one request at 90 days
INITIAL_HISTORY_DAYS = 365
ROUTINE_LOOKBACK_DAYS = 14
# plain http is only allowed for the local test server
_SCHEMES = ("https://", "http://") if os.environ.get("FINANCE_ALLOW_HTTP") else ("https://",)


# ---------- secret storage ----------

def _fernet() -> Fernet:
    path = os.path.join(db.DATA_DIR, "secret.key")
    if not os.path.exists(path):
        os.makedirs(db.DATA_DIR, exist_ok=True)
        with open(path, "wb") as f:
            f.write(Fernet.generate_key())
        os.chmod(path, 0o600)
    with open(path, "rb") as f:
        return Fernet(f.read())


def save_access_url(url: str):
    db.set_setting("simplefin_access", _fernet().encrypt(url.encode()).decode())


def load_access_url():
    tok = db.get_setting("simplefin_access")
    return _fernet().decrypt(tok.encode()).decode() if tok else None


def is_connected() -> bool:
    return bool(db.get_setting("simplefin_access"))


def disconnect():
    db.run("DELETE FROM settings WHERE key='simplefin_access'")


# ---------- protocol ----------

def claim(setup_token: str) -> str:
    token = setup_token.strip()
    try:
        claim_url = base64.b64decode(token + "=" * (-len(token) % 4)).decode().strip()
    except Exception:
        raise ValueError("That doesn't look like a SimpleFIN setup token.")
    if not claim_url.startswith(_SCHEMES):
        raise ValueError("That doesn't look like a SimpleFIN setup token.")
    r = httpx.post(claim_url, timeout=30)
    if r.status_code == 403:
        raise ValueError("This setup token was already used or has expired. Create a new one in SimpleFIN.")
    r.raise_for_status()
    access = r.text.strip()
    if not access.startswith(_SCHEMES):
        raise ValueError("SimpleFIN returned an unexpected response.")
    save_access_url(access)
    return access


def _split_auth(access_url: str):
    p = urlsplit(access_url)
    auth = (p.username or "", p.password or "")
    netloc = p.hostname + (f":{p.port}" if p.port else "")
    return urlunsplit((p.scheme, netloc, p.path.rstrip("/"), "", "")), auth


def fetch(access_url: str, start: int, end: int) -> dict:
    base, auth = _split_auth(access_url)
    r = httpx.get(f"{base}/accounts", params={"start-date": start, "end-date": end, "pending": 1},
                  auth=auth, timeout=90)
    if r.status_code == 403:
        raise PermissionError("SimpleFIN rejected the connection. Reconnect it in Settings.")
    r.raise_for_status()
    return r.json()


# ---------- sync ----------

def _guess_type(name: str, balance: float) -> str:
    n = name.lower()
    if any(k in n for k in ("credit", "card", "visa", "mastercard", "amex", "sapphire", "freedom", "venture",
                            "discover", "quicksilver")):
        return "credit"
    if any(k in n for k in ("401", "403b", "ira", "roth", "brokerage", "invest", "hsa", "529", "stock", "retire")):
        return "investment"
    if any(k in n for k in ("loan", "mortgage", "auto ", "student")):
        return "loan"
    if balance < 0:
        return "credit"
    return "cash"


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def ingest(data: dict, window_start: int, window_end: int) -> tuple[int, list[str]]:
    """Store one /accounts response. Returns (new transaction count, errors)."""
    c = db.conn()
    now = int(time.time())
    today = dt.date.today().isoformat()
    rules = db.q("SELECT match, category_id FROM rules ORDER BY length(match) DESC")
    new = 0
    errors = list(data.get("errors") or [])
    for e in data.get("errlist") or []:
        errors.append(e.get("msg") or str(e))

    for a in data.get("accounts") or []:
        aid = a["id"]
        bal = _num(a.get("balance"))
        org = (a.get("org") or {}).get("name") or (a.get("org") or {}).get("domain") or ""
        existing = db.q1("SELECT id FROM accounts WHERE id=?", (aid,))
        if existing:
            c.execute("UPDATE accounts SET org=?, name=?, balance=?, available=?, balance_date=?, updated_at=? WHERE id=?",
                      (org, a.get("name", ""), bal, _num(a.get("available-balance"), None),
                       a.get("balance-date"), now, aid))
        else:
            c.execute("INSERT INTO accounts(id, org, name, type, currency, balance, available, balance_date, updated_at) "
                      "VALUES (?,?,?,?,?,?,?,?,?)",
                      (aid, org, a.get("name", ""), _guess_type(a.get("name", ""), bal), a.get("currency", "USD"),
                       bal, _num(a.get("available-balance"), None), a.get("balance-date"), now))
        c.execute("INSERT INTO balance_history(account_id, date, balance) VALUES (?,?,?) "
                  "ON CONFLICT(account_id, date) DO UPDATE SET balance=excluded.balance", (aid, today, bal))

        seen_pending = []
        for t in a.get("transactions") or []:
            tid = f"{aid}:{t['id']}"
            pending = 1 if t.get("pending") else 0
            posted = int(t.get("posted") or 0) or int(t.get("transacted_at") or 0) or now
            amount = _num(t.get("amount"))
            desc = (t.get("description") or "").strip()
            payee = categorize.clean_payee(desc, t.get("payee"))
            if pending:
                seen_pending.append(tid)
            row = db.q1("SELECT id FROM transactions WHERE id=?", (tid,))
            if row:
                c.execute("UPDATE transactions SET posted=?, amount=?, description=?, memo=?, pending=? WHERE id=?",
                          (posted, amount, desc, t.get("memo"), pending, tid))
                continue
            cid, src = categorize.categorize(desc, payee, amount, rules)
            c.execute("INSERT INTO transactions(id, account_id, posted, amount, description, payee, memo, pending, "
                      "category_id, category_source, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (tid, aid, posted, amount, desc, payee, t.get("memo"), pending, cid, src, now))
            new += 1

        # pending items that vanished were either posted under a new id or dropped
        params = [aid, window_start, window_end] + seen_pending
        c.execute(f"DELETE FROM transactions WHERE account_id=? AND pending=1 AND posted>=? AND posted<? "
                  f"AND id NOT IN ({','.join('?' * len(seen_pending)) or 'NULL'})", params)
    c.commit()
    return new, errors


_sync_running = False


def sync(full: bool = False) -> dict:
    global _sync_running
    if _sync_running:
        return {"ok": False, "message": "A sync is already running."}
    access = load_access_url()
    if not access:
        return {"ok": False, "message": "SimpleFIN isn't connected yet."}
    _sync_running = True
    started = int(time.time())
    log_id = db.run("INSERT INTO sync_log(started, ok, message) VALUES (?, 0, 'running')", (started,)).lastrowid
    try:
        first = db.q1("SELECT COUNT(*) n FROM transactions")["n"] == 0
        days = INITIAL_HISTORY_DAYS if (first or full) else ROUTINE_LOOKBACK_DAYS
        end = started + 86400
        start = started - days * 86400
        total_new, errors = 0, []
        # newest window first so the app is useful even if older windows fail
        win_end = end
        while win_end > start:
            win_start = max(start, win_end - MAX_WINDOW_DAYS * 86400)
            data = fetch(access, win_start, win_end)
            n, errs = ingest(data, win_start, win_end)
            total_new += n
            errors += [e for e in errs if e not in errors]
            win_end = win_start
        msg = f"{total_new} new transaction{'s' if total_new != 1 else ''}"
        if errors:
            msg += " · " + "; ".join(errors[:3])
        db.run("UPDATE sync_log SET finished=?, ok=1, message=? WHERE id=?", (int(time.time()), msg, log_id))
        db.set_setting("last_sync", str(int(time.time())))
        loans.refresh()  # new payments change loan estimates
        return {"ok": True, "message": msg, "new": total_new, "errors": errors}
    except Exception as e:  # noqa: BLE001 - shown to the user in Settings
        db.run("UPDATE sync_log SET finished=?, ok=0, message=? WHERE id=?", (int(time.time()), str(e)[:500], log_id))
        return {"ok": False, "message": str(e)}
    finally:
        _sync_running = False
