# NSE Watchlist

A static GitHub Pages app for market ratings, a watchlist, trades, and Telegram alerts. Prices come from Yahoo Finance via the GitHub Actions workflow and may be delayed or wrong.

## First-time setup

1. Enable GitHub Pages for this repository with **GitHub Actions** as the source.
2. Set up the private sync/notification service once:
   - Create a Cloudflare account with Workers and KV enabled.
   - From this repository, run `npx wrangler login`, then `npx wrangler kv namespace create STATE`.
   - Copy the namespace ID from the command output into `wrangler.toml`, replacing `CREATE_A_KV_NAMESPACE_AND_PASTE_ITS_ID_HERE`.
   - Deploy once with `npx wrangler deploy`. Copy the Worker URL from the output.
   - Create a GitHub OAuth App. Set its callback URL to `https://YOUR-WORKER.workers.dev/auth/callback`. Put its client ID in `wrangler.toml` as `GITHUB_CLIENT_ID`.
   - Run `npx wrangler secret put GITHUB_CLIENT_SECRET` and paste the OAuth App secret. Run `npx wrangler secret put SESSION_SECRET` and paste a new random value (for example, generate one with `openssl rand -base64 32`).
   - In `index.html`, replace `https://watchlist-desk-api.YOUR_SUBDOMAIN.workers.dev` in `API_BASE` with the Worker URL. Commit the changes and wait for Pages to deploy.
3. Open the app and sign in with the GitHub account `navdeepuppal`. Only that account can access the private synced data. Sign-in is remembered on each device for 30 days; no GitHub token is copied or entered.
4. In Settings, connect your Telegram bot once. The bot token and chat ID are stored in the private Worker KV, not in this public repository or browser storage.

The Worker uses GitHub OAuth to authenticate devices, Cloudflare KV for private synced state, and a weekly Sunday 9:00 AM IST schedule for the notification. The first state load imports the existing public `watchlist.json` symbol list if present. Trades saved on the current device are uploaded after sign-in; previously synced encrypted trades can be migrated from a device where they are still available locally.

## Using the app

- **Buy Cheap** shows watchlist symbols with CHEAP ratings first. Tap a stock for details or to record a purchase.
- **Sell Opportunity** shows held positions whose latest fetched price is above their average cost. Use **Book profits**, enter the actual selling price and quantity, and the sold quantity is deducted from the open trades. Realized profit is recorded in Trades.
- **Weekly Report** is in the drawer. It sends a Telegram message containing only CHEAP symbols in Buy Cheap, ordered by score. The same **Send weekly report now** button is in notification Settings.
- Market data refreshes during Indian market hours and after the close. It is not a live quote or investment advice.

## Updating market data

The GitHub Actions workflow updates prices hourly on weekdays and publishes the Pages site. GitHub may start scheduled jobs late. If a run fails, open the repository's Actions tab and inspect the failed step.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
