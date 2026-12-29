# NSE Watchlist

A GitHub Pages app for market ratings, a watchlist, trades and a weekly Telegram report.
The watchlist, trades and Telegram details are stored in Supabase (storage only). GitHub Actions
refreshes prices and sends the report.

## Setup (once)

1. Enable GitHub Pages with **GitHub Actions** as the source.
2. In Supabase > **Project Settings > API Keys**, copy a **secret** key (`sb_secret_…`). In this repository add it under
   **Settings > Secrets and variables > Actions** as `SUPABASE_SECRET_KEY`. Never put it in a file.
3. In the app, tap the notification button and save your BotFather token. To change it later, delete the row in the
   `telegram_settings` table in Supabase.

## Using the app

- **Dashboard > Stocks** shows stocks added from **Good Stocks** that are cheap, at a swing low (close within 3% of
  the lowest low of 20 sessions) or breaking out (close within 2% of the all-time high).
- **Dashboard > ETF** is the ETF watchlist, rated cheap, fair or costly. Tap one for details or to add a trade.
- **Dashboard > Sell Opportunity** lists held symbols that are costly and in profit; tap one to see each
  trade's gain and days held, and book profit. It also lists a stock when a saved stop-loss is triggered.
- When adding a stock trade, enter a per-trade stop-loss as a percentage below the buy price or as a stop price. A
  triggered stop-loss appears under Sell Opportunity; Telegram alerts are checked after each successful
  market-data update. The app does not place trades automatically.
- The dashboard notification button and **Menu > Telegram alerts** open Telegram setup. The settings button
  shows the financial-strength screening conditions.
- **Menu > Financially Strong Stocks** lists shares passing the screen in `screen.py` (conditions are under the
  settings icon). It runs with each data update; a share with a missing figure fails.
- **Portfolio** shows profit and loss with **Book profit** or **Book loss**, ordered by action score (0-100):
  the rating score when in profit; when in loss, the size of the loss (20% or more = 100).
- The weekly report (Sunday about 9 AM IST) lists the "Cheap now" stocks. To send it at once:
  **Actions > Send weekly watchlist report > Run workflow**.
- The site has no login: anyone who opens it can see and change the watchlist and trades.

**Menu > ETF List** reads a 100-ETF Google Sheet live and adds this app's rating. Gaps are filled from app data (*). If the sheet cannot be read, the app shows its own figures.

## Updating market data

One schedule: Sunday about 9 AM IST. It refreshes prices, publishes the site, then sends the Telegram report.
For fresh prices at any other time: **Actions > Update stock data > Run workflow**. GitHub may start late.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
