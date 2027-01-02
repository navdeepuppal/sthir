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

- **STHIR - Simplifying Every Trade > Watchlist** holds anything you add (stock, ETF, REIT or index), grouped as cheap, breakout, fair and
  costly. A breakout is a stock within 2% of its all-time high, or one that lately closed above an older high; the
  newest is listed first. Tap one for details or to add a trade.
- **STHIR - Simplifying Every Trade > Screener** shows up to 3 breakouts, 3 cheap ETFs and 3 strong companies with the lowest
  price score, leaving out what you already follow.
- **STHIR - Simplifying Every Trade > Exit Signals** lists held symbols that are costly and in profit; tap one to see each
  trade's gain and days held, and book profit. It also lists a stock when a saved stop-loss is triggered.
- When adding a stock trade, enter a per-trade stop-loss as a percentage below the buy price or as a stop price. A
  triggered stop-loss appears under Exit Signals; Telegram alerts are checked after each successful
  market-data update. The app does not place trades automatically.
- The STHIR notification button opens Telegram setup.
- **Menu > Screened List** lists shares passing the screen in `screen.py`. Its screening conditions
  are shown at the bottom of the page. It runs with each data update; a share with a missing figure fails.
- **Portfolio** shows profit and loss with **Book profit** or **Book loss**, ordered by action score (0-100):
  the rating score when in profit; when in loss, the size of the loss (20% or more = 100).
- **Menu > Bot** paper-trades the watchlist when switched on. Conditions are checked on Sunday (`bot.py`) and matches are
  queued; they are filled at the opening price of the next trading day (`fill.py`, weekdays after 9:15 IST, with retries). It buys cheap ETFs and breakout
  stocks, one position per symbol, except that a cheap ETF more than 5% under its average is bought again. ETFs are sold when costly and in profit. Stocks are sold at the stop
  (entry − 2 × weekly ATR) or the target (2 × that risk above entry), checked weekly on closing prices. Broker settings
  can replace the target with a trail: sell on a close below the weekly EMA 9 of lows. **Run now** there queues paper orders
  at once, without asking (no Telegram message). The amount
  per order (₹10,000), ATR multiple and target are in broker settings. Results go to Telegram. The Live tab queues each new order for **Accept**. With a Kite API key saved (broker settings > Set up Kite), Accept
  works on weekdays 9:15-3:30 IST: choose market or limit, then confirm the order in Kite (Kite Publisher). Stop-losses are
  not placed in Kite. Fully automatic orders are not supported. US ETFs are not traded.
- The weekly report (Sunday about 9 AM IST) lists the "Cheap now" stocks. To send it at once:
  **Actions > Send weekly watchlist report > Run workflow**.
- **Login:** 10-digit phone number and 4-digit passcode; each user has a separate watchlist, trades and Telegram bot.
  Run `supabase.sql` once in the Supabase SQL Editor. A forgotten passcode is reset with the universal passcode `0000`,
  so anyone who knows a phone number can take that account. Numbers are not verified by OTP. To change the code:
  `update auth_config set reset_code = '1234';` (also update the hint in `index.html`).

**Menu > ETF List** reads a 100-ETF Google Sheet live and adds this app's rating. Gaps are filled from app data (*). If the sheet cannot be read, the app shows its own figures.

## Updating market data

Prices refresh once a week, Sunday about 9 AM IST: the site is published, then the Telegram report is sent.
On weekday mornings a short check runs; queued paper orders are filled only if there are any.
A push that changes only the page reuses the last prices. For fresh prices at any other time: **Actions > Update stock data > Run workflow**. GitHub may start late.

RSI, EMAs, MACD, Bollinger Bands and ATR use weekly bars from up to ten years of history, and the % beside a price is
the change this week. Compare on TradingView's **1W** chart with dividend adjustment off. The price is as of the fetch
time, not live. Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
