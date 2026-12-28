"""Check the Telegram setup and, with --send, send the weekly cheap-stock list through your own bot.
Reads TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID and (optional) GIST_TOKEN or WATCHLIST from GitHub secrets.
Writes status.json so the app can show whether alerts are active."""
import json, os, re, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def line(x):
    value = f"{x['close']:,.2f}" if x.get("k") == "index" else f"₹{x['close']:,.2f}"
    emas = "/".join(str(n) for n in (9, 20, 50) if x["close"] < x[f"e{n}"])
    return f"• {x['s']} {value}, RSI {x['rsi']}" + (f", below EMA {emas}" if emas else "")


RANK = {"CHEAP": 0, "FAIR": 1, "COSTLY": 2}


def changes(stocks):
    """Stocks whose status differs from 5 trading days earlier, biggest jumps first."""
    moved = [x for x in stocks if x["status"] != x["status_w"]]
    return sorted(moved, key=lambda x: (-abs(RANK[x["status"]] - RANK[x["status_w"]]), x["s"]))


def message(data, watchlist):
    day = datetime.fromisoformat(data["market_date"]).strftime("%d %b %Y")
    out = [f"Weekly cheap list (prices of {day})"]
    by_symbol = {x["s"]: x for x in data["stocks"]}
    if watchlist:
        mine = sorted((by_symbol[s] for s in watchlist if s in by_symbol), key=lambda x: x["score"])
        cheap = [x for x in mine if x["status"] == "CHEAP"][:10]
        out += ["", "Changes in your watchlist"] + (
            [f"• {x['s']}: {x['status_w']} → {x['status']}" for x in changes(mine)[:20]] or ["No status changes."])
        out += ["", "Cheap in your watchlist"] + ([line(x) for x in cheap] or ["None this week."])
    becoming = sorted((x for x in data["stocks"]
                       if x["liq"] and x["k"] != "index" and x["score"] < x["score_w"] and x["score"] <= 45),
                      key=lambda x: (x["status"] != "CHEAP", x["score"]))[:10]
    out += ["", "Becoming cheap on NSE"] + ([line(x) for x in becoming] or ["None this week."])
    out += ["", "Technical signals only, not investment advice."]
    return "\n".join(out)


def telegram(token, method, **params):
    """Call the Telegram Bot API. Returns the result, or None if it was refused."""
    try:
        body = urllib.parse.urlencode(params).encode()
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", body, timeout=60) as r:
            reply = json.load(r)
        return reply["result"] if reply.get("ok") else None
    except Exception:   # never print the URL: it contains the token
        return None


def mask(name):
    """status.json is public, so only a hint of the recipient's name goes into it."""
    return name[:2] + "•••"


def synced_watchlist():
    """The list the app syncs to a secret Gist (needs GIST_TOKEN). None if unavailable."""
    token = os.environ.get("GIST_TOKEN", "").strip()
    if not token:
        return None
    headers = {"Authorization": f"Bearer {token}", "User-Agent": "watchlist"}

    def get(path):
        req = urllib.request.Request("https://api.github.com" + path, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    try:
        found = []
        for page in range(1, 11):
            batch = get(f"/gists?per_page=100&page={page}")
            found += [g for g in batch if "nse-watchlist.json" in g["files"]]
            if len(batch) < 100:
                break
        oldest = min(found, key=lambda g: g["created_at"])
        content = get(f"/gists/{oldest['id']}")["files"]["nse-watchlist.json"]["content"]
        return [s.upper() for s in json.loads(content)["symbols"]]
    except Exception as e:
        print("Synced list unavailable, using the WATCHLIST secret:", type(e).__name__)
        return None


def save_report(data, sent_at):
    """Snapshot of what the message was based on. Market data only, never your watchlist."""
    keep = ("s", "n", "k", "close", "status", "status_w", "score", "score_w", "rsi", "rsi_w")
    with open("weekly.json", "w", encoding="utf-8") as f:
        json.dump({"sent_at": sent_at, "market_date": data["market_date"],
                   "stocks": [{k: x[k] for k in keep} for x in data["stocks"]]}, f, separators=(",", ":"))


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    try:
        with open("status.json", encoding="utf-8") as f:
            last_sent = json.load(f).get("last_sent")
    except (FileNotFoundError, ValueError):
        last_sent = None
    now = datetime.now(IST).isoformat(timespec="minutes")
    status = {"state": "not_set", "to": "", "checked_at": now, "last_sent": last_sent}
    error = None

    if token and chat_id:
        chat = telegram(token, "getChat", chat_id=chat_id)
        if chat is None:
            status["state"] = "error"
            error = "Telegram refused the token or chat ID. Check both secrets."
        else:
            status["state"] = "active"
            status["to"] = mask(chat.get("first_name") or chat.get("title") or chat.get("username") or "you")
            if "--send" in sys.argv:
                watchlist = synced_watchlist()
                if watchlist is None:
                    watchlist = [s for s in re.split(r"[\s,]+", os.environ.get("WATCHLIST", "").upper()) if s]
                with open("data.json", encoding="utf-8") as f:
                    data = json.load(f)
                text = message(data, watchlist)
                if telegram(token, "sendMessage", chat_id=chat_id, text=text) is None:
                    status["state"] = "error"
                    error = "Telegram did not accept the message."
                else:
                    status["last_sent"] = now
                    save_report(data, now)
                    print("Message sent.")

    with open("status.json", "w", encoding="utf-8") as f:
        json.dump(status, f)
    print("Telegram:", status["state"])
    if error:
        sys.exit(error)


if __name__ == "__main__":
    main()
