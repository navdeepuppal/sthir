"""Screen NSE shares for financial strength with yfinance. Runs inside update.py (GitHub Actions).
A share with a missing figure fails the screen: nothing is estimated."""
import json, logging, math, threading, time, warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import yfinance as yf

logging.getLogger("yfinance").setLevel(logging.CRITICAL)
warnings.filterwarnings("ignore", message="'Ticker.fast_info' is deprecated")

CACHE = "screen_cache.json"   # kept between workflow runs by actions/cache
CACHE_DAYS = 14               # company statements are yearly, so they need not be read every run
CRORE = 1e7
MIN_MARKET_CAP = 10000 * CRORE
MIN_ROCE = 15            # %
MIN_SALES_GROWTH = 10    # % a year over 3 years
MIN_PROFIT_GROWTH = 12   # % a year over 3 years
MAX_DEBT_EQUITY = 0.5

CONDITIONS = [
    f"Market capitalisation > ₹{MIN_MARKET_CAP / CRORE:,.0f} crore",
    f"Return on capital employed > {MIN_ROCE}%",
    f"Sales growth, 3 years > {MIN_SALES_GROWTH}% a year",
    f"Profit growth, 3 years > {MIN_PROFIT_GROWTH}% a year",
    f"Debt to equity < {MAX_DEBT_EQUITY}",
    "Current price > 50-day average",
    "Current price > 200-day average",
]


class YahooUnavailableError(RuntimeError):
    pass


def yahoo_unavailable(error):
    text = f"{error} {error.__cause__ or ''}".lower()
    return any(marker in text for marker in ("401", "403", "unauthorized", "invalid crumb", "forbidden"))


def value(statement, row, column=0):
    """One figure from a yearly statement (column 0 = latest year), or None."""
    try:
        v = float(statement[sorted(statement.columns, reverse=True)[column]][row])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def growth(statement, row):
    """Compound yearly growth between the latest year and three years before it."""
    now, then = value(statement, row), value(statement, row, 3)
    if now is None or then is None or then <= 0 or now <= 0:
        return None
    return ((now / then) ** (1 / 3) - 1) * 100


def ratios(income, balance):
    ebit, assets = value(income, "EBIT"), value(balance, "Total Assets")
    current = value(balance, "Current Liabilities")
    debt, equity = value(balance, "Total Debt"), value(balance, "Stockholders Equity")
    employed = None if assets is None or current is None else assets - current
    return {
        "roce": ebit / employed * 100 if ebit is not None and employed and employed > 0 else None,
        "sales": growth(income, "Total Revenue"),
        "profit": growth(income, "Net Income"),
        "de": debt / equity if debt is not None and equity and equity > 0 else None,
    }


def passes(r):
    if any(v is None for v in r.values()):
        return False
    return (r["roce"] > MIN_ROCE and r["sales"] > MIN_SALES_GROWTH
            and r["profit"] > MIN_PROFIT_GROWTH and r["de"] < MAX_DEBT_EQUITY)


def earnings_per_share(ticker):
    """Last 12 months' earnings per share, or None. The app divides the price by it to get P/E."""
    try:
        eps = float(ticker.info["trailingEps"])
    except Exception as e:
        if yahoo_unavailable(e):
            raise YahooUnavailableError("Yahoo fundamentals API is unavailable") from e
        return None
    return round(eps, 2) if math.isfinite(eps) else None


def check(symbol):
    """The figures of a share that passes, else None. Raises if Yahoo cannot be read."""
    t = yf.Ticker(symbol + ".NS")
    try:
        cap = t.fast_info["marketCap"]
        if not cap or not cap > MIN_MARKET_CAP:
            return None
        income, balance = t.income_stmt, t.balance_sheet
    except Exception as e:
        if yahoo_unavailable(e):
            raise YahooUnavailableError("Yahoo fundamentals API is unavailable") from e
        raise
    if income.empty or balance.empty:
        raise ValueError("no statements")
    r = ratios(income, balance)
    if not passes(r):
        return None
    return {"s": symbol, "mcap": round(cap / CRORE), "roce": round(r["roce"], 1),
            "sales": round(r["sales"], 1), "profit": round(r["profit"], 1), "de": round(r["de"], 2),
            "eps": earnings_per_share(t)}


def load_cache(path, today):
    """{symbol: [date checked, result]}, without entries that are too old."""
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        oldest = (today - timedelta(days=CACHE_DAYS)).isoformat()
        # a passing share saved before P/E was added is read again
        return {s: v for s, v in saved.items() if v[0] > oldest and (v[1] is None or "eps" in v[1])}
    except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError):
        return {}


def screen(stocks, pause=0.1, workers=5, cache_path=CACHE):
    """Price filters first (already downloaded), then fundamentals only for the survivors.
    Each share is a few separate Yahoo requests, so a few shares are read at a time."""
    candidates = [x["s"] for x in stocks if x["k"] == "stock" and x.get("dma50") and x.get("dma200")
                  and x["close"] > x["dma50"] and x["close"] > x["dma200"]]
    unavailable = threading.Event()   # Yahoo refused: stop asking
    today = date.today()
    cache = load_cache(cache_path, today) if cache_path else {}
    saved = sum(symbol in cache for symbol in candidates)

    def read(symbol):
        if symbol in cache:
            return symbol, cache[symbol][1], None
        for attempt in range(3):
            if unavailable.is_set():
                break
            try:
                found = check(symbol)
                cache[symbol] = [today.isoformat(), found]   # failures are not saved
                time.sleep(pause)
                return symbol, found, None
            except YahooUnavailableError:
                unavailable.set()
            except Exception as e:
                if attempt == 2:
                    return symbol, None, e
                time.sleep(2 * (attempt + 1))
        return symbol, None, None

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(read, candidates))
    if cache_path:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    print(f"screen: {saved} of {len(candidates)} taken from the last {CACHE_DAYS} days")
    passed = [found for _, found, _ in results if found]
    failed = [(symbol, e) for symbol, _, e in results if e is not None]
    for symbol, e in failed:
        print("screen failed:", symbol, e)
    if unavailable.is_set():
        print("screen stopped early: Yahoo fundamentals unavailable (401/Invalid Crumb)")
    print(f"screen: {len(passed)} passed of {len(candidates)} above both averages, {len(failed)} not read")
    return {"passed": sorted(passed, key=lambda p: -p["mcap"]), "candidates": len(candidates),
            "failed": len(failed), "conditions": CONDITIONS}
