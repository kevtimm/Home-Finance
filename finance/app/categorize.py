"""Merchant name cleanup and automatic categorization.

Order of precedence for a new transaction:
  1. your rules (Settings > Rules, or "Make rule" in the app)
  2. history: how you categorized this merchant before
  3. built-in keywords below
"""
import re

from . import db

_PREFIXES = re.compile(
    r"^(sq \*|sq\*|tst\* ?|tst \*|pos (debit|purchase)? ?|debit card purchase ?|purchase authorized on \d\d/\d\d ?|"
    r"checkcard \d+ ?|ach (debit|credit) ?|pp\*|paypal \*|sp \* ?|sp\*|dd \*|in \*|py \*)",
    re.I,
)
_PHONE = re.compile(r"\b\d{3}[-. ]\d{3}[-. ]\d{4}\b")
_CODE = re.compile(r"\*?\b(?=[A-Z]*\d)(?=\d*[A-Z])[A-Z0-9]{5,}\b", re.I)   # reference codes like 2K4L19
_NOISE = re.compile(r"(#\s?\d+|\b\d{4,}\b|x{2,}\d+|\*+\d*|\bref\b.*$|\bcard \d+.*$)", re.I)
_STATE = (r"(A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|"
          r"UT|V[AT]|W[AIVY])")
# "... PORTLAND OR" / "... SAN JOSE CA": drop the city (one word, or two with a common first word) and state
_CITY_STATE = re.compile(r"(\s+(SAN|LOS|LAS|NEW|ST|SANTA|FORT|FT|EL|SALT|PALO|MOUNTAIN|WEST|EAST|NORTH|SOUTH|LA|"
                         r"DES|BATON|COLORADO|GRAND|KANSAS|OKLAHOMA|JERSEY))?\s+[A-Z][A-Za-z.]+\s+" + _STATE + r"$", re.I)


def clean_payee(description: str, payee: str | None = None) -> str:
    """Turn 'SQ *CORNER CAFE #123 PORTLAND OR' into 'Corner Cafe'."""
    s = (payee or "").strip() or (description or "").strip()
    s = _PREFIXES.sub("", s)
    s, phones = _PHONE.subn(" ", s)
    if phones:
        s = re.sub(r"\s+" + _STATE + r"$", "", s.strip())
    s = _CODE.sub(" ", s)
    s = _NOISE.sub(" ", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" -*.,")
    if len(s.split()) >= 3:
        s = _CITY_STATE.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" -*.,")
    if not s:
        s = (description or "Unknown").strip()
    if s.isupper() or s.islower():
        s = " ".join(w if len(w) <= 3 and w.isupper() and w in ("ATM", "ACH", "CVS", "BP", "USA", "AT&T") else w.capitalize()
                     for w in s.split())
    s = re.sub(r"\bmktpl(ace)?\b", "Marketplace", s, flags=re.I)
    s = re.sub(r"\b(\w+) [Ss]\b", r"\1's", s)   # "TRADER JOE S" -> "Trader Joe's"
    return s[:60]


# keyword (lowercase substring) -> category name
KEYWORDS = [
    # transfers first so they never count as spending
    (("payment thank you", "payment - thank you", "automatic payment", "payment received", "autopay", "auto pay", "credit card payment", "card payment", "epay", "applecard gsbank"),
     "Credit card payment"),
    (("online transfer", "transfer to", "transfer from", "xfer", "internal transfer", "savings transfer"), "Transfer"),
    (("payroll", "direct dep", "dir dep", "salary"), "Paycheck"),
    (("interest paid", "interest payment", "dividend", "cashback", "cash back reward"), "Other income"),
    (("trader joe", "whole foods", "kroger", "safeway", "aldi", "publix", "wegmans", "h-e-b", "heb ", "albertsons",
      "food lion", "giant eagle", "sprouts", "meijer", "hy-vee", "winco", "grocery", "market basket", "stop & shop",
      "ralphs", "vons", "fred meyer", "harris teeter"), "Groceries"),
    (("starbucks", "dunkin", "peet", "dutch bros", "coffee", "cafe", "espresso", "tim hortons"), "Coffee shops"),
    (("doordash", "uber eats", "ubereats", "grubhub", "mcdonald", "chipotle", "chick-fil-a", "taco bell", "wendy",
      "burger", "pizza", "domino", "subway", "panera", "restaurant", "grill", "kitchen", "sushi", "diner", "bar & ",
      "tavern", "brewing", "sonic drive", "five guys", "shake shack", "panda express", "postmates"), "Dining out"),
    (("shell", "chevron", "exxon", "mobil", "speedway", "marathon petro", "sunoco", "valero", "circle k", "wawa",
      "sheetz", "quiktrip", "qt ", "arco", "costco gas", "fuel", "gas station", " 76 "), "Gas"),
    (("uber", "lyft", "parking", "toll", "transit", "metro", "amtrak", "clipper", "e-zpass", "ezpass", "park mobile",
      "parkmobile"), "Transportation"),
    (("netflix", "spotify", "hulu", "disney plus", "disney+", "hbo", "max.com", "youtube premium", "youtubepremium",
      "apple.com/bill", "icloud", "google storage", "google one", "paramount", "peacock", "audible", "patreon",
      "chatgpt", "openai", "claude.ai", "anthropic", "adobe", "dropbox", "microsoft 365", "nytimes", "siriusxm"),
     "Subscriptions"),
    (("verizon", "at&t", "att*", "t-mobile", "tmobile", "comcast", "xfinity", "spectrum", "cox comm", "frontier",
      "google fi", "mint mobile", "visible", "starlink"), "Phone & internet"),
    (("electric", "pg&e", "pge", "edison", "duke energy", "con ed", "water", "sewer", "gas co", "energy", "power co",
      "utility", "utilities", "waste mgmt", "republic services"), "Utilities"),
    (("geico", "state farm", "progressive", "allstate", "insurance", "lemonade", "usaa ins", "liberty mutual"),
     "Insurance"),
    ((" rent ", "rent payment", "mortgage", "apartments", "property mgmt", "bilt"), "Rent & mortgage"),
    (("loan", "navient", "nelnet", "sallie mae", "mohela", "lending"), "Loan payments"),
    (("cvs", "walgreens", "rite aid", "pharmacy", "dental", "medical", "clinic", "hospital", "doctor", "optometr",
      "kaiser", "labcorp", "quest diag"), "Health"),
    (("salon", "barber", "spa ", "ulta", "sephora", "nail"), "Personal care"),
    (("home depot", "lowe's", "lowes", "ikea", "wayfair", "ace hardware", "menards", "bed bath"), "Home"),
    (("petco", "petsmart", "chewy", "veterinar", "vet clinic"), "Pets"),
    (("airline", "airlines", "delta air", "united air", "southwest", "american air", "jetblue", "alaska air", "hotel",
      "marriott", "hilton", "hyatt", "airbnb", "vrbo", "expedia", "booking.com"), "Travel"),
    (("amc ", "regal", "cinema", "theater", "theatre", "ticketmaster", "steam", "playstation", "xbox", "nintendo",
      "stubhub", "bowling"), "Entertainment"),
    (("amazon", "amzn", "target", "walmart", "costco", "best buy", "etsy", "ebay", "apple store", "tj maxx",
      "marshalls", "old navy", "nike", "kohl", "macy", "nordstrom", "dollar tree", "dollar general"), "Shopping"),
    (("donation", "charity", "gofundme", "red cross"), "Gifts & donations"),
    (("overdraft", "service fee", "monthly fee", "atm fee", "late fee", "foreign transaction"), "Fees"),
]


def keyword_category(text: str):
    t = f" {text.lower()} "
    for words, cat in KEYWORDS:
        if any(w in t for w in words):
            return cat
    return None


def rule_category(text: str, rules=None):
    t = text.lower()
    rules = rules if rules is not None else db.q("SELECT match, category_id FROM rules ORDER BY length(match) DESC")
    for r in rules:
        if r["match"].lower() in t:
            return r["category_id"]
    return None


def history_category(payee: str):
    """The category you most often chose for this merchant."""
    r = db.q1(
        "SELECT category_id, COUNT(*) n FROM transactions WHERE payee=? AND category_source='user' "
        "AND category_id IS NOT NULL GROUP BY category_id ORDER BY n DESC LIMIT 1",
        (payee,),
    )
    return r["category_id"] if r else None


def categorize(description: str, payee: str, amount: float, rules=None):
    """Return (category_id, source) or (None, None)."""
    text = f"{payee} {description}"
    cid = rule_category(text, rules)
    if cid:
        return cid, "rule"
    cid = history_category(payee)
    if cid:
        return cid, "history"
    name = keyword_category(text)
    if name:
        # a refund from a store is still that store's category; positive payroll etc. is income
        if name in ("Paycheck", "Other income") and amount < 0:
            name = None
        if name:
            return db.category_id(name), "auto"
    return None, None


def apply_rule_to_existing(match: str, category_id: int) -> int:
    """Apply a new rule to past transactions you haven't set by hand."""
    like = f"%{match.lower()}%"
    cur = db.run(
        "UPDATE transactions SET category_id=?, category_source='rule' "
        "WHERE (lower(payee) LIKE ? OR lower(description) LIKE ?) AND coalesce(category_source,'') != 'user'",
        (category_id, like, like),
    )
    return cur.rowcount
