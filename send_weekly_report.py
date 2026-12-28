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
    send_report(
        build_report(data, parse_watchlist(os.environ.get("WATCHLIST", ""))),
        os.environ.get("TELEGRAM_BOT_TOKEN"),
        os.environ.get("TELEGRAM_CHAT_ID"),
    )


if __name__ == "__main__":
    main()
