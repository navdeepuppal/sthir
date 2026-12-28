# NSE Watchlist: free setup (about 10 minutes, a browser is enough)

1. Sign up at github.com (free).
2. Create a new **public** repository, e.g. `watchlist`, with "Add a README" ticked.
3. In the repository: **Add file > Upload files**. Upload `index.html` and `update.py`. Commit.
4. **Settings > Pages > Source: GitHub Actions**.
5. **Add file > Create new file**. Type the name `.github/workflows/update.yml` exactly,
   paste the contents of `update.yml`, commit. This starts a first run automatically.
6. **Actions** tab > **Update stock data** > **Run workflow**. Tick the weekly box the first time.
   It can take several minutes.
7. Open `https://YOUR-USERNAME.github.io/watchlist/`, then Share > **Add to Home Screen**.

Updates: weekdays about 4:45 PM IST, weekly report Sunday about 9 AM IST.
GitHub may start scheduled jobs late.

Your watchlist is stored only in your browser. Use "Back up or restore my list" to copy it.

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
