# NSE Watchlist

A simple GitHub Pages app for market ratings, a watchlist, trades, and Telegram reports. GitHub Actions refreshes and publishes market data and sends the weekly report. Watchlist and trade data stay in each browser's local storage.

## Setup

1. Enable GitHub Pages for this repository with **GitHub Actions** as the source.
2. To enable Telegram reports, create a bot with Telegram's [BotFather](https://t.me/BotFather), start a chat with it, then add these repository **Actions secrets** under **Settings → Secrets and variables → Actions**:
   - `TELEGRAM_BOT_TOKEN`: the bot token from BotFather
   - `TELEGRAM_CHAT_ID`: the chat or channel ID to receive reports
   - `GIST_TOKEN` (optional): a GitHub token with only the `gist` scope; lets the weekly report read your synced symbols
   - `WATCHLIST` (optional fallback): comma- or space-separated symbols to include personalized status changes and cheap picks when `GIST_TOKEN` is not configured
3. Keep these values in GitHub Secrets; never put the bot token in `index.html` or another public file.

## Using the app

- **Buy Cheap** shows watchlist symbols with CHEAP ratings first. Tap a stock for details or to record a purchase.
- **Sell Opportunity** shows held positions whose latest fetched price is above their average cost. Use **Book profits**, enter the actual selling price and quantity, and the sold quantity is deducted from the open trades. Realized profit is recorded in Trades.
- In **Settings → Sync across devices**, connect with a GitHub token that has only the `gist` scope and set a trade passphrase. Use the same token and passphrase on each device. Symbols sync to an unlisted Gist; anyone with its link can read them. Trade records are encrypted in the browser with your passphrase before they are uploaded. The token and passphrase stay in that browser. Keep the passphrase safe: synced trades cannot be recovered without it. **Back up or restore my data** remains available as an additional manual backup.
- **Weekly Report** is sent to Telegram every Sunday by GitHub Actions. If `GIST_TOKEN` is set, the report reads the synced symbols from the Gist; otherwise the optional `WATCHLIST` secret supplies the symbols. It includes their status changes and CHEAP picks, plus market-wide stocks becoming cheap. To send it manually, open the repository's **Actions → Send weekly watchlist report → Run workflow**.
- Market data refreshes during Indian market hours and after the close. It is not a live quote or investment advice.

**Menu > ETF List** reads a 100-ETF Google Sheet live and adds this app's rating. Gaps are filled from app data (*). If the sheet cannot be read, the app shows its own figures.

## Phone + PIN login (no tokens on your devices)

One-time setup:
1. Open [script.google.com](https://script.google.com), tap **New project**, replace the code with `sync-server.gs` and save.
2. **Deploy → New deployment → Web app**. *Execute as*: **Me**. *Who has access*: **Anyone**. Deploy and allow access.
3. Copy the web app URL (ends in `/exec`) into `SYNC_URL` in `index.html`.
4. Log in first on the device that already has your list, so it is uploaded. Set your PIN.

Five wrong PINs lock a number, for longer each time. Data is stored in your Google Drive.
For the weekly Telegram report, add the Actions secrets `SYNC_URL`, `SYNC_PHONE` (with +91) and `SYNC_PIN`.

## Updating market data

The GitHub Actions workflow updates prices hourly on weekdays and publishes the Pages site. GitHub may start scheduled jobs late. If a run fails, open the repository's Actions tab and inspect the failed step.
The weekly report uses the latest published `data.json`, so the market-data workflow must have published the site at least once.

Yahoo Finance access via `yfinance` is unofficial and can change or stop. The rating is a technical indicator, not an assessment of company value.
