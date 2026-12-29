"""Send the weekly watchlist and market signals to Telegram from GitHub Actions."""
import json
import os
import re
from datetime import datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen

RANK = {"CHEAP": 0, "FAIR": 1, "COSTLY": 2}


def parse_watchlist(value):
    return list(dict.fromkeys(re.split(r"[\s,]+", value.upper().strip()))) if value.strip() else []


def synced_watchlist(token):
    """Read symbols from the oldest matching unlisted Gist, if configured."""
    if not token:
        return None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "watchlist-desk",
    }

    def get(path):
        request = Request(f"https://api.github.com{path}", headers=headers)
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    try:
        matches = []
        for page in range(1, 11):
            batch = get(f"/gists?per_page=100&page={page}")
            matches.extend(gist for gist in batch if "nse-watchlist.json" in gist.get("files", {}))
            if len(batch) < 100:
                break
        if not matches:
            return None
        oldest = min(matches, key=lambda gist: gist["created_at"])
        content = get(f"/gists/{oldest['id']}")["files"]["nse-watchlist.json"]["content"]
        symbols = json.loads(content).get("symbols", [])
        if not isinstance(symbols, list) or not all(isinstance(symbol, str) for symbol in symbols):
            raise ValueError("Gist watchlist is not a symbol list")
        return list(dict.fromkeys(symbol.upper() for symbol in symbols if symbol.strip()))
    except Exception as error:
        print(f"Synced Gist unavailable; using WATCHLIST secret: {type(error).__name__}")
        return None


def cloud_watchlist(url, phone, pin):
    """Read symbols from the phone + PIN sync server, if configured."""
    if not (url and phone and pin):
        return None

    def post(body):
        request = Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "text/plain"}, method="POST")
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    try:
        token = post({"action": "login", "phone": phone, "pin": pin})["token"]
        symbols = post({"action": "sync", "phone": phone, "token": token})["symbols"]
        post({"action": "logout", "phone": phone, "token": token})
        return list(dict.fromkeys(str(symbol).upper() for symbol in symbols))
    except Exception as error:
        print(f"Sync server unavailable: {type(error).__name__}")
        return None


def stock_line(stock):
    if stock.get("k") == "index":
        value = f'{stock["close"]:,.2f}'
    elif stock.get("k") == "us":
        value = f'${stock["close"]:,.2f}'
    else:
        value = f'₹{stock["close"]:,.2f}'
    below = "/".join(str(period) for period in (9, 20, 50) if stock["close"] < stock[f"e{period}"])
    return f'• {stock["s"]} {value}, RSI {stock["rsi"]}' + (f", below EMA {below}" if below else "")


def build_report(data, watchlist):
    day = datetime.fromisoformat(data["market_date"]).strftime("%d %b %Y")
    output = [f"Weekly cheap list (prices of {day})"]
    by_symbol = {stock["s"]: stock for stock in data["stocks"]}
    if watchlist:
        mine = sorted(
            (by_symbol[symbol] for symbol in watchlist if symbol in by_symbol),
            key=lambda stock: stock["score"],
        )
        cheap = [stock for stock in mine if stock["status"] == "CHEAP"][:10]
        moved = sorted(
            (stock for stock in mine if stock["status"] != stock["status_w"]),
            key=lambda stock: (-abs(RANK[stock["status"]] - RANK[stock["status_w"]]), stock["s"]),
        )[:20]
        output.extend(["", "Changes in your watchlist"])
        output.extend(
            [f'• {stock["s"]}: {stock["status_w"]} → {stock["status"]}' for stock in moved]
            or ["No status changes."]
        )
        output.extend(["", "Cheap in your watchlist"])
        output.extend([stock_line(stock) for stock in cheap] or ["None this week."])

    becoming = sorted(
        (
            stock for stock in data["stocks"]
            if stock.get("liq") and stock.get("k") != "index"
            and stock["score"] < stock["score_w"] and stock["score"] <= 45
        ),
        key=lambda stock: (stock["status"] != "CHEAP", stock["score"]),
    )[:10]
    output.extend(["", "Becoming cheap on NSE"])
    output.extend([stock_line(stock) for stock in becoming] or ["None this week."])
    output.extend(["", "Technical signals only, not investment advice."])
    return "\n".join(output)


def send_report(text, token, chat_id):
    if not token or not chat_id:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in repository Actions secrets.")
    if len(text) > 4096:
        raise RuntimeError("The generated Telegram report exceeds the 4096-character message limit.")
    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    request = Request(
        endpoint,
        data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"Telegram API request failed with HTTP {error.code}.") from None
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API rejected the report: {result.get('description', 'unknown error')}")


def main():
    with open("data.json", encoding="utf-8") as file:
        data = json.load(file)
    watchlist = cloud_watchlist(
        os.environ.get("SYNC_URL"), os.environ.get("SYNC_PHONE"), os.environ.get("SYNC_PIN"))
    if watchlist is None:
        watchlist = synced_watchlist(os.environ.get("GIST_TOKEN"))
    if watchlist is None:
        watchlist = parse_watchlist(os.environ.get("WATCHLIST", ""))
    send_report(
        build_report(data, watchlist),
        os.environ.get("TELEGRAM_BOT_TOKEN"),
        os.environ.get("TELEGRAM_CHAT_ID"),
    )


if __name__ == "__main__":
    main()
