import unittest
from types import SimpleNamespace

import pandas as pd

from screen import yahoo_unavailable
from update import DELISTED_ETFS, is_cheap_week, downloaded_frame, sheet_rows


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


if __name__ == "__main__":
    unittest.main()
