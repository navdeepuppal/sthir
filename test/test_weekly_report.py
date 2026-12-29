import unittest

from send_weekly_report import build_report, send_report


def stock(symbol, status="CHEAP", close=100, up=""):
    return {"s": symbol, "k": "stock", "close": close, "rsi": 25, "e9": 105, "e20": 110, "e50": 120,
            "status": status, "score": 20, "up": up}


def trade(symbol, price):
    return {"id": symbol.lower(), "s": symbol, "price": price, "qty": 1, "date": "2026-12-01"}


class WeeklyReportTests(unittest.TestCase):
    def test_report_lists_only_the_cheap_now_group(self):
        data = {"market_date": "2026-12-25", "stocks": [
            stock("NEW"), stock("REMOVED"), stock("FAIR", "FAIR"), stock("DIP", "FAIR"), stock("HELD")]}
        marks = {"NEW": [1, 1], "REMOVED": [0, 2], "FAIR": [1, 1], "DIP": [1, 1], "HELD": [1, 1]}

        report = build_report(data, marks, [trade("DIP", 120), trade("HELD", 100)])

        self.assertIn("NEW", report)
        self.assertIn("DIP", report)
        for symbol in ("REMOVED", "FAIR ", "HELD"):
            self.assertNotIn("• " + symbol, report)

    def test_missing_details_fail_before_sending(self):
        with self.assertRaisesRegex(RuntimeError, "missing"):
            send_report("test", "", "")


if __name__ == "__main__":
    unittest.main()
