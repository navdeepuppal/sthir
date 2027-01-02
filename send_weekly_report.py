"""Send the weekly watchlist and market signals to Telegram from GitHub Actions."""
import json
import os
from datetime import datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen

RANK = {"CHEAP": 0, "FAIR": 1, "COSTLY": 2}
SUPABASE_URL = "https://htdliyrsgalmipuumcmz.supabase.co/rest/v1/"
DIP = 5  # % below average price that makes a bought stock a buy again (same as the app)


def read_row(table, key):
    """Read the single row of a table with the Supabase secret key."""
    request = Request(f"{SUPABASE_URL}{table}?id=eq.1&select=*", headers={"apikey": key})
    with urlopen(request, timeout=30) as response:
        rows = json.load(response)
    return rows[0] if rows else None


def read_users(key):
    """Every account with its watchlist, trades and Telegram details."""
    request = Request(f"{SUPABASE_URL}accounts?select=phone,marks,trades,token,chat_id&order=phone",
                      headers={"apikey": key})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def save_user(key, phone, marks, trades):
    """Merge changed records into one account."""
    request = Request(f"{SUPABASE_URL}rpc/merge_account",
                      data=json.dumps({"p_phone": phone, "p_marks": marks, "p_trades": trades}).encode(),
                      headers={"apikey": key, "Authorization": f"Bearer {key}",
                               "Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=30) as response:
        response.read()


def for_each_user(users, work):
    """One user's failure must not stop the others. Logs are public, so no phone numbers."""
    failed = 0
    for number, user in enumerate(users, 1):
        try:
            work(user)
        except Exception as error:
            failed += 1
            print(f"User {number} failed: {type(error).__name__}: {error}")
    if failed:
        raise RuntimeError(f"{failed} user(s) failed; see above.")


def stock_line(stock):
    if stock.get("k") == "index":
        value = f'{stock["close"]:,.2f}'
    elif stock.get("k") == "us":
        value = f'${stock["close"]:,.2f}'
    else:
        value = f'₹{stock["close"]:,.2f}'
    below = "/".join(str(period) for period in (9, 20, 50) if stock["close"] < stock[f"e{period}"])
    return f'• {stock["s"]} {value}, RSI {stock["rsi"]}' + (f", below EMA {below}" if below else "")


def buy_list(data, marks, trades):
    """The "Cheap now" group of the app."""
    by_symbol = {stock["s"]: stock for stock in data["stocks"]}
    picks = []
    for symbol, mark in marks.items():
        stock = by_symbol.get(symbol)
        if not mark[0] or not stock:
            continue
        held = [t for t in trades if t["s"] == symbol and not t.get("del") and t.get("type") != "sell" and t["qty"] > 0]
        # accepted live bot orders are holdings too, as in the app
        held += [{"qty": t["units"] - t.get("sold", 0), "price": t["price"]} for t in trades
                 if t["s"] == symbol and t.get("type") == "bot" and not t.get("del") and t.get("live_buy")
                 and not t.get("live_sell") and t["units"] - t.get("sold", 0) > 0]
        if held:
            average = sum(t["qty"] * t["price"] for t in held) / sum(t["qty"] for t in held)
            buy = (1 - stock["close"] / average) * 100 >= DIP
        else:
            buy = stock["status"] == "CHEAP"
        if buy:
            picks.append(stock)
    return sorted(picks, key=lambda stock: (RANK[stock["status"]], stock["score"]))


def build_report(data, marks, trades):
    day = datetime.fromisoformat(data["market_date"]).strftime("%d %b %Y")
    lines = [stock_line(stock) for stock in buy_list(data, marks, trades)[:40]]
    return "\n".join([f"Cheap now (prices of {day})", "", *(lines or ["No matches right now."]),
                      "", "Screener results for information only, not a recommendation or investment advice."])


def send_report(text, token, chat_id):
    if not token or not chat_id:
        raise RuntimeError("Telegram token and chat ID are missing.")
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
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not key:
        raise RuntimeError("Add the SUPABASE_SECRET_KEY repository Actions secret.")
    with open("data.json", encoding="utf-8") as file:
        data = json.load(file)
    users = [u for u in read_users(key) if u.get("token")]
    for_each_user(users, lambda u: send_report(build_report(data, u["marks"], u["trades"]), u["token"], u["chat_id"]))
    print(f"Reports for {len(users)} user(s).")


if __name__ == "__main__":
    main()
