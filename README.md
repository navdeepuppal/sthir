# NSE Watchlist: free setup (about 10 minutes, a browser is enough)

1. Sign up at github.com (free).
2. Create a new **public** repository, e.g. `watchlist`, with "Add a README" ticked.
3. In the repository: **Add file > Upload files**. Upload `index.html` and `update.py`. Commit.
4. **Settings > Pages > Source: GitHub Actions**.
5. **Add file > Create new file**. Type the name `.github/workflows/update.yml` exactly,
   paste the contents of `update.yml`, commit. This starts a first run automatically.
6. **Actions** tab > **Update stock data** > **Run workflow**. It can take several minutes.
7. Open `https://YOUR-USERNAME.github.io/watchlist/`, then Share > **Add to Home Screen**.

Updates: weekdays about 4:45 PM IST, Telegram list Sunday about 9 AM IST.
GitHub may start scheduled jobs late.

Watchlist sync: in the app, open Settings (bell) > Sync across devices. The synced list is saved as `watchlist.json`
in your public repository. Devices without a token (and incognito) can see it but changes stay on that device.

## Trades
Tap a stock > Add trade. Open Menu > Trades for profit and loss. A bought stock moves to "Trades already taken"
and returns to the top when it is 3% or more below your average, or when it is CHEAP again after RSI reached 60
since your last buy (a new swing down). Synced trades are encrypted with your passcode.
Prices refresh hourly during Indian market hours and after the close. They are not live quotes.

## How the rating works
Score = 45% RSI + 25% position within Bollinger Bands + 20% share of EMA 9/20/50 the price is above
+ 10% MACD above signal. 30 or less is CHEAP, 70 or more is COSTLY, otherwise FAIR.
Overrides: RSI above 70 is always COSTLY; RSI below 30 with price under EMA 9 and 20 is always CHEAP.

## Telegram list
Add `notify.py` next to `update.py`, then tap the bell in the app and follow the steps.
Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, and optionally WATCHLIST.
To send one immediately: Actions > Update stock data > Run workflow > tick "Send the Telegram list now".
The list has your CHEAP stocks (if you set WATCHLIST) and up to 10 liquid NSE shares/ETFs becoming cheap
(score fell over 5 trading days and is now 45 or less).

The Weekly Report tab shows watchlist status changes (for example CHEAP → COSTLY) and when the message was sent.

## If something goes wrong
- A red run in Actions: open it to see why. The site keeps the last good data. Run it again later.
- "No symbol list available": NSE refused GitHub's server. Run again later.
- If GitHub emails that the schedule was disabled, open Actions and enable it.

Yahoo Finance access via `yfinance` is unofficial and for personal use. It can change or stop.
