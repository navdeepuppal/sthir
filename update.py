"""Fetch NSE daily prices from free sources and compute indicators.
Writes data.json (and weekly.json with --weekly). Never invents values:
a stock with missing data is left out, and a mostly failed download aborts."""
import csv, io, json, sys, tempfile, time, urllib.request
from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf

IST = timezone(timedelta(hours=5, minutes=30))
NSE_LIST = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"


def get_symbols():
    """All NSE equity symbols. Falls back to the last saved copy if NSE blocks us."""
    try:
        req = urllib.request.Request(NSE_LIST, headers={"User-Agent": "Mozilla/5.0"})
        text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig")
        rows = [{k.strip(): v.strip() for k, v in r.items()} for r in csv.DictReader(io.StringIO(text))]
        out = {r["SYMBOL"]: r["NAME OF COMPANY"] for r in rows if r["SERIES"] in ("EQ", "BE")}
        if len(out) < 1000:
            raise ValueError("symbol list looks incomplete")
        with open("symbols.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(sorted(out.items()))
        return out
    except Exception as e:
        print("NSE list unavailable:", e)
        try:
            with open("symbols.csv", encoding="utf-8") as f:
                return dict(csv.reader(f))
        except FileNotFoundError:
            sys.exit("No symbol list available. Run the workflow again later.")


def download(symbols):
    frames = {}
    yf.set_tz_cache_location(tempfile.mkdtemp(prefix="watchlist-yf-cache-"))
    for attempt in range(3):
        missing = [s for s in symbols if s not in frames]
        if not missing:
            break
        for i in range(0, len(missing), 100):
            chunk = missing[i:i + 100]
            try:
                raw = yf.download([s + ".NS" for s in chunk], period="1y", interval="1d",
                                  auto_adjust=False, group_by="ticker", threads=False, progress=False)
                for s in chunk:
                    if s + ".NS" in raw.columns.get_level_values(0):
                        df = raw[s + ".NS"].dropna(subset=["Close"])
                        if len(df):
                            frames[s] = df
            except Exception as e:
                print("chunk failed:", e)
            time.sleep(3)
        print(f"pass {attempt + 1}: {len(frames)}/{len(symbols)}")
    return frames


def indicators(close):
    ema = lambda s, n: s.ewm(span=n, adjust=False).mean()
    delta = close.diff().iloc[1:]
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()   # Wilder smoothing
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 * gain / (gain + loss)).reindex(close.index)
    macd = ema(close, 12) - ema(close, 26)
    signal = ema(macd, 9)
    mid = close.rolling(20).mean()
    sd = close.rolling(20).std(ddof=0)
    return pd.DataFrame({"close": close, "rsi": rsi, "e9": ema(close, 9), "e20": ema(close, 20),
                         "e50": ema(close, 50), "macd": macd, "sig": signal,
                         "bbl": mid - 2 * sd, "bbu": mid + 2 * sd})


def rate(r):
    """Score 0 (cheapest) to 100 (most expensive), plus CHEAP / FAIR / COSTLY."""
    width = r.bbu - r.bbl
    pct_b = min(max((r.close - r.bbl) / width * 100, 0), 100) if width > 0 else 50
    above = sum(r.close > e for e in (r.e9, r.e20, r.e50))
    score = 0.45 * r.rsi + 0.25 * pct_b + 0.20 * above / 3 * 100 + 0.10 * (100 if r.macd > r.sig else 0)
    if r.rsi > 70:
        status = "COSTLY"
    elif r.rsi < 30 and r.close < r.e9 and r.close < r.e20:
        status = "CHEAP"
    else:
        status = "CHEAP" if score <= 30 else "COSTLY" if score >= 70 else "FAIR"
    return round(float(score), 1), status


def analyse(symbol, name, df):
    close = df["Close"].astype(float)
    if len(close) < 60:          # too little history for a reliable EMA 50
        return None
    ind = indicators(close)
    now, prev, week = ind.iloc[-1], ind.iloc[-2], ind.iloc[-6]
    if now[["rsi", "bbl"]].isna().any() or week[["rsi", "bbl"]].isna().any():
        return None              # e.g. price has not moved at all
    score, status = rate(now)
    score_w, status_w = rate(week)
    turnover = (close * df["Volume"]).tail(20).mean()
    out = {"s": symbol, "n": name, "d": close.index[-1].strftime("%Y-%m-%d"),
           "chg": round(float((now.close / prev.close - 1) * 100), 2),
           "score": score, "status": status, "score_w": score_w, "status_w": status_w,
           "rsi_w": round(float(week.rsi), 1),
           "liq": bool(turnover >= 5e7)}   # average traded value at least Rs 5 crore
    for k in now.index:
        out[k] = round(float(now[k]), 1 if k == "rsi" else 2)
    return out


def main():
    names = get_symbols()
    frames = download(list(names))
    if len(frames) < 0.6 * len(names):
        sys.exit(f"Only {len(frames)} of {len(names)} downloaded; keeping the previous data.")
    now = datetime.now(IST)
    stocks = [a for s, df in frames.items() if (a := analyse(s, names[s], df))]
    if not stocks:
        sys.exit("No usable data.")
    market_date = max(x["d"] for x in stocks)
    cutoff = (datetime.fromisoformat(market_date) - timedelta(days=10)).strftime("%Y-%m-%d")
    stocks = [x for x in stocks if x["d"] >= cutoff]   # drop suspended stocks
    data = {"fetched_at": now.isoformat(timespec="minutes"), "market_date": market_date,
            "intraday": market_date == now.strftime("%Y-%m-%d") and (now.hour, now.minute) < (15, 45),
            "stocks": sorted(stocks, key=lambda x: x["s"])}
    files = ["data.json"] + (["weekly.json"] if "--weekly" in sys.argv else [])
    for path in files:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"), allow_nan=False)
    print(f"Wrote {len(stocks)} stocks, market date {market_date}")


if __name__ == "__main__":
    main()
