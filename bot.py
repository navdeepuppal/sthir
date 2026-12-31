"""Paper-trading bot. Orders are queued on Sunday and filled on the next trading day at its opening
price (fill.py). Records simulated orders only; it never talks to a broker.

Bot settings and positions are kept in the shared trade list as records of type
"bot-config" and "bot". They have qty 0, so the portfolio and alerts ignore them."""
import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from urllib.request import Request, urlopen

from send_weekly_report import SUPABASE_URL, read_row, send_report

IST = timezone(timedelta(hours=5, minutes=30))
CONFIG_ID = "bot-config"
DEFAULTS = {"on": False, "amount": 10000, "atr_mult": 2.0, "target_r": 2.0, "exit": "target"}
DIP = 5         # a held ETF is bought again once it is this % below its average price
NEAR_HIGH = 2   # % below the all-time high that still counts as a breakout (same as the app)
STALE = 5       # days; older prices place no orders


def config(trades):
    saved = next((t for t in trades if t.get("id") == CONFIG_ID), {})
    return {key: saved.get(key, value) for key, value in DEFAULTS.items()}


def is_breakout(stock):
    return stock.get("bo") is not None or bool(
        stock.get("ath") and stock["close"] >= stock["ath"] * (1 - NEAR_HIGH / 100))


def plan(data, marks, trades, today):
    """(changed records, message lines, skipped lines) for this Sunday."""
    settings = config(trades)
    stocks = {s["s"]: s for s in data["stocks"]}
    day, stamp = data["market_date"], int(time.time() * 1000)
    changed, lines, skipped = [], [], []
    open_positions = [t for t in trades if t.get("type") == "bot" and not t.get("del")
                      and t.get("status") in ("pending", "open", "closing")]

    for pos in open_positions:
        stock = stocks.get(pos["s"])
        if pos["status"] != "open" or not stock or stock["d"] <= pos["date"]:   # no newer price than the entry
            continue
        close, reason = stock["close"], ""
        if pos["kind"] == "breakout":
            if close <= pos["stop"]:
                reason = "Stop-loss"
            elif pos.get("trail"):
                if stock.get("e9lo") and close < stock["e9lo"]:
                    reason = "EMA 9 low trail"
            elif close >= pos["target"]:
                reason = "Target"
        elif stock["status"] == "COSTLY" and close > pos["price"]:
            reason = "In profit and costly"
        if reason:
            changed.append({**pos, "status": "closing", "exit_price": close, "exit_date": day,
                            "queued": today.isoformat(), "reason": reason, "u": stamp})
            pnl = (close - pos["price"]) * pos["units"]
            lines.append(f"SELL {pos['s']} {pos['units']} × ₹{close:,.2f} · {reason} · "
                         f"{'+' if pnl >= 0 else '−'}₹{abs(pnl):,.2f}")

    known = {t.get("id") for t in trades}
    for symbol, mark in sorted(marks.items()):
        stock = stocks.get(symbol)
        if not mark[0] or not stock or stock["d"] < day:
            continue
        if stock["k"] == "etf" and stock["status"] == "CHEAP":
            kind = "etf"
        elif stock["k"] == "stock" and is_breakout(stock):
            kind = "breakout"
        else:
            continue
        # A held ETF is averaged once it is DIP % under the average; nothing else is bought twice.
        # "Held" includes a position sold earlier in this same run.
        held = [p for p in open_positions if p["s"] == symbol]
        if held:
            if kind != "etf" or any(p["kind"] != "etf" for p in held):
                continue
            average = sum(p["price"] * p["units"] for p in held) / sum(p["units"] for p in held)
            if stock["close"] >= average * (1 - DIP / 100):
                continue
        ident = f"bot-{day}-{symbol}"
        if ident in known:
            continue
        price = stock["close"]
        units = int(settings["amount"] // price)
        if units < 1:
            skipped.append(f"{symbol}: one unit costs more than ₹{settings['amount']:,.0f}")
            continue
        record = {"id": ident, "type": "bot", "s": symbol, "kind": kind, "status": "pending", "queued": today.isoformat(), "price": price,
                  "units": units, "qty": 0, "date": day, "u": stamp}
        text = f"BUY {symbol} {units} × ₹{price:,.2f} · {'Cheap ETF' if kind == 'etf' else 'Breakout'}"
        if kind == "breakout":
            atr = stock.get("atr")
            if not atr or price - settings["atr_mult"] * atr <= 0:
                skipped.append(f"{symbol}: no usable weekly ATR for a stop-loss")
                continue
            risk = settings["atr_mult"] * atr
            record["stop"] = round(price - risk, 2)
            text += f" · stop ₹{record['stop']:,.2f}"
            if settings["exit"] == "ema9low":
                record["trail"] = True
                text += " · trail weekly EMA 9 low"
            else:
                record["target"] = round(price + settings["target_r"] * risk, 2)
                text += f" · target ₹{record['target']:,.2f}"
        changed.append(record)
        lines.append(text)
    return changed, lines, skipped


def fill(trades, opens, today):
    """(filled records, message lines). opens: symbol -> today's opening price.
    A symbol without one (holiday, no data) stays queued for the next run."""
    changed, lines, stamp = [], [], int(time.time() * 1000)
    for pos in trades:
        price = opens.get(pos.get("s"))
        if (pos.get("type") != "bot" or pos.get("del") or pos.get("status") not in ("pending", "closing")
                or not price or pos.get("queued", "") >= today.isoformat()):
            continue
        price = round(price, 2)
        if pos["status"] == "pending":
            record = {**pos, "status": "open", "price": price, "date": today.isoformat(), "u": stamp}
            for level in ("stop", "target"):   # keeps the same risk distance
                if level in pos:
                    record[level] = round(pos[level] + price - pos["price"], 2)
            lines.append(f"BUY {pos['s']} {pos['units']} × ₹{price:,.2f}")
        else:
            record = {**pos, "status": "closed", "exit_price": price, "exit_date": today.isoformat(), "u": stamp}
            pnl = (price - pos["price"]) * pos["units"]
            lines.append(f"SELL {pos['s']} {pos['units']} × ₹{price:,.2f} · {pos['reason']} · "
                         f"{'+' if pnl >= 0 else '−'}₹{abs(pnl):,.2f}")
        changed.append(record)
    return changed, lines


def message(lines, skipped, market_date):
    text = [f"🤖 Paper bot, prices of {market_date}", "Queued for the next trading day:", "", *(lines or ["No orders this week."])]
    if skipped:
        text += ["", "Skipped:", *skipped]
    text += ["", "Simulated orders. Nothing was sent to a broker."]
    return "\n".join(text)[:4096]


def save(key, marks, trades):
    request = Request(f"{SUPABASE_URL}rpc/sync_state",
                      data=json.dumps({"p_marks": marks, "p_trades": trades}).encode(),
                      headers={"apikey": key, "Authorization": f"Bearer {key}",
                               "Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=30) as response:
        response.read()


def main(today=None):
    today = today or datetime.now(IST).date()
    if today.weekday() != 6:
        print("The bot places orders on Sundays only.")
        return
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not key:
        raise RuntimeError("Add the SUPABASE_SECRET_KEY repository Actions secret.")
    state = read_row("app_state", key) or {}
    trades, marks = state.get("trades", []), state.get("marks", {})
    if not config(trades)["on"]:
        print("The bot is off.")
        return
    with open("data.json", encoding="utf-8") as file:
        data = json.load(file)
    if (today - date.fromisoformat(data["market_date"])).days > STALE:
        print("Prices are too old; no orders placed.")
        return
    changed, lines, skipped = plan(data, marks, trades, today)
    if changed:   # saved first, so a failed message can never cause a second order
        ids = {r["id"] for r in changed}
        save(key, marks, [t for t in trades if t.get("id") not in ids] + changed)
    print(f"Bot orders: {len(lines)}, skipped: {len(skipped)}")
    settings = read_row("telegram_settings", key)
    if settings:
        send_report(message(lines, skipped, data["market_date"]), settings["token"], settings["chat_id"])
    else:
        print("Telegram is not set up; no bot message sent.")


if __name__ == "__main__":
    main()
