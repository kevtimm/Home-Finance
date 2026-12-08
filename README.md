# Home Finance

A personal budgeting app (a Monarch-style replacement) that runs as a Home Assistant
add-on and installs on an iPhone home screen. Bank data comes from
[SimpleFIN Bridge](https://beta-bridge.simplefin.org). Everything else is stored
locally on your Home Assistant.

**Screens:** Home (left to spend, net worth, cash flow, upcoming bills, transactions
that need a category), Transactions (search, filters, categories, notes, rules),
Budgets (monthly, fixed vs. flexible, suggestions from past spending),
Recurring bills, Accounts (net worth trend, rename, hide), Settings.

## Install on Home Assistant

1. Settings → Add-ons → Add-on store → ⋮ → **Repositories** → add this repo's URL.
2. Install **Finance**, start it, and follow the add-on's **Documentation** tab.

## Layout

```
repository.yaml          add-on repository manifest
finance/                 the add-on
  config.yaml            add-on settings (bump version here to ship an update)
  Dockerfile, run.sh
  app/                   Python backend (FastAPI + SQLite)
    main.py              HTTP API
    simplefin.py         SimpleFIN claim + sync
    categorize.py        merchant cleanup and auto-categories
    insights.py          budgets, cash flow, recurring, net worth
    auth.py              password + sessions
    static/              the phone app (plain JS, no build step)
tests/                   API tests with a fake SimpleFIN server
```

## Develop

```
pip install -r finance/requirements.txt pytest
python -m pytest tests
# run locally against fake bank data:
DATA_DIR=/tmp/fin FINANCE_ALLOW_HTTP=1 python -m uvicorn tests.fake_simplefin:app --port 8790 &
DATA_DIR=/tmp/fin FINANCE_ALLOW_HTTP=1 python -m uvicorn finance.app.main:app --port 8099
# open http://localhost:8099, set a password, then paste this setup token in Settings:
python -c "from tests.fake_simplefin import setup_token; print(setup_token())"
```

To ship a change: edit, bump `version` in `finance/config.yaml`, add a line to
`finance/CHANGELOG.md`, push. Home Assistant will offer the update.
