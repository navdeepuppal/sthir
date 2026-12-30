import unittest
from types import SimpleNamespace

import pandas as pd

from screen import yahoo_unavailable
import update
from update import DELISTED_ETFS, analyse, breakout, indicators, is_cheap_week, downloaded_frame, sheet_rows


class WeeklyCheapTests(unittest.TestCase):
    def test_cheap_requires_weekly_rsi_below_40_and_both_emas(self):
        cheap = SimpleNamespace(rsi=39.9, close=98, e9=100, e11=101)
        self.assertTrue(is_cheap_week(cheap))

    def test_cheap_rejects_rsi_at_40(self):
        not_cheap = SimpleNamespace(rsi=40, close=98, e9=100, e11=101)
        self.assertFalse(is_cheap_week(not_cheap))

    def test_cheap_rejects_close_above_ema9(self):
        not_cheap = SimpleNamespace(rsi=35, close=101, e9=100, e11=102)
        self.assertFalse(is_cheap_week(not_cheap))

    def test_cheap_rejects_close_above_ema11(self):
        not_cheap = SimpleNamespace(rsi=35, close=103, e9=102, e11=101)
        self.assertFalse(is_cheap_week(not_cheap))


class DataDownloadTests(unittest.TestCase):
    def test_delisted_etfs_are_removed_from_sheet(self):
        sheet_symbols = {symbol for symbol, _, _ in sheet_rows()}
        self.assertTrue(DELISTED_ETFS.isdisjoint(sheet_symbols))

    def test_downloaded_frame_handles_missing_ticker(self):
        index = pd.DatetimeIndex(["2026-01-01"])
        raw = pd.DataFrame({("GOOD.NS", "Close"): [100.0]},
                           index=index)
        raw.columns = pd.MultiIndex.from_tuples(raw.columns)
        self.assertIsNotNone(downloaded_frame(raw, "GOOD.NS"))
        self.assertIsNone(downloaded_frame(raw, "MISSING.NS"))

    def test_401_errors_are_detected_for_fast_failure(self):
        self.assertTrue(yahoo_unavailable(Exception("HTTP Error 401: Invalid Crumb")))
        self.assertFalse(yahoo_unavailable(Exception("No market data")))

    def test_analysis_exports_weekly_indicators(self):
        close = pd.Series(
            [100 + i * 0.1 + (i % 7) for i in range(260)],
            index=pd.bdate_range("2025-01-01", periods=260),
        )
        frame = pd.DataFrame({
            "Close": close,
            "High": close + 1,
            "Low": close - 1,
            "Volume": 1_000_000,
        })

        result = analyse("TEST", ("Test", "stock", ""), frame)
        weekly = indicators(close.resample("W-FRI").last().dropna())

        self.assertAlmostEqual(result["rsi"], round(float(weekly.iloc[-1].rsi), 1))
        self.assertAlmostEqual(result["rsi_w"], round(float(weekly.iloc[-2].rsi), 1))
        for field in ("e9", "e11", "e20", "e50", "macd", "sig", "bbl", "bbu"):
            self.assertAlmostEqual(result[field], round(float(weekly.iloc[-1][field]), 2))
        self.assertAlmostEqual(result["close"], round(float(close.iloc[-1]), 2))


class BreakoutTests(unittest.TestCase):
    def prices(self, tail):
        close = [90.0] * (100 - len(tail)) + tail
        return pd.DataFrame({"Close": close, "High": close}, index=pd.bdate_range("2026-06-01", periods=100))

    old = pd.Series([100.0], index=pd.DatetimeIndex(["2020-01-01"]))

    def test_close_above_old_high_is_a_breakout(self):
        self.assertEqual(breakout(self.prices([101.0, 102.0, 103.0]), self.old), (2, 100.0))

    def test_falling_back_below_the_level_is_not(self):
        self.assertIsNone(breakout(self.prices([101.0, 99.0]), self.old))

    def test_below_old_high_is_not(self):
        self.assertIsNone(breakout(self.prices([99.0]), self.old))


if __name__ == "__main__":
    unittest.main()


class WeeklyHistoryTests(unittest.TestCase):
    def frame(self, index, close):
        return pd.DataFrame({"Close": close, "High": close, "Low": close, "Volume": 1e6}, index=index)

    def test_long_history_is_used_and_recent_weeks_follow_daily_prices(self):
        days = pd.bdate_range("2026-01-05", "2026-12-30")
        weeks = pd.date_range("2018-01-01", "2026-12-28", freq="W-MON")   # Yahoo labels weeks by Monday
        daily = self.frame(days, pd.Series(200.0, days))
        history = self.frame(weeks, pd.Series(100.0, weeks))
        bars = update.weekly_bars(daily, history)
        self.assertGreater(len(bars), 400)
        self.assertEqual(bars["Close"].iloc[-1], 200.0)
        self.assertEqual(bars["Close"].iloc[0], 100.0)
        self.assertTrue(bars.index.is_unique)

    def test_saved_history_is_reused_until_prices_are_restated(self):
        import tempfile, os
        from datetime import date
        days = pd.bdate_range("2026-01-05", "2026-12-30")
        weeks = pd.date_range("2018-01-01", "2026-12-28", freq="W-MON")
        daily = self.frame(days, pd.Series(100.0, days))
        calls = []

        def fetch(symbols):
            calls.append(list(symbols))
            return {s: self.frame(weeks, pd.Series(100.0, weeks)) for s in symbols}

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "h.pkl")
            run = lambda frame: update.load_history(["X"], {"X": frame}, path, fetch, date(2026, 12, 30))
            run(daily)
            run(daily)
            self.assertEqual(len(calls), 1)
            run(self.frame(days, pd.Series(50.0, days)))   # a 1:1 bonus halves all prices
            self.assertEqual(len(calls), 2)
