"""Fetch NSE daily prices from free sources and compute indicators.
Writes data.json (and weekly.json with --weekly). Never invents values:
a stock with missing data is left out, and a mostly failed download aborts."""
import csv, io, json, logging, math, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

from screen import screen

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


# US ETFs and indices. These are Yahoo tickers; add your own lines if you like.
US_ETFS = {
    "QQQ": "Invesco QQQ (Nasdaq 100 ETF)", "QQQM": "Invesco Nasdaq 100 ETF", "SPY": "SPDR S&P 500 ETF",
    "VOO": "Vanguard S&P 500 ETF", "VTI": "Vanguard Total US Market ETF", "DIA": "SPDR Dow Jones ETF",
    "IWM": "iShares Russell 2000 ETF", "SCHD": "Schwab US Dividend ETF", "VGT": "Vanguard Tech ETF",
    "XLK": "US Technology Sector ETF", "SMH": "VanEck Semiconductor ETF", "SOXX": "iShares Semiconductor ETF",
    "GLD": "SPDR Gold ETF (US)", "SLV": "iShares Silver ETF (US)",
}
US_INDICES = {
    "NASDAQ": ("Nasdaq Composite", "^IXIC"), "NASDAQ100": ("Nasdaq 100", "^NDX"),
    "SP500": ("S&P 500", "^GSPC"), "DOWJONES": ("Dow Jones Industrial", "^DJI"),
    "RUSSELL2000": ("Russell 2000", "^RUT"),
}
INDICES.update(US_INDICES)

# Popular Indian ETFs, used even if NSE's ETF list cannot be fetched.
KNOWN_ETFS = {
    "NIFTYBEES": "Nifty 50 ETF", "JUNIORBEES": "Nifty Next 50 ETF", "BANKBEES": "Nifty Bank ETF",
    "GOLDBEES": "Gold ETF", "SILVERBEES": "Silver ETF", "ITBEES": "Nifty IT ETF",
    "PHARMABEES": "Nifty Pharma ETF", "PSUBNKBEES": "Nifty PSU Bank ETF", "LIQUIDBEES": "Liquid ETF",
    "CPSEETF": "CPSE ETF", "MON100": "Nasdaq 100 ETF (India)", "MAFANG": "NYSE FANG+ ETF (India)",
    "SBINIFTY50": "SBI Nifty 50 ETF", "SBIGOLD": "SBI Gold ETF", "SBIBANKNIF": "SBI Nifty Bank ETF",
    "SBINEXT50": "SBI Nifty Next 50 ETF", "SBIIT": "SBI Nifty IT ETF", "SBISILVER": "SBI Silver ETF",
}
# REITs are in neither NSE list above (their series is RR), so they are written here.
# They are listed with the ETFs so that the ETF tab's search finds them.
REITS = {
    "EMBASSY": "Embassy Office Parks REIT", "MINDSPACE": "Mindspace Business Parks REIT",
    "BIRET": "Brookfield India REIT", "NXST": "Nexus Select Trust REIT", "KRT": "Knowledge Realty Trust REIT",
}
# New symbol -> old symbol, so price history carries over a rename.
RENAMED = {"SBINIFTY50": "SETFNIF50", "SBIGOLD": "SETFGOLD", "SBINEXT50": "SETFNN50",
           "SBIBANKNIF": "SETFNIFBK", "SBIIT": "SBIETFIT", "SBIQUALITY": "SBIETFQLTY",
           # UTI, December 2025
           "NIFTYBETA": "UTINIFTETF", "NEXT50BETA": "UTINEXT50", "GOLDBETA": "GOLDSHARE",
           "BANKBETA": "UTIBANKETF", "SILVERBETA": "SILVERETF",
           # Axis, July 2026
           "SILVERAXIS": "AXISILVER", "HEALTHAXIS": "AXISHCETF", "GOLDAXIS": "AXISGOLD",
           "BNKETFAXIS": "AXISBNKETF"}

# The ETF List page: the symbols of the user's Google Sheet, in its order.
# A letter after ":" is the category: B Banking, I IT, P Pharma, M Broad Market.
SHEET = """SENSEXIETF INFRAIETF TNIDETF MOLOWVOL HDFCSILVER ABSLBANETF
SILVERBEES SILVERIETF SBIETFQLTY CONSUMIETF BANKIETF:B HEALTHIETF
NIFTYQLITY:I MOHEALTH AXISHCETF HDFCLOWVOL CONSUMBEES GOLDBEES
AXISILVER AUTOIETF HDFCMOMENT SETFGOLD:M ALPHAETF QGOLDHALF
HDFCNIF100 SILVER UTINIFTETF NIF100BEES HDFCNEXT50 INFRABEES
NEXT50IETF MOM30IETF GOLDIETF JUNIORBEES HDFCGOLD DIVOPPBEES
GOLDSHARE NV20BEES BSLNIFTY:M HDFCBSE500 QUAL30IETF GOLDETF
ABSLNN50ET ESILVER NIFTYETF:M BSE500IETF FINIETF SENSEXETF
AXISGOLD ICICIB22 FMCGIETF NIFTYBEES:M MOM100 SETFNN50:M
PSUBNKBEES:B SBIETFIT:I LOWVOLIETF MIDCAPETF AXISBNKETF HEALTHY
BANKETF:B NIF100IETF CPSEETF ITETF:I ITIETF:I BANKBEES:B
MON100 SETFNIFBK:M MAKEINDIA MONQ50 AUTOBEES MIDSELIETF
HDFCNIFTY:M UTIBANKETF:B PSUBNKIETF:B PVTBANIETF UTINEXT50 HDFCSML250
TECH NV20IETF MAHKTECH BFSI ALPL30IETF NIFTYIETF:M
MONIFTY500:M SETFNIF50:M COMMOIETF MIDCAPIETF BSLGOLDETF MOVALUE
MID150BEES MOMOMENTUM SILVERETF ITBEES:I MOMENTUM HNGSNGBEES
MASPTOP50 HDFCMID150 PHARMABEES:P MAFANG""".split()
CATEGORY = {"B": "Banking", "I": "IT", "P": "Pharma", "M": "Broad Market", "": "Other"}

DELISTED_ETFS = {
    "AXISGOLD", "AXISHCETF", "AXISBNKETF", "AXISILVER", "GOLDSHARE",
    "SILVERETF", "UTIBANKETF", "UTINIFTETF", "UTINEXT50",
}


def sheet_rows():
    new_name = {old: new for new, old in RENAMED.items()}
    for entry in SHEET:
        symbol, _, code = entry.partition(":")
        if symbol in DELISTED_ETFS:
            continue
        yield symbol, new_name.get(symbol, symbol), CATEGORY[code]


def nse_csv(url):
    for address in (url, url.replace("nsearchives.", "archives.")):   # two NSE mirrors
        try:
            req = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig", errors="replace")
            break
        except OSError as e:
            error = e
    else:
        raise error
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
    for symbol in DELISTED_ETFS:
        out.pop(symbol, None)
    with open("symbols.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows((s, *v) for s, v in sorted(out.items()))
    for s, name in KNOWN_ETFS.items():
        out.setdefault(s, (name, "etf", ""))
    for _, symbol, _ in sheet_rows():
        out.setdefault(symbol, (f"{symbol} ETF", "etf", ""))
    for new, old in RENAMED.items():
        out.pop(old, None)
        name, kind, extra = out[new]
        out[new] = (name, kind, f"{extra} {old}")          # searchable by the old symbol too
    out.update({s: (name, "etf", f"{s}-RR") for s, name in REITS.items()})
    out.update({s: (name, "us", "US USA") for s, name in US_ETFS.items()})
    out.update({s: (name, "index", "US USA" if s in US_INDICES else "") for s, (name, _) in INDICES.items()})
    return out


def ticker(symbol):
    if symbol in INDICES:
        return INDICES[symbol][1]
    if symbol in US_ETFS:
        return symbol
    return symbol + ("-RR.NS" if symbol in REITS else ".NS")


def join_renamed(frames):
    for new, old in RENAMED.items():
        before, after = frames.pop(old, None), frames.get(new)
        if before is None or after is None:
            continue
        before = before[before.index < after.index[0]]
        # join only if the prices line up, so a split or bad data is never stitched in
        if len(before) and abs(after["Close"].iloc[0] / before["Close"].iloc[-1] - 1) < 0.25:
            frames[new] = pd.concat([before, after])


def downloaded_frame(raw, yahoo_symbol):
    """Extract one ticker from a batched yfinance DataFrame."""
    if raw is None or getattr(raw, "empty", True):
        return None
    try:
        if isinstance(raw.columns, pd.MultiIndex):
            if yahoo_symbol not in raw.columns.get_level_values(0):
                return None
            df = raw[yahoo_symbol]
        else:
            df = raw
        df = df.dropna(subset=["Close"])
        return df if len(df) else None
    except (KeyError, TypeError, AttributeError):
        return None


def download(symbols):
    frames = {}
    # One retry is enough for transient failures. Missing symbols are not retried
    # in every later pass, which previously multiplied API calls and log noise.
    for attempt in range(2):
        missing = [s for s in symbols if s not in frames]
        if not missing:
            break
        for i in range(0, len(missing), 200):
            chunk = missing[i:i + 200]
            try:
                raw = yf.download([ticker(s) for s in chunk], period="1y", interval="1d",
                                  auto_adjust=False, group_by="ticker", threads=True, progress=False)
                for s in chunk:
                    df = downloaded_frame(raw, ticker(s))
                    if df is not None:
                        frames[s] = df
            except Exception as e:
                print("download chunk failed:", str(e).splitlines()[0])
        print(f"pass {attempt + 1}: {len(frames)}/{len(symbols)}")
    return frames


def weekly_history(symbols):
    """Ten years of weekly bars. RSI and EMAs depend on all earlier prices, so one year
    of history gives figures that differ from TradingView."""
    frames = {}
    for _ in range(2):
        missing = [s for s in symbols if s not in frames]
        for i in range(0, len(missing), 200):
            chunk = missing[i:i + 200]
            try:
                raw = yf.download([ticker(s) for s in chunk], period="10y", interval="1wk",
                                  auto_adjust=False, group_by="ticker", threads=True, progress=False)
                for s in chunk:
                    df = downloaded_frame(raw, ticker(s))
                    if df is not None:
                        frames[s] = df
            except Exception as e:
                print("weekly chunk failed:", str(e).splitlines()[0])
    print(f"weekly history: {len(frames)}/{len(symbols)}")
    return frames


def weekly_bars(df, history=None):
    """Weeks ending Friday. Recent weeks come from the daily prices, so the last candle
    always agrees with the price shown; older weeks come from the weekly history."""
    fold = lambda f: f[["High", "Low", "Close"]].astype(float).resample("W-FRI").agg(
        {"High": "max", "Low": "min", "Close": "last"}).dropna(subset=["Close"])
    recent = fold(df)
    if history is None:
        return recent
    older = fold(history)
    return recent.iloc[1:].combine_first(older).dropna(subset=["Close"])   # first daily week may be partial


HISTORY = "history_cache.pkl"   # kept between runs by the workflow
KEEP_DAYS = 180                 # must stay well inside the one year of daily prices


def still_matches(df, history):
    """False after a split or bonus, when Yahoo restates old prices and the saved ones are wrong."""
    old, new = weekly_bars(history)["Close"], weekly_bars(df)["Close"].iloc[1:-1]
    common = new.index.intersection(old.index[:-1])   # a saved last week may have been unfinished
    return len(common) > 0 and float((old[common] / new[common] - 1).abs().max()) < 0.02


def load_history(symbols, frames, path=HISTORY, fetch=None, today=None):
    """Weekly history from the last runs. Only new, old or restated symbols are downloaded,
    so a normal Sunday adds almost no time."""
    today = today or datetime.now(IST).date()
    try:
        saved = pd.read_pickle(path)
    except Exception:
        saved = {}
    keep = {s: v for s, v in saved.items() if s in frames and (today - v[0]).days <= KEEP_DAYS
            and still_matches(frames[s], v[1])}
    wanted = [s for s in symbols if s not in keep]
    print(f"weekly history: {len(symbols) - len(wanted)} from cache, {len(wanted)} to download")
    if wanted:
        got = (fetch or weekly_history)(wanted + [old for new, old in RENAMED.items() if new in wanted])
        join_renamed(got)
        keep.update({s: (today, got[s][["High", "Low", "Close"]]) for s in wanted if s in got})
    pd.to_pickle(keep, path)
    return {s: keep[s][1] for s in symbols if s in keep}


def latest_price(df):
    """[close, date] for a symbol with too little history to rate, or nothing if it has no price."""
    if df is None or not len(df):
        return []
    return [round(float(df["Close"].iloc[-1]), 2), df.index[-1].strftime("%Y-%m-%d")]


def all_time_highs(symbols):
    """Monthly highs of each share's whole Yahoo history (monthly bars keep the download small).
    A share that cannot be fetched gets no figure, so it is never shown as a breakout."""
    peaks = {}
    for i in range(0, len(symbols), 200):
        chunk = symbols[i:i + 200]
        try:
            raw = yf.download([ticker(s) for s in chunk], period="max", interval="1mo",
                              auto_adjust=False, group_by="ticker", threads=True, progress=False)
            for s in chunk:
                df = downloaded_frame(raw, ticker(s))
                if df is not None and "High" in df:
                    if math.isfinite(float(df["High"].max())):
                        peaks[s] = df["High"]
        except Exception as e:
            print("all-time-high chunk failed:", str(e).splitlines()[0])
    print(f"all-time highs: {len(peaks)}/{len(symbols)}")
    return peaks


def breakout(df, monthly, base=20, recent=10):
    """(sessions ago, level) if the close lately went above an all-time high that had stood
    for at least `base` sessions, and is still above it. Otherwise None."""
    old = monthly[monthly.index <= df.index[0].replace(day=1)].max()   # before the daily prices
    high, close = df["High"], df["Close"]
    prior = high.cummax().shift(1)
    if pd.notna(old):
        prior = prior.clip(lower=old).fillna(old)
    crossed = (close > prior) & (high.rolling(base, min_periods=1).max().shift(1) < prior)
    if pd.isna(old):
        crossed.iloc[:60] = False   # a new listing needs some history to have a resistance
    for ago in range(min(recent, len(df))):
        i = len(df) - 1 - ago
        if crossed.iloc[i]:
            return (ago, float(prior.iloc[i])) if close.iloc[-1] >= prior.iloc[i] else None
    return None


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
    return pd.DataFrame({"close": close, "rsi": rsi, "e9": ema(close, 9), "e11": ema(close, 11),
                         "e20": ema(close, 20), "e50": ema(close, 50), "macd": macd, "sig": signal,
                         "bbl": mid - 2 * sd, "bbu": mid + 2 * sd})


def weekly_atr(bars, period=14):
    """Average true range of weekly bars (Wilder smoothing), or None without enough weeks."""
    high, low, weekly_close = bars["High"], bars["Low"], bars["Close"]
    previous = weekly_close.shift(1)
    spread = pd.concat([high - low, (high - previous).abs(), (low - previous).abs()], axis=1).max(axis=1)
    if len(spread) <= period:
        return None
    value = float(spread.iloc[1:].ewm(alpha=1 / period, adjust=False).mean().iloc[-1])
    return value if math.isfinite(value) and value > 0 else None


def is_cheap_week(r):
    """A stock is CHEAP only when all weekly confirmation conditions are met."""
    return bool(r.rsi < 40 and r.close < r.e9 and r.close < r.e11)


def rate(r, cheap=False):
    """Score 0 (cheapest) to 100 (most expensive), plus CHEAP / FAIR / COSTLY."""
    width = r.bbu - r.bbl
    pct_b = min(max((r.close - r.bbl) / width * 100, 0), 100) if width > 0 else 50
    above = sum(r.close > e for e in (r.e9, r.e20, r.e50))
    score = 0.45 * r.rsi + 0.25 * pct_b + 0.20 * above / 3 * 100 + 0.10 * (100 if r.macd > r.sig else 0)
    if r.rsi > 70:
        status = "COSTLY"
    elif cheap:
        status = "CHEAP"
    else:
        status = "COSTLY" if score >= 70 else "FAIR"
    return round(float(score), 1), status


def analyse(symbol, info, df, history=None):
    name, kind, underlying = info
    close = df["Close"].astype(float)
    if len(close) < 60:
        return None
    bars = weekly_bars(df, history)
    weekly_close = bars["Close"]
    if len(weekly_close) < 12:
        return None
    weekly = indicators(weekly_close)
    week_now, week_prev = weekly.iloc[-1], weekly.iloc[-2]

    if weekly[["rsi", "bbl", "e9", "e11"]].iloc[-1:].isna().any().any():
        return None

    cheap_now = is_cheap_week(week_now)
    cheap_prev = is_cheap_week(week_prev)
    score, status = rate(week_now, cheap_now)
    score_w, status_w = rate(week_prev, cheap_prev)
    turnover = (close * df["Volume"]).tail(20).mean()
    swing_up = weekly.index[weekly.rsi >= 60]
    out = {"up": swing_up[-1].strftime("%Y-%m-%d") if len(swing_up) else "", "s": symbol, "n": name, "d": close.index[-1].strftime("%Y-%m-%d"),
           "chg": round(float((weekly_close.iloc[-1] / weekly_close.iloc[-2] - 1) * 100), 2),   # this week
           "chg1": round(float((close.iloc[-1] / close.iloc[-2] - 1) * 100), 2),   # one day, for the ETF list
           "score": score, "status": status, "score_w": score_w, "status_w": status_w,
           "rsi_w": round(float(week_prev.rsi), 1), "e9_w": round(float(week_now.e9), 2),
           "e11_w": round(float(week_now.e11), 2),
           "k": kind, "u": underlying,
           "liq": kind == "index" or bool(turnover >= 5e7)}
    month_ago = close[close.index <= close.index[-1] - pd.Timedelta(days=30)]
    if kind == "etf" and len(month_ago):
        volume = float(df["Volume"].iloc[-1])
        out.update(chg30=round(float((close.iloc[-1] / month_ago.iloc[-1] - 1) * 100), 2),
                   vol=int(volume) if volume == volume else 0)
    if len(close) >= 200:
        out.update(dma50=round(float(close.tail(50).mean()), 2), dma200=round(float(close.tail(200).mean()), 2))
    weekly_low = bars["Low"]
    out["e9lo"] = round(float(weekly_low.ewm(span=9, adjust=False).mean().iloc[-1]), 2)   # trailing stop for the bot
    out["lo20"] = round(float(weekly_low.tail(20).min()), 2)   # recent 20-week swing low
    if atr := weekly_atr(bars):
        out["atr"] = round(atr, 2)
    for k in week_now.index:
        if k != "close":
            out[k] = round(float(week_now[k]), 1 if k == "rsi" else 2)
    out["close"] = round(float(close.iloc[-1]), 2)
    # a symbol with any blank or infinite figure is left out, so it cannot break the data file
    if any(isinstance(v, float) and not math.isfinite(v) for v in out.values()):
        return None
    return out


def lap(step, started=[None]):
    """Prints how long each step took, to show in the workflow log where the time goes."""
    now = time.monotonic()
    if started[0] is not None:
        print(f"time: {step} {now - started[0]:.0f}s")
    started[0] = now


def main():
    lap("start")
    names = get_symbols()
    lap("symbol lists")
    frames = download(list(names) + list(RENAMED.values()))
    lap("price download")
    for new, old in RENAMED.items():   # shows in the run log why a renamed fund has no rating
        for s in (new, old):
            df = frames.get(s)
            print(s, "no prices" if df is None else
                  f"{len(df)} days {df.index[0]:%Y-%m-%d} {df['Close'].iloc[0]} to {df.index[-1]:%Y-%m-%d} {df['Close'].iloc[-1]}")
    join_renamed(frames)
    if len(frames) < 0.6 * len(names):
        sys.exit(f"Only {len(frames)} of {len(names)} downloaded; keeping the previous data.")
    # after join_renamed, a renamed fund's daily prices already include its old symbol
    history = load_history([s for s in frames if s in names], frames)
    lap("weekly history")
    now = datetime.now(IST)
    # no weekly history means no figures, rather than inaccurate ones
    stocks = [a for s, df in frames.items() if s in history and (a := analyse(s, names[s], df, history[s]))]
    if len(stocks) < 0.5 * len(names):
        sys.exit(f"Only {len(stocks)} of {len(names)} have figures; keeping the previous data.")
    if not stocks:
        sys.exit("No usable data.")
    lap("indicators")
    # Only a share near its one-year high can be near its all-time high, so only
    # those need their whole history. The margin is wider than the page's own.
    peaks = all_time_highs([x["s"] for x in stocks if x["k"] == "stock"
                            and x["close"] >= 0.9 * frames[x["s"]]["High"].max()])
    lap("all-time highs")
    for x in stocks:
        if x["s"] in peaks:   # monthly bars can lag, so include the last year of daily highs
            x["ath"] = round(max(float(peaks[x["s"]].max()), float(frames[x["s"]]["High"].max())), 2)
            if found := breakout(frames[x["s"]], peaks[x["s"]]):
                x["bo"] = found[0]
    new_york = datetime.now(ZoneInfo("America/New_York"))
    for x in stocks:
        if x["k"] == "us" or x["s"] in US_INDICES:
            x["us"] = True
            x["live"] = x["d"] == new_york.strftime("%Y-%m-%d") and new_york.hour < 16
    market_date = max(x["d"] for x in stocks if not x.get("us"))
    cutoff = (datetime.fromisoformat(market_date) - timedelta(days=10)).strftime("%Y-%m-%d")
    stocks = [x for x in stocks if x["d"] >= cutoff]
    data = {"fetched_at": now.isoformat(timespec="minutes"), "market_date": market_date,
            "intraday": market_date == now.strftime("%Y-%m-%d") and (now.hour, now.minute) < (15, 45),
            "stocks": sorted(stocks, key=lambda x: x["s"])}
    shown = {x["s"] for x in stocks}
    data["skipped"] = [[s, v[0], v[2], *latest_price(frames.get(s))] for s, v in sorted(names.items()) if s not in shown]
    data["sheet"] = [list(r) for r in sheet_rows()]
    data["screen"] = screen(stocks)
    lap("strength screen")
    data["counts"] = {k: sum(x["k"] == k for x in stocks) for k in ("stock", "etf", "index", "us")}
    print("Loaded:", data["counts"])
    files = ["data.json"] + (["weekly.json"] if "--weekly" in sys.argv else [])
    for path in files:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"), allow_nan=False)
    print(f"Wrote {len(stocks)} stocks, market date {market_date}")


if __name__ == "__main__":
    main()
