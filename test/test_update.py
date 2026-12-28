import unittest
from types import SimpleNamespace

from update import is_cheap_week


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


if __name__ == "__main__":
    unittest.main()
