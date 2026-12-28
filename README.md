# NSE Watchlist

A static GitHub Pages app for market ratings, a watchlist, trades, and Telegram alerts. Prices come from Yahoo Finance via the GitHub Actions workflow and may be delayed or wrong.

## First-time setup

1. Enable GitHub Pages for this repository with **GitHub Actions** as the source.
2. Deploy this repository as a Vercel project. In Vercel project settings, add these environment variables:
   - `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` from your Upstash Redis database.
   - `SYNC_PASSWORD`: a long passphrase that you will enter on each device. It is the only credential needed to sync.
   - `APP_ORIGIN`: `https://navdeepuppal.github.io`.
   - `CRON_SECRET`: a new random value used to protect the scheduled Telegram report.
   - `TELEGRAM_MARKET_DATA_URL`: `https://navdeepuppal.github.io/watchlist_desk/data.json`.
3. After the first Vercel deployment, replace the `API_BASE` placeholder in `index.html` with your Vercel deployment URL and push the change. GitHub Actions will publish the updated app.
4. Open the app on each device, go to Settings, enter the same sync passphrase, and choose **Connect and sync**. Watchlist and trades are stored in Upstash. Telegram bot details, if configured, are stored there too; they are not saved in this public repository.

The app remains hosted on GitHub Pages. Vercel provides a small API, and Upstash Redis stores the shared data. No OAuth app or Cloudflare account is required. Vercel's cron runs the weekly Sunday 9:00 AM IST Telegram report. Trades already saved in a browser are merged into shared storage the first time that device connects.

## Using the app

- **Buy Cheap** shows watchlist symbols with CHEAP ratings first. Tap a stock for details or to record a purchase.
- **Sell Opportunity** shows held positions whose latest fetched price is above their average cost. Use **Book profits**, enter the actual selling price and quantity, and the sold quantity is deducted from the open trades. Realized profit is recorded in Trades.
- **Weekly Report** is in the drawer. It sends a Telegram message containing only CHEAP symbols in Buy Cheap, ordered by score. The same **Send weekly report now** button is in notification Settings.
- Market data refreshes during Indian market hours and after the close. It is not a live quote or investment advice.

## Updating market data

The GitHub Actions workflow updates prices hourly on weekdays and publishes the Pages site. GitHub may start scheduled jobs late. If a run fails, open the repository's Actions tab and inspect the failed step.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
