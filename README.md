# NSE Watchlist

A GitHub Pages app for market ratings, a watchlist, trades and a weekly Telegram report.
The watchlist, trades and Telegram details are stored in Supabase (storage only). GitHub Actions
refreshes prices and sends the report.

## Setup (once)

1. Enable GitHub Pages with **GitHub Actions** as the source.
2. In Supabase > **Project Settings > API Keys**, copy a **secret** key (`sb_secret_…`). In this repository add it under
   **Settings > Secrets and variables > Actions** as `SUPABASE_SECRET_KEY`. Never put it in a file.
3. In the app, tap the bell and save your BotFather token. To change it later, delete the row in the
   `telegram_settings` table in Supabase.

## Using the app

- **Home** is your watchlist. Tap a stock for details, a TradingView chart, or to add a trade.
- **Sell Opportunity** (on Home) lists held symbols that are costly and in profit; tap one to see each
  trade's gain and days held, and book profit.
- **Trades** shows profit and loss; **Book profits** appears on positions in profit.
- The weekly report (Sunday about 9 AM IST) lists the "Cheap now" stocks. To send it at once:
  **Actions > Send weekly watchlist report > Run workflow**.
- The site has no login: anyone who opens it can see and change the watchlist and trades.

**Menu > ETF List** reads a 100-ETF Google Sheet live and adds this app's rating. Gaps are filled from app data (*). If the sheet cannot be read, the app shows its own figures.

## Updating market data

The GitHub Actions workflow updates prices hourly on weekdays and publishes the Pages site. GitHub may start scheduled jobs late. If a run fails, open the repository's Actions tab and inspect the failed step.
The weekly report uses the latest published `data.json`, so the market-data workflow must have published the site at least once.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
