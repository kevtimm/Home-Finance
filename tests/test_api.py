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
