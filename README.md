# NSE Watchlist: free setup (about 10 minutes, a browser is enough)

1. Sign up at github.com (free).
2. Create a new **public** repository, e.g. `watchlist`, with "Add a README" ticked.
3. In the repository: **Add file > Upload files**. Upload `index.html`, `icon.png`, `update.py` and `notify.py`. Commit.
4. **Settings > Pages > Source: GitHub Actions**.
5. **Add file > Create new file**. Type the name `.github/workflows/main.yml` exactly,
   paste its contents, commit. This starts a first run automatically.
6. **Actions** tab > **Update stock data** > **Run workflow**. Tick the Telegram box to send the list at once.
   It can take several minutes.
7. Open `https://YOUR-USERNAME.github.io/watchlist/`, then Share > **Add to Home Screen**.

Updates: daily about 9 AM IST; the Telegram list goes out on Sunday.
GitHub may start scheduled jobs late.

## Same list on all devices
Tap "Sync across devices" at the bottom of the page, create a GitHub token with only the `gist` scope, and paste it on each device.
The list is kept in a secret Gist (unlisted: anyone with its link can read it).
On iPhone, the Home Screen app and Safari store data separately, so turn sync on in each one you use.
Add the same token as a repository secret `GIST_TOKEN` so the Telegram message uses this list.

## How the rating works
Score = 45% RSI + 25% position within Bollinger Bands + 20% share of EMA 9/20/50 the price is above
+ 10% MACD above signal. 30 or less is CHEAP, 70 or more is COSTLY, otherwise FAIR.
Overrides: RSI above 70 is always COSTLY; RSI below 30 with price under EMA 9 and 20 is always CHEAP.
Weekly report: stocks whose score fell over 5 trading days and is now 45 or less, cheapest first.

## If something goes wrong
- A red run in Actions: open it to see why. The site keeps the last good data. Run it again later.
- "No symbol list available": NSE refused GitHub's server. Run again later.
- If GitHub emails that the schedule was disabled, open Actions and enable it.

Yahoo Finance access via `yfinance` is unofficial and for personal use. It can change or stop.
