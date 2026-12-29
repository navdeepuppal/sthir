# NSE Watchlist

A simple GitHub Pages app for market ratings, a watchlist, trades, and Telegram reports. GitHub Actions refreshes and publishes market data and sends the weekly report. Watchlist and trade data stay in each browser's local storage.

## Setup

1. Enable GitHub Pages for this repository with **GitHub Actions** as the source.
2. Telegram reports are set up inside the app: log in, tap the bell and follow **Telegram reports**. The Google script stores the settings for your phone number and sends the report on Sundays.

## Using the app

- **Buy Cheap** shows watchlist symbols with CHEAP ratings first. Tap a stock for details or to record a purchase.
- **Sell Opportunity** shows held positions whose latest fetched price is above their average cost. Use **Book profits**, enter the actual selling price and quantity, and the sold quantity is deducted from the open trades. Realized profit is recorded in Trades.
- In **Settings → Sync across devices**, connect with a GitHub token that has only the `gist` scope and set a trade passphrase. Use the same token and passphrase on each device. Symbols sync to an unlisted Gist; anyone with its link can read them. Trade records are encrypted in the browser with your passphrase before they are uploaded. The token and passphrase stay in that browser. Keep the passphrase safe: synced trades cannot be recovered without it. **Back up or restore my data** remains available as an additional manual backup.
- **Weekly Report** shows whether Telegram is connected and when the last report was sent.
- Market data refreshes during Indian market hours and after the close. It is not a live quote or investment advice.

**Menu > ETF List** reads a 100-ETF Google Sheet live and adds this app's rating. Gaps are filled from app data (*). If the sheet cannot be read, the app shows its own figures.

## Phone + PIN login (no tokens on your devices)

One-time setup:
1. Open [script.google.com](https://script.google.com), tap **New project**, replace the code with `sync-server.gs` and save.
2. **Deploy → New deployment → Web app**. *Execute as*: **Me**. *Who has access*: **Anyone**. Deploy and allow access.
3. Copy the web app URL (ends in `/exec`) into `SYNC_URL` in `index.html`.
4. Log in first on the device that already has your list, so it is uploaded. Set your PIN.

Five wrong PINs lock a number, for longer each time. Data is stored in your Google Drive.
After updating `sync-server.gs`: run `setup` once, then **Deploy → Manage deployments → edit → New version**.

## Updating market data

The GitHub Actions workflow updates prices hourly on weekdays and publishes the Pages site. GitHub may start scheduled jobs late. If a run fails, open the repository's Actions tab and inspect the failed step.
The weekly report uses the latest published `data.json`, so the market-data workflow must have published the site at least once.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
