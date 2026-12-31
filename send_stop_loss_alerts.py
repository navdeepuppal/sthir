"""Send Telegram alerts for newly triggered stock stop-losses."""
import json
import os
import time
from urllib.request import Request, urlopen

from send_weekly_report import send_report

SUPABASE_URL = "https://htdliyrsgalmipuumcmz.supabase.co/rest/v1/"


def read_row(table, key):
    request = Request(
        f"{SUPABASE_URL}{table}?id=eq.1&select=*",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
    )
    with urlopen(request, timeout=30) as response:
        rows = json.load(response)
    return rows[0] if rows else None


def stop_of(trade, stock):
    """An EMA 9 low stop follows the latest weekly figure, as in the app."""
    if trade.get("stop_type") == "ema9low" and stock.get("e9lo"):
        return stock["e9lo"]
    return trade.get("stop_price")


def triggered_trades(data, trades):
    prices = {stock["s"]: stock for stock in data["stocks"]}
    return [
        (trade, prices[trade["s"]])
        for trade in trades
        if trade.get("type") != "sell"
        and not trade.get("del")
        and trade.get("qty", 0) > 0
        and not trade.get("stop_alert_sent")
        and trade.get("s") in prices
        and prices[trade["s"]].get("k") == "stock"
        and isinstance(stop_of(trade, prices[trade["s"]]), (int, float))
        and 0 < stop_of(trade, prices[trade["s"]]) >= prices[trade["s"]]["close"]
    ]


def alert_text(trade, stock, market_date):
    return (
        f"⚠️ Stop-loss triggered: {stock['s']} ({stock['n']})\n"
        f"Price: ₹{stock['close']:,.2f}\n"
        f"Stop: ₹{stop_of(trade, stock):,.2f}\n"
        f"Market data: {market_date}\n"
        "Review your position; no trade was placed automatically."
    )


def save_trade_alert(key, trade_id):
    state = read_row("app_state", key)
    if not state:
        raise RuntimeError("The shared trade state could not be read.")
    trade = next((item for item in state.get("trades", []) if item.get("id") == trade_id), None)
    if not trade or trade.get("del") or trade.get("qty", 0) <= 0 or trade.get("stop_alert_sent"):
        return
    trade["stop_alert_sent"] = True
    trade["u"] = int(time.time() * 1000)
    payload = json.dumps({"p_marks": state.get("marks", {}), "p_trades": state.get("trades", [])}).encode()
    request = Request(
        f"{SUPABASE_URL}rpc/sync_state",
        data=payload,
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        response.read()


def send_alerts(data, state, settings, key, sender=send_report):
    trades = state.get("trades", [])
    matches = triggered_trades(data, trades)
    if not matches:
        print("No new stop-loss triggers.")
        return 0
    for trade, stock in matches:
        sender(alert_text(trade, stock, data["market_date"]), settings["token"], settings["chat_id"])
        trade["stop_alert_sent"] = True
        save_trade_alert(key, trade["id"])
    print(f"Sent {len(matches)} stop-loss alert(s).")
    return len(matches)


def main():
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not key:
        raise RuntimeError("Add the SUPABASE_SECRET_KEY repository Actions secret.")
    state = read_row("app_state", key)
    settings = read_row("telegram_settings", key)
    if not settings:
        print("Telegram is not set up in the app yet; no stop-loss alerts sent.")
        return
    with open("data.json", encoding="utf-8") as file:
        data = json.load(file)
    send_alerts(data, state or {}, settings, key)


if __name__ == "__main__":
    main()
