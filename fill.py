"""Fill the bot's queued paper orders at today's opening price. Runs on weekday mornings."""
import math
import os
from datetime import datetime


from bot import IST, fill, save
from send_weekly_report import read_row, send_report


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
    state = read_row("app_state", os.environ["SUPABASE_SECRET_KEY"]) or {}
    return bool(queued_orders(state.get("trades", [])))


def main():
    today = datetime.now(IST).date()
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not key:
        raise RuntimeError("Add the SUPABASE_SECRET_KEY repository Actions secret.")
    state = read_row("app_state", key) or {}
    trades, marks = state.get("trades", []), state.get("marks", {})
    waiting = queued_orders(trades)
    if not waiting:
        print("No queued orders.")
        return
    changed, lines = fill(trades, opening_prices(waiting, today), today)
    if not changed:
        print("No price for today yet; orders stay queued.")
        return
    ids = {r["id"] for r in changed}
    save(key, marks, [t for t in trades if t.get("id") not in ids] + changed)
    print(f"Filled: {len(lines)}")
    settings = read_row("telegram_settings", key)
    if settings:
        send_report("\n".join(["🤖 Paper orders placed at today's opening price", "", *lines, "",
                               "Simulated orders. Nothing was sent to a broker."])[:4096],
                    settings["token"], settings["chat_id"])


if __name__ == "__main__":
    main()
