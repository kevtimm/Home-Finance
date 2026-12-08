# Notes for working on this repo

Home Finance is a personal budgeting app (a Monarch replacement) that runs as a
**Home Assistant add-on** on a Home Assistant Green (aarch64) and is used on an
**iPhone** as a home-screen web app. The owner isn't a developer: they describe
changes in plain English, review screenshots, and tap **Update** in Home Assistant.
Explain things in plain language and show screenshots of UI changes before shipping.

## How it fits together

- `repository.yaml`: add-on repository manifest (Home Assistant reads it from this public repo).
- `finance/`: the add-on. `config.yaml` (version, ports, options), `build.yaml`
  (base images), `Dockerfile`, `run.sh`, `DOCS.md` (shown in HA's Documentation tab),
  `CHANGELOG.md`, `translations/en.yaml`.
- `finance/app/`: Python backend, FastAPI + SQLite (stdlib `sqlite3`, no ORM).
  - `main.py`: all HTTP routes under `/api/*`, auth middleware, background sync scheduler, static serving.
  - `db.py`: schema (`CREATE TABLE IF NOT EXISTS`), default categories, tiny query helpers.
  - `simplefin.py`: SimpleFIN claim, fetch, ingest, sync. Access URL is Fernet-encrypted in `settings`.
  - `categorize.py`: merchant-name cleanup (`clean_payee`) and auto-categorization.
  - `insights.py`: budgets, cash flow, recurring-bill detection, net worth history.
  - `auth.py`: password (PBKDF2) and signed session cookie.
  - `loans.py`: manual accounts; loan balance estimates (statement balance + daily interest at the
    rate in effect, minus payments matched in transactions) and payoff projections. A month's
    payments above `payment_amount`, or any matching `extra_match`, go entirely to principal.
  - `static/`: the phone app. Plain JS (`app.js`), `styles.css`, `index.html`, `sw.js`,
    manifest, icons. **No build step and no npm**: edit the files directly.
- `tests/`: `test_api.py` runs the full flow against `fake_simplefin.py`, a fake
  SimpleFIN Bridge serving a year of made-up transactions.

Data lives in `/data` in the container (`DATA_DIR` env): `finance.db`, `secret.key`,
and `options.json` (written by Home Assistant from the add-on options).

## Rules that matter

- **Relative URLs only** in the frontend (`api/home`, never `/api/home`). Home Assistant's
  sidebar (ingress) serves the app under a path prefix.
- **Never cache `/api/*`** (service worker skips it; server sends `no-store`).
- **No outside requests** from the app: no CDNs, Google Fonts, analytics. The only
  outbound connection is to SimpleFIN. Privacy is the point of this app.
- **Auth:** requests from `172.30.32.2` (HA ingress proxy) skip the app password.
  That's why uvicorn runs with `--no-proxy-headers`: don't remove it, or `X-Forwarded-For`
  could spoof that address.
- **SimpleFIN limits:** about 24 requests/day, and at most 90 days per request
  (we use 85-day windows). First sync pulls 365 days, routine syncs 14. Plain http
  setup tokens are only accepted when `FINANCE_ALLOW_HTTP=1` (tests only).
- **Money signs:** negative = money out. Debts (credit, loan) count negative in net worth
  even if a bank reports them positive (`insights._signed`).
- **Category groups:** `income`, `fixed`, `flexible`, `transfer`. `transfer` (Transfer,
  Credit card payment) is excluded from spending and income everywhere.
- **Category precedence:** user rules → the user's past choice for that merchant
  (`category_source='user'`) → built-in `KEYWORDS`. Never overwrite a transaction the
  user set by hand (`category_source='user'`).
- **Schema changes:** the DB on the device already has data. Add columns with
  `ALTER TABLE ... ADD COLUMN` guarded in `db.init()`. Never drop or recreate tables.
- Keep the UI consistent with `styles.css` tokens (light + dark via `prefers-color-scheme`),
  44px minimum touch targets, real `<button>`/`<a>` elements, bottom sheets via `openSheet()`.

## Test before shipping

```
pip install -r finance/requirements.txt pytest
python -m pytest -q tests
```

Run it locally with fake data (port 8790 must be free, or the tests can't start the fake bank):

```
export DATA_DIR=/tmp/fin FINANCE_ALLOW_HTTP=1 FINANCE_NO_SCHEDULER=1
python -m uvicorn tests.fake_simplefin:app --port 8790 &
python -m uvicorn finance.app.main:app --port 8099 --no-proxy-headers &
python -c "from tests.fake_simplefin import setup_token; print(setup_token())"
```

Open `http://127.0.0.1:8099`, create a password, paste the token in Settings. For UI
changes, screenshot with Playwright using `devices['iPhone 15']` in light and dark mode,
check the console for errors, and show the owner before pushing. Add or extend tests in
`tests/test_api.py` for backend changes.

`docker build` of the real Home Assistant base image may be blocked in cloud sessions;
building with `--build-arg BUILD_FROM=python:3.12-alpine3.20` is a good stand-in check
for Dockerfile and dependency changes.

## Shipping an update

1. Make the change and run the tests.
2. Bump `version` in `finance/config.yaml` (e.g. `0.1.0` → `0.1.1` for fixes, `0.2.0` for features).
   **Without a version bump, Home Assistant won't offer the update.**
3. Add a plain-English line to `finance/CHANGELOG.md` (the owner sees it in Home Assistant).
4. Update `finance/DOCS.md` if how to use something changed.
5. Commit and push to `main`.
6. Tell the owner: Settings → Add-ons → Finance → **Update** (check "Create backup
   before updating"). If it doesn't appear: Add-on Store → ⋮ → Check for updates.
   The Green rebuilds the image locally, which takes 5–15 minutes. On the phone, close
   and reopen the app if it still shows the old version.

## Ideas the owner may ask for

Not built yet: split transactions, manual/cash transactions (manual *accounts* exist), savings goals, investment
holdings, separate partner logins, spending trend charts, Home Assistant sensors
(e.g. "budget left"), large-charge alerts.
