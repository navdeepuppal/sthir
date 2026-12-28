# NSE Watchlist

A static GitHub Pages app for market ratings, a watchlist, trades, and Telegram alerts. Prices come from Yahoo Finance via the GitHub Actions workflow and may be delayed or wrong.

## First-time setup

1. Enable GitHub Pages for this repository with **GitHub Actions** as the source.
2. Create a Supabase project and link this repository with the Supabase CLI:
   ```sh
   supabase login
   supabase link --project-ref YOUR_PROJECT_REF
   supabase db push
   supabase functions deploy watchlist-api
   ```
3. Set the Edge Function secrets (choose your own long sync passphrase and cron secret):
   ```sh
   supabase secrets set SYNC_PASSWORD="your-long-sync-passphrase" \
     APP_ORIGIN="https://navdeepuppal.github.io" \
     CRON_SECRET="your-random-cron-secret" \
     TELEGRAM_MARKET_DATA_URL="https://navdeepuppal.github.io/watchlist_desk/data.json"
   ```
4. In `index.html`, replace `YOUR_PROJECT_REF` in `SUPABASE_URL` and `YOUR_SUPABASE_ANON_KEY` with your project's URL and anon/publishable key. Commit and push; GitHub Actions will publish the app.
5. Add these GitHub Actions repository secrets for the weekly Telegram report: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `CRON_SECRET` (the same value set for the Edge Function).
6. Open the app on each device, go to Settings, enter the same sync passphrase, and choose **Connect and sync**. Existing browser-saved trades merge into Supabase on the first sync.

The app stays on GitHub Pages. Supabase stores the shared watchlist, trades, and Telegram settings in a single database row that is accessible only to the Edge Function; the function protects sync with your passphrase and keeps the Telegram bot token off the public site. GitHub Actions triggers the weekly Sunday 9:00 AM IST Telegram report.

## Using the app

- **Buy Cheap** shows watchlist symbols with CHEAP ratings first. Tap a stock for details or to record a purchase.
- **Sell Opportunity** shows held positions whose latest fetched price is above their average cost. Use **Book profits**, enter the actual selling price and quantity, and the sold quantity is deducted from the open trades. Realized profit is recorded in Trades.
- **Weekly Report** is in the drawer. It sends a Telegram message containing only CHEAP symbols in Buy Cheap, ordered by score. The same **Send weekly report now** button is in notification Settings.
- Market data refreshes during Indian market hours and after the close. It is not a live quote or investment advice.

## Updating market data

The GitHub Actions workflow updates prices hourly on weekdays and publishes the Pages site. GitHub may start scheduled jobs late. If a run fails, open the repository's Actions tab and inspect the failed step.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
