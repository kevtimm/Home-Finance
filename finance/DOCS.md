# Finance

A budgeting app for your phone that runs on your Home Assistant. Your
transactions, budgets and history are stored on your Home Assistant in
`/data` and are included in Home Assistant backups.

## First-time setup

1. **Start the add-on** and turn on **Start on boot** and **Watchdog**.
2. **Open it once from your phone's browser** at
   `http://<your-home-assistant-ip>:8099` (for example `http://192.168.1.20:8099`).
   You'll be asked to create a password. Use something strong: this is your
   financial data.
3. **Connect your banks with SimpleFIN**
   - Sign up at <https://beta-bridge.simplefin.org> (about $15 a year).
   - Connect your banks there. Your bank logins stay with SimpleFIN.
   - Choose **New connection → Setup token** and copy the token.
   - In the app, go to **Settings** (gear icon on Home) → paste the token →
     **Connect and sync**. The first sync pulls a year of history and can take a minute.
4. **Add it to your iPhone home screen**: in Safari, tap **Share → Add to Home
   Screen**. It opens full screen, like a regular app.

You can also open it from the Home Assistant sidebar (**Finance**). There you're
already signed in through Home Assistant, so it won't ask for the app password.

## Using it away from home (Tailscale)

1. Install the **Tailscale** add-on in Home Assistant (Settings → Add-ons →
   Add-on store) and sign in.
2. Install the **Tailscale** app on your iPhone and sign in with the same account.
3. Use your Home Assistant's Tailscale address instead of the home IP, e.g.
   `http://homeassistant:8099` or `http://100.x.y.z:8099`. Add *that* address to
   your home screen so the icon works everywhere.

## Accounts SimpleFIN can't connect

On **Accounts**, tap **Add → Add an account by hand**.

- **Loans:** enter the amount owed and date from your latest statement, the
  interest rate, and a word from how the payment appears in your checking account
  (for example `sungage`). The app estimates today's balance by adding daily
  interest and subtracting each payment it finds. Payments pay interest first,
  then principal.
- **Extra toward principal:** enter your **regular monthly payment** (Payment details).
  Anything you pay above it in a month, as a separate payment or one bigger payment,
  goes straight to principal. If extra payments have their own name in checking, add it
  under **Extra payments show up as**. The loan shows your payoff date with and without
  the extra, and the interest you save.
- **Rate changes:** open the loan → **Interest rate → Change**, and enter the new
  rate with the date it started.
- **Stay accurate:** every so often, tap **Update balance from a statement**. The
  estimate starts fresh from that balance.
- **Other things** (house, car, an account SimpleFIN can't reach): pick the type and
  enter the value. Update it whenever you like.

## Options

| Option | What it does |
| --- | --- |
| `sync_interval_hours` | How often to pull new transactions (1–24, default 6). SimpleFIN allows about 24 requests a day. |

## How it works

- **Categories** are set automatically: your rules first, then how you
  categorized that merchant before, then built-in keywords. Change one and
  the app offers to make a rule.
- **Budgets** are monthly. A budget applies to that month and every month after
  until you change it. **Suggest** fills them in from your last 3 months.
- **Recurring bills** are detected from charges that repeat on a schedule
  (weekly, every 2 weeks, monthly, quarterly, yearly).
- **Transfers** and **credit card payments** don't count as spending.
- **Net worth** is tracked once a day from your account balances.

## Privacy

- Data lives in this add-on's `/data` folder on your Home Assistant.
- The SimpleFIN access key is stored encrypted, so it isn't readable in plain text.
- The only outside connection is to SimpleFIN, to pull transactions.
- No analytics, no tracking, and no calls to any other service.

## Troubleshooting

- **"SimpleFIN rejected the connection"**: the connection was revoked or expired.
  Create a new setup token in SimpleFIN and use **Settings → Use a new setup token**.
- **A bank shows an error in Sync history**: it usually needs you to re-authenticate
  that bank on the SimpleFIN website.
- **Forgot the app password**: open the app from the Home Assistant sidebar
  (no password needed there) → Settings → Reset app password.
