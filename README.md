# NSE Watchlist

A simple GitHub Pages app for market ratings, a watchlist, trades, and optional Telegram alerts. Cloudflare Worker KV stores synced watchlist data. GitHub Actions refreshes and publishes the market data.

## Setup

1. Enable GitHub Pages for this repository with **GitHub Actions** as the source.
2. In Cloudflare, create a Worker KV namespace and bind it to the Worker as `WATCHLIST_KV`.
3. Set these Worker variables/secrets:
   - `SYNC_PASSWORD`: shared sync passphrase
   - `CRON_SECRET`: random secret for scheduled reports
   - `APP_ORIGIN`: `https://navdeepuppal.github.io`
   - `TELEGRAM_MARKET_DATA_URL`: `https://navdeepuppal.github.io/watchlist_desk/data.json`
4. Deploy this repository's Worker files with `npx wrangler deploy`, then set `WORKER_URL` in `index.html` to the Worker URL.
5. Add GitHub Actions secrets `WORKER_URL` and `CRON_SECRET` for the weekly report.

## Using the app

- **Buy Cheap** shows watchlist symbols with CHEAP ratings first. Tap a stock for details or to record a purchase.
- **Sell Opportunity** shows held positions whose latest fetched price is above their average cost. Use **Book profits**, enter the actual selling price and quantity, and the sold quantity is deducted from the open trades. Realized profit is recorded in Trades.
- **Weekly Report** is in the drawer. It sends a Telegram message containing only CHEAP symbols in Buy Cheap, ordered by score. The same **Send weekly report now** button is in notification Settings.
- Market data refreshes during Indian market hours and after the close. It is not a live quote or investment advice.

## Updating market data

The GitHub Actions workflow updates prices hourly on weekdays and publishes the Pages site. GitHub may start scheduled jobs late. If a run fails, open the repository's Actions tab and inspect the failed step.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
