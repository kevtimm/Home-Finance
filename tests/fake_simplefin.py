"""A stand-in SimpleFIN Bridge with a year of made-up data, for local testing.

    python -m uvicorn tests.fake_simplefin:app --port 8790
    setup token: base64("http://127.0.0.1:8790/claim")
"""
import base64
import datetime as dt
import random
import time

from fastapi import FastAPI, Request, Response

app = FastAPI()
USER, PASS = "demo", "demo-pass"
BASE = "http://127.0.0.1:8790"


def setup_token(base=BASE):
    return base64.b64encode(f"{base}/claim".encode()).decode()


@app.post("/claim")
def claim():
    host = BASE.split("://", 1)[1]
    return Response(f"http://{USER}:{PASS}@{host}/simplefin", media_type="text/plain")


def _ts(d: dt.date, hour=12):
    return int(dt.datetime(d.year, d.month, d.day, hour).timestamp())


def build(seed=7):
    rnd = random.Random(seed)
    today = dt.date.today()
    start = today - dt.timedelta(days=380)
    chk, sav, card, k401, auto = [], [], [], [], []
    n = 0

    def tx(lst, d, amt, desc, pending=False):
        nonlocal n
        n += 1
        lst.append({"id": f"T{n:05d}", "posted": 0 if pending else _ts(d), "transacted_at": _ts(d),
                    "amount": f"{amt:.2f}", "description": desc, "pending": pending})

    d = start
    while d <= today:
        if d.weekday() == 4 and (d - start).days % 14 < 7:
            tx(chk, d, 2740.00, "ACME CORP PAYROLL DIRECT DEP")
        if d.day == 1:
            tx(chk, d, -1850.00, "ZELLE PAYMENT TO OAKWOOD PROPERTY MGMT RENT")
            tx(chk, d, -400.00, "ONLINE TRANSFER TO SAVINGS XXXXXX0932")
            tx(sav, d, 400.00, "ONLINE TRANSFER FROM CHECKING")
        if d.day == 5:
            tx(chk, d, -412.37, "CAPITAL ONE AUTO LOAN PAYMENT")
            tx(auto, d, 412.37, "PAYMENT RECEIVED")
        if d.day == 10:
            tx(card, d, -92.14, "VERIZON WIRELESS PAYMENTS 800-922-0204 FL")
        if d.day == 14:
            tx(chk, d, -245.10, "LAUNCH SERVICING STUDENT LN PMT")
        if d.day == 22:
            tx(chk, d, -187.42, "SUNGAGE FINANCIAL ACH PMT")
        if d.day == 26:
            tx(chk, d, -100.00, "SUNGAGE FINANCIAL ACH PMT")   # extra toward principal
        if d.day == 12:
            tx(card, d, -19.99, "SPOTIFY USA 877-778-1161 NY")
        if d.day == 15:
            tx(card, d, -15.49, "NETFLIX.COM LOS GATOS CA")
            tx(chk, d, -rnd.uniform(95, 160), "PORTLAND GENERAL ELECTRIC")
        if d.day == 18:
            tx(card, d, -138.00, "GEICO *AUTO 800-841-3000 DC")
        if d.day == 20:
            tx(chk, d, -1600.00, "CHASE CREDIT CRD AUTOPAY")
            tx(card, d, 1600.00, "AUTOMATIC PAYMENT - THANK YOU")
        if d.day == 28:
            tx(sav, d, 38.12, "INTEREST PAYMENT")
        if d.weekday() in (5, 1):
            tx(card, d, -rnd.uniform(55, 140), rnd.choice(["TRADER JOE S #552 PORTLAND OR", "SAFEWAY #1234 PORTLAND OR",
                                                          "NEW SEASONS MARKET"]))
        if rnd.random() < 0.35:
            tx(card, d, -rnd.uniform(4.5, 8.5), "SQ *CORNER CAFE PORTLAND OR")
        if rnd.random() < 0.25:
            tx(card, d, -rnd.uniform(18, 75), rnd.choice(["DOORDASH*THAI BASIL", "CHIPOTLE 2231", "TST* LARDO",
                                                         "PIZZA SCHMIZZA", "BURGERVILLE #12"]))
        if rnd.random() < 0.12:
            tx(card, d, -rnd.uniform(35, 60), rnd.choice(["SHELL OIL 57444", "CHEVRON 0091234", "ARCO #82711"]))
        if rnd.random() < 0.18:
            tx(card, d, -rnd.uniform(12, 120), rnd.choice(["AMAZON MKTPL*2K4L19", "TARGET 00012345", "HOME DEPOT #4002",
                                                          "REI #11 PORTLAND", "BLICK ART MATERIALS"]))
        if rnd.random() < 0.04:
            tx(card, d, -rnd.uniform(15, 45), "REGAL CINEMAS FOX TOWER")
        d += dt.timedelta(days=1)

    tx(card, today, -14.75, "SQ *CORNER CAFE PORTLAND OR", pending=True)
    tx(card, today, -63.18, "AMAZON MKTPL*9Q1Z55", pending=True)
    tx(card, today - dt.timedelta(days=1), -28.40, "MYSTERY MERCHANT 4411")
    now = int(time.time())
    return [
        {"org": {"name": "Chase", "domain": "chase.com"}, "id": "ACT-chk", "name": "Total Checking ...4417",
         "currency": "USD", "balance": "3610.22", "available-balance": "3610.22", "balance-date": now,
         "transactions": chk},
        {"org": {"name": "Ally Bank"}, "id": "ACT-sav", "name": "Online Savings ...0932", "currency": "USD",
         "balance": "11210.40", "balance-date": now, "transactions": sav},
        {"org": {"name": "Chase", "domain": "chase.com"}, "id": "ACT-card", "name": "Sapphire Preferred ...8820",
         "currency": "USD", "balance": "-1284.31", "balance-date": now, "transactions": card},
        {"org": {"name": "Fidelity"}, "id": "ACT-401k", "name": "401(k) Plan", "currency": "USD",
         "balance": "61377.05", "balance-date": now, "transactions": []},
        {"org": {"name": "Vanguard"}, "id": "ACT-brk", "name": "Brokerage Account", "currency": "USD",
         "balance": "27527.80", "balance-date": now, "transactions": []},
        {"org": {"name": "Capital One"}, "id": "ACT-auto", "name": "Auto Loan", "currency": "USD",
         "balance": "-18130.66", "balance-date": now, "transactions": auto},
    ]


DATA = build()
REQUESTS = []


@app.get("/simplefin/accounts")
def accounts(request: Request):
    auth = request.headers.get("authorization", "")
    if auth != "Basic " + base64.b64encode(f"{USER}:{PASS}".encode()).decode():
        return Response(status_code=403)
    start = int(request.query_params.get("start-date", 0))
    end = int(request.query_params.get("end-date", 2**40))
    assert end - start <= 90 * 86400 + 1, "window too large"
    REQUESTS.append((start, end))
    out = []
    for a in DATA:
        b = dict(a)
        b["transactions"] = [t for t in a["transactions"] if start <= (t["posted"] or t["transacted_at"]) < end]
        out.append(b)
    return {"errors": [], "accounts": out}
