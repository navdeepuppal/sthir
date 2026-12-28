"""Fetch NSE daily prices from free sources and compute indicators.
Writes data.json (and weekly.json with --weekly). Never invents values:
a stock with missing data is left out, and a mostly failed download aborts."""
import csv, io, json, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf

IST = timezone(timedelta(hours=5, minutes=30))
NSE_LIST = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"


ETF_LIST = "https://nsearchives.nseindia.com/content/equities/eq_etfseclist.csv"

# Indices are not in NSE's lists, so their Yahoo tickers are written here.
# One that Yahoo has too little history for is simply left out.
INDICES = {
    "NIFTY50": ("Nifty 50", "^NSEI"), "SENSEX": ("BSE Sensex", "^BSESN"),
    "NIFTYNEXT50": ("Nifty Next 50", "^NSMIDCP"), "NIFTY100": ("Nifty 100", "^CNX100"),
    "NIFTY200": ("Nifty 200", "^CNX200"), "NIFTY500": ("Nifty 500", "^CRSLDX"),
    "NIFTYBANK": ("Nifty Bank", "^NSEBANK"), "FINNIFTY": ("Nifty Financial Services", "NIFTY_FIN_SERVICE.NS"),
    "MIDCAP50": ("Nifty Midcap 50", "^NSEMDCP50"), "MIDCAP100": ("Nifty Midcap 100", "NIFTY_MIDCAP_100.NS"),
    "SMALLCAP100": ("Nifty Smallcap 100", "^CNXSC"), "NIFTYIT": ("Nifty IT", "^CNXIT"),
    "NIFTYAUTO": ("Nifty Auto", "^CNXAUTO"), "NIFTYPHARMA": ("Nifty Pharma", "^CNXPHARMA"),
    "NIFTYFMCG": ("Nifty FMCG", "^CNXFMCG"), "NIFTYMETAL": ("Nifty Metal", "^CNXMETAL"),
    "NIFTYENERGY": ("Nifty Energy", "^CNXENERGY"), "NIFTYREALTY": ("Nifty Realty", "^CNXREALTY"),
    "NIFTYPSUBANK": ("Nifty PSU Bank", "^CNXPSUBANK"), "NIFTYINFRA": ("Nifty Infrastructure", "^CNXINFRA"),
    "NIFTYMEDIA": ("Nifty Media", "^CNXMEDIA"),
}


def nse_csv(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig", errors="replace")
    return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(text))]


def read_etf(r):
    """NSE's ETF names are cryptic, so build a readable one from what the fund tracks."""
    asset = r.get("Underlying Asset") or r.get("Underlying") or ""
    topic = r.get("Underlying Key") or asset
    topic = topic.title() if topic.isupper() else topic
    name = topic if "ETF" in topic else f"{topic} ETF".strip()
    return r["Symbol"], name, f"{asset} {r.get('SecurityName', '')}"


def get_symbols():
    """NSE shares and ETFs, plus indices. Uses the last saved list if NSE blocks us."""
    try:
        with open("symbols.csv", encoding="utf-8") as f:
            saved = {r[0]: (r[1], r[2] if len(r) > 2 else "stock", r[3] if len(r) > 3 else "")
                     for r in csv.reader(f)}
    except FileNotFoundError:
        saved = {}
    out = {}
    sources = [
        ("stock", NSE_LIST, 1000, lambda r: (r["SYMBOL"], r["NAME OF COMPANY"], "")
            if r["SERIES"] in ("EQ", "BE") else None),
        ("etf", ETF_LIST, 100, read_etf),
    ]
    for kind, url, minimum, read in sources:
        try:
            found = {x[0]: (x[1], kind, x[2]) for r in nse_csv(url) if (x := read(r)) and x[0]}
            if len(found) < minimum:
                raise ValueError("list looks incomplete")
        except Exception as e:
            print(f"NSE {kind} list unavailable:", e)
            found = {s: v for s, v in saved.items() if v[1] == kind}
        out.update(found)
    if not any(v[1] == "stock" for v in out.values()):
        sys.exit("No symbol list available. Run the workflow again later.")
    with open("symbols.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows((s, *v) for s, v in sorted(out.items()))
    out.update({s: (name, "index", "") for s, (name, _) in INDICES.items()})
    return out


def ticker(symbol):
    return INDICES[symbol][1] if symbol in INDICES else symbol + ".NS"


def download(symbols):
    frames = {}
    for attempt in range(3):
        missing = [s for s in symbols if s not in frames]
        if not missing:
            break
        for i in range(0, len(missing), 100):
            chunk = missing[i:i + 100]
            try:
                raw = yf.download([ticker(s) for s in chunk], period="1y", interval="1d",
                                  auto_adjust=False, group_by="ticker", threads=True, progress=False)
                for s in chunk:
                    if ticker(s) in raw.columns.get_level_values(0):
                        df = raw[ticker(s)].dropna(subset=["Close"])
                        if len(df):
                            frames[s] = df
            except Exception as e:
                print("chunk failed:", e)
            time.sleep(1)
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


def analyse(symbol, info, df):
    name, kind, underlying = info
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
           "k": kind, "u": underlying,
           # average traded value at least Rs 5 crore (indices have no volume)
           "liq": kind == "index" or bool(turnover >= 5e7)}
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
