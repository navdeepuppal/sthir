"""Fill the bot's queued paper orders at today's opening price. Runs on weekday mornings."""
import math
import os
from datetime import datetime


from bot import IST, fill
from send_weekly_report import for_each_user, read_users, save_user, send_report


def opening_prices(symbols, today):
    import yfinance as yf
    from update import downloaded_frame, ticker

    raw = yf.download([ticker(s) for s in symbols], period="5d", interval="1d",
                      auto_adjust=False, group_by="ticker", progress=False)
    opens = {}
    for symbol in symbols:
        frame = downloaded_frame(raw, ticker(symbol))
        if frame is not None and frame.index[-1].date() == today:
            price = float(frame["Open"].iloc[-1])
            if math.isfinite(price) and price > 0:
                opens[symbol] = price
    return opens


def queued_orders(trades):
    return sorted({t["s"] for t in trades if t.get("type") == "bot" and not t.get("del")
                   and t.get("status") in ("pending", "closing")})


def has_queued():
    """Quick check used by the workflow before anything is installed."""
    return any(queued_orders(u.get("trades", [])) for u in read_users(os.environ["SUPABASE_SECRET_KEY"]))


def fill_user(key, user, opens, today):
    changed, lines = fill(user.get("trades", []), opens, today)
    if not changed:
        return
    save_user(key, user["phone"], {}, changed)
    print(f"Filled: {len(lines)}")
    if user.get("token"):
        send_report("\n".join(["🤖 Paper orders placed at today's opening price", "", *lines, "",
                               "Simulated orders. Nothing was sent to a broker."])[:4096],
                    user["token"], user["chat_id"])


def main():
    today = datetime.now(IST).date()
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not key:
        raise RuntimeError("Add the SUPABASE_SECRET_KEY repository Actions secret.")
    users = read_users(key)
    waiting = sorted({s for u in users for s in queued_orders(u.get("trades", []))})
    if not waiting:
        print("No queued orders.")
        return
    opens = opening_prices(waiting, today)
    for_each_user(users, lambda user: fill_user(key, user, opens, today))


if __name__ == "__main__":
    main()
