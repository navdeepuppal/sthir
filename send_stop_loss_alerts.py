"""Send Telegram alerts for newly triggered stock stop-losses."""
import json
import os
import time
from send_weekly_report import for_each_user, read_users, save_user, send_report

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


def save_trade_alert(key, phone, trade):
    save_user(key, phone, {}, [{**trade, "stop_alert_sent": True, "u": int(time.time() * 1000)}])


def send_alerts(data, user, key, sender=send_report):
    trades = user.get("trades", [])
    matches = triggered_trades(data, trades)
    if not matches:
        print("No new stop-loss triggers.")
        return 0
    for trade, stock in matches:
        sender(alert_text(trade, stock, data["market_date"]), user["token"], user["chat_id"])
        trade["stop_alert_sent"] = True
        save_trade_alert(key, user["phone"], trade)
    print(f"Sent {len(matches)} stop-loss alert(s).")
    return len(matches)


def main():
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not key:
        raise RuntimeError("Add the SUPABASE_SECRET_KEY repository Actions secret.")
    with open("data.json", encoding="utf-8") as file:
        data = json.load(file)
    users = [u for u in read_users(key) if u.get("token")]
    for_each_user(users, lambda user: send_alerts(data, user, key))


if __name__ == "__main__":
    main()
