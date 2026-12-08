import os
import tempfile
import threading
import time

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["FINANCE_ALLOW_HTTP"] = "1"
os.environ["FINANCE_NO_SCHEDULER"] = "1"

import pytest
import uvicorn
from fastapi.testclient import TestClient

from tests import fake_simplefin


@pytest.fixture(scope="module")
def client():
    server = uvicorn.Server(uvicorn.Config(fake_simplefin.app, port=8790, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    deadline = time.time() + 10
    while not server.started:
        assert time.time() < deadline, "fake SimpleFIN didn't start (is port 8790 in use?)"
        time.sleep(0.05)
    from finance.app.main import app
    with TestClient(app) as c:
        yield c
    server.should_exit = True


def test_flow(client):
    assert client.get("/api/home").status_code == 401
    s = client.get("/api/session").json()
    assert s["needs_setup"] and not s["authed"]
    assert client.post("/api/setup", json={"password": "short"}).status_code == 400
    assert client.post("/api/setup", json={"password": "correct horse"}).status_code == 200
    assert client.post("/api/setup", json={"password": "another one"}).status_code == 400

    r = client.post("/api/simplefin/connect", json={"token": "bm90IGEgdG9rZW4="})
    assert r.status_code == 400
    r = client.post("/api/simplefin/connect", json={"token": fake_simplefin.setup_token()})
    assert r.status_code == 200, r.text
    sync = r.json()["sync"]
    assert sync["ok"], sync
    assert sync["new"] > 500
    # 365 days in <=85-day windows
    assert len(fake_simplefin.REQUESTS) == 5

    home = client.get("/api/home").json()
    assert home["connected"] and home["has_accounts"]
    assert abs(home["net_worth"] - (3610.22 + 11210.40 - 1284.31 + 61377.05 + 27527.80 - 18130.66)) < 0.01
    assert home["review_count"] >= 1

    # categorization
    tx = client.get("/api/transactions", params={"q": "corner cafe"}).json()["items"]
    assert tx and all(t["category"] == "Coffee shops" for t in tx)
    assert tx[0]["payee"] == "Corner Cafe"
    for desc, cat in [("trader joe", "Groceries"), ("autopay", "Credit card payment"), ("payroll", "Paycheck"),
                      ("netflix", "Subscriptions"), ("verizon", "Phone & internet"), ("geico", "Insurance"),
                      ("transfer to savings", "Transfer"), ("shell", "Gas")]:
        items = client.get("/api/transactions", params={"q": desc}).json()["items"]
        assert items, desc
        assert {t["category"] for t in items} == {cat}, (desc, {t["category"] for t in items})

    review = client.get("/api/transactions", params={"filter": "review"}).json()["items"]
    mystery = next(t for t in review if "Mystery" in t["payee"])
    cats = {c["name"]: c["id"] for c in client.get("/api/categories").json()}
    r = client.patch(f"/api/transactions/{mystery['id']}", json={"category_id": cats["Shopping"]}).json()
    assert r["transaction"]["category"] == "Shopping"
    assert r["suggest_rule"]["match"] == mystery["payee"]
    r = client.post("/api/rules", json={"match": "blick", "category_id": cats["Entertainment"]}).json()
    assert r["updated"] > 0
    items = client.get("/api/transactions", params={"q": "blick"}).json()["items"]
    assert {t["category"] for t in items} == {"Entertainment"}

    # budgets
    assert client.post("/api/budgets/suggest", json={"apply": True}).json()["suggested"] > 5
    b = client.get("/api/budgets").json()
    assert b["has_budgets"] and b["total_budget"] > 0
    names = {c["name"] for c in b["categories"]}
    assert "Groceries" in names and "Transfer" not in names and "Paycheck" not in names
    client.put("/api/budgets", json={"category_id": cats["Groceries"], "amount": 650})
    g = next(c for c in client.get("/api/budgets").json()["categories"] if c["name"] == "Groceries")
    assert g["budget"] == 650

    # recurring
    rec = client.get("/api/recurring").json()["items"]
    payees = {r["payee"] for r in rec}
    assert any("Netflix" in p for p in payees), payees
    assert any("Spotify" in p for p in payees), payees
    assert not any("Corner Cafe" == p for p in payees)
    assert not any("Payroll" in p for p in payees)

    acc = client.get("/api/accounts").json()
    types = {a["name"]: a["type"] for a in acc["accounts"]}
    assert types["Sapphire Preferred ...8820"] == "credit"
    assert types["401(k) Plan"] == "investment"
    assert types["Auto Loan"] == "loan"
    assert types["Total Checking ...4417"] == "cash"

    # routine sync: one window, no duplicates
    before = len(fake_simplefin.REQUESTS)
    r = client.post("/api/sync", json={}).json()
    assert r["ok"] and r["new"] == 0, r
    assert len(fake_simplefin.REQUESTS) == before + 1

    assert client.get("/api/export.csv").text.startswith("date,merchant")

    # sign out
    client.post("/api/logout")
    client.cookies.clear()
    assert client.get("/api/home").status_code == 401
    assert client.post("/api/login", json={"password": "nope"}).status_code == 401
    assert client.post("/api/login", json={"password": "correct horse"}).status_code == 200
    assert client.get("/api/home").status_code == 200


def test_clean_payee():
    from finance.app.categorize import clean_payee
    assert clean_payee("SQ *CORNER CAFE PORTLAND OR") == "Corner Cafe"
    assert clean_payee("TRADER JOE S #552 PORTLAND OR") == "Trader Joe's"
    assert clean_payee("AMAZON MKTPL*2K4L19") == "Amazon Marketplace"
    assert clean_payee("x", "Netflix") == "Netflix"


def test_manual_loan(client):
    import datetime as dt
    from finance.app import db, loans
    client.post("/api/login", json={"password": "correct horse"})
    nw_before = client.get("/api/accounts").json()["net_worth"]
    as_of = (dt.date.today() - dt.timedelta(days=75)).isoformat()
    r = client.post("/api/manual", json={"name": "Solar loan", "org": "Sungage Financial", "type": "loan",
                                         "balance": "18,000", "as_of": as_of, "apr": "4.99",
                                         "payment_match": "sungage", "make_rule": True, "end_month": "2041-06",
                                         "payment_amount": "187.42"})
    assert r.status_code == 200, r.text
    aid = r.json()["id"]

    # its payments got the Loan payments category through the rule
    items = client.get("/api/transactions", params={"q": "sungage"}).json()["items"]
    assert items and {t["category"] for t in items} == {"Loan payments"}

    d = client.get("/api/manual/details", params={"id": aid}).json()
    est, proj = d["estimate"], d["projection"]
    assert len(est["payments"]) >= 4
    regular = [p for p in est["payments"] if p["amount"] == 187.42]
    extras = [p for p in est["payments"] if p["amount"] == 100]
    assert regular and extras
    assert all(p["regular"] == 187.42 and p["extra"] == 0 for p in regular)
    assert all(p["regular"] == 0 and p["extra"] == 100 and p["interest"] == 0 for p in extras)
    assert est["extra_since_statement"] == 100 * len(extras)
    # check the math independently: daily interest; the regular payment pays interest first,
    # anything above it goes straight to principal
    principal, accrued = 18000.0, 0.0
    pays = {}
    for p in est["payments"]:
        pays.setdefault(p["date"], []).append(p["amount"])
    day = dt.date.fromisoformat(as_of)
    while day < dt.date.today():
        day += dt.timedelta(days=1)
        accrued += principal * 0.0499 / 365
        for amt in pays.get(day.isoformat(), []):
            if amt == 187.42:
                ti = min(amt, accrued); accrued -= ti; principal -= amt - ti
            else:
                principal -= amt
    assert abs(est["balance"] - (principal + accrued)) < 0.02
    assert est["balance"] < 18000 + 18000 * 0.0499 * 75 / 365
    assert proj["payment"] == 187.42
    assert proj["next_interest"] > 0 and proj["next_principal"] > 0
    assert abs(proj["next_interest"] + proj["next_principal"] - 187.42) < 0.02
    assert proj["payoff"] > dt.date.today().strftime("%Y-%m")
    assert proj["payment_for_end_date"] > 0
    # extra payments are noticed and shorten the loan
    assert proj["extra"] >= 66 and not proj["extra_planned"]
    assert proj["payoff_without_extra"] > proj["payoff"]
    assert proj["months_saved"] > 0 and proj["interest_saved"] > 0

    # it counts in net worth as debt
    acc = client.get("/api/accounts").json()
    loan = next(a for a in acc["accounts"] if a["id"] == aid)
    assert loan["manual"] == 1 and abs(loan["balance"] + est["balance"]) < 0.01
    assert abs(acc["net_worth"] - (nw_before - est["balance"])) < 0.02

    # a higher rate means a higher balance and more interest per payment
    client.post("/api/manual/rate", json={"id": aid, "apr": "8.5", "effective": as_of})
    d2 = client.get("/api/manual/details", params={"id": aid}).json()
    assert d2["estimate"]["balance"] > est["balance"]
    assert d2["projection"]["next_interest"] > proj["next_interest"]
    assert d2["estimate"]["apr"] == 8.5

    # a new statement balance resets the estimate
    client.post("/api/manual/balance", json={"id": aid, "balance": 17500, "as_of": dt.date.today().isoformat()})
    d3 = client.get("/api/manual/details", params={"id": aid}).json()
    assert d3["estimate"]["balance"] == 17500 and d3["days_since_statement"] == 0

    # bad input is refused with a clear message
    assert client.post("/api/manual/rate", json={"id": aid, "apr": "abc"}).status_code == 400
    assert client.post("/api/manual", json={"name": "", "balance": 5}).status_code == 400

    # a plain manual asset (e.g. a house) just uses the number you enter
    h = client.post("/api/manual", json={"name": "House", "type": "other", "balance": 400000}).json()["id"]
    assert next(a for a in client.get("/api/accounts").json()["accounts"] if a["id"] == h)["balance"] == 400000

    # SimpleFIN syncs leave manual accounts alone, and deleting removes them
    assert client.post("/api/sync", json={}).json()["ok"]
    assert any(a["id"] == aid for a in client.get("/api/accounts").json()["accounts"])
    assert client.post("/api/manual/delete", json={"id": aid}).status_code == 200
    assert client.post("/api/manual/delete", json={"id": "ACT-chk"}).status_code == 400
    assert not any(a["id"] == aid for a in client.get("/api/accounts").json()["accounts"])


def test_combined_payment_and_planned_extra(client):
    import datetime as dt
    client.post("/api/login", json={"password": "correct horse"})
    as_of = (dt.date.today() - dt.timedelta(days=100)).isoformat()
    # the bank shows one $245.10 payment a month; the regular payment is $200, so $45.10 is extra
    aid = client.post("/api/manual", json={"name": "Student loan", "type": "loan", "balance": 9000, "as_of": as_of,
                                           "apr": 5.5, "payment_match": "launch servicing",
                                           "payment_amount": 200}).json()["id"]
    d = client.get("/api/manual/details", params={"id": aid}).json()
    assert d["estimate"]["payments"]
    assert all(p["regular"] == 200 and abs(p["extra"] - 45.10) < 0.001 for p in d["estimate"]["payments"])
    assert d["projection"]["payment"] == 200
    assert abs(d["projection"]["extra"] - 45.10) < 0.01
    assert d["projection"]["interest_saved"] > 0

    # a planned extra amount overrides what was detected
    client.patch(f"/api/accounts/{aid}", json={"extra_amount": "150"})
    p2 = client.get("/api/manual/details", params={"id": aid}).json()["projection"]
    assert p2["extra"] == 150 and p2["extra_planned"]
    assert p2["payoff"] < d["projection"]["payoff"]

    # payments with their own name always count fully as extra
    client.patch(f"/api/accounts/{aid}", json={"extra_amount": "", "payment_amount": "", "extra_match": "launch servicing"})
    p3 = client.get("/api/manual/details", params={"id": aid}).json()
    assert all(p["regular"] == 0 and p["extra"] == 245.10 for p in p3["estimate"]["payments"])
    client.post("/api/manual/delete", json={"id": aid})
