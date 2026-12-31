import unittest
from datetime import date

from bot import config, fill, message, plan

SUNDAY = date(2027, 1, 3)


def quote(symbol, kind="stock", status="FAIR", close=100.0, d="2027-01-01", **extra):
    return {"s": symbol, "k": kind, "status": status, "close": close, "d": d, **extra}


def run(stocks, trades=(), marks=None):
    data = {"market_date": "2027-01-01", "stocks": stocks}
    marks = marks if marks is not None else {s["s"]: [1, 1] for s in stocks}
    return plan(data, marks, list(trades), SUNDAY)


def position(symbol, kind="breakout", **extra):
    return {"id": f"bot-old-{symbol}", "type": "bot", "s": symbol, "kind": kind, "status": "open",
            "price": 100.0, "units": 10, "qty": 0, "date": "2026-12-25", "stop": 90.0, "target": 120.0, **extra}


class BotTests(unittest.TestCase):
    def test_buys_only_cheap_etfs_and_breakout_stocks_in_the_watchlist(self):
        stocks = [quote("ETF", "etf", "CHEAP"), quote("DEARETF", "etf"), quote("BO", bo=1, atr=5.0),
                  quote("CHEAPSTOCK", status="CHEAP"), quote("REMOVED", "etf", "CHEAP")]
        marks = {s["s"]: [0 if s["s"] == "REMOVED" else 1, 1] for s in stocks}
        changed, _, _ = run(stocks, marks=marks)
        self.assertEqual([r["s"] for r in changed], ["BO", "ETF"])
        self.assertEqual((changed[0]["stop"], changed[0]["target"], changed[0]["units"]), (90.0, 120.0, 100))
        self.assertTrue(all(r["qty"] == 0 for r in changed))

    def test_exits_at_stop_target_or_sell_opportunity(self):
        stocks = [quote("LOW", close=89.0), quote("HIGH", close=121.0), quote("ETF", "etf", "COSTLY", 110.0),
                  quote("LOSSETF", "etf", "COSTLY", 95.0)]
        held = [position("LOW"), position("HIGH"), position("ETF", "etf"), position("LOSSETF", "etf")]
        changed, _, _ = run(stocks, held)
        self.assertEqual({r["s"]: r["reason"] for r in changed},
                         {"LOW": "Stop-loss", "HIGH": "Target", "ETF": "In profit and costly"})

    def test_a_second_run_places_nothing_more(self):
        stocks = [quote("BO", bo=0, atr=5.0)]
        first, _, _ = run(stocks)
        self.assertEqual(run(stocks, first)[0], [])

    def test_orders_queue_on_sunday_and_fill_next_trading_day_at_the_open(self):
        queued, _, _ = run([quote("BO", bo=0, atr=5.0)])
        self.assertEqual(queued[0]["status"], "pending")
        self.assertEqual(fill(queued, {"BO": 104.0}, SUNDAY)[0], [])          # not the same day
        self.assertEqual(fill(queued, {}, date(2027, 1, 4))[0], [])           # holiday: waits
        done = fill(queued, {"BO": 104.0}, date(2027, 1, 4))[0][0]
        self.assertEqual((done["status"], done["price"], done["stop"], done["target"], done["date"]),
                         ("open", 104.0, 94.0, 124.0, "2027-01-04"))
        selling, _, _ = run([quote("BO", close=121.0)], [position("BO")])
        self.assertEqual(selling[0]["status"], "closing")
        sold = fill(selling, {"BO": 118.0}, date(2027, 1, 4))[0][0]
        self.assertEqual((sold["status"], sold["exit_price"]), ("closed", 118.0))

    def test_averages_a_cheap_etf_only_below_five_percent(self):
        held = [position("ETF", "etf")]
        for close, expected in ((96.0, []), (95.0, []), (94.9, ["ETF"])):
            changed, _, _ = run([quote("ETF", "etf", "CHEAP", close)], held)
            self.assertEqual([r["s"] for r in changed], expected, close)
        two = held + [position("ETF", "etf", id="bot-older", price=90.0)]   # average 95
        self.assertEqual(run([quote("ETF", "etf", "CHEAP", 91.0)], two)[0], [])
        self.assertEqual(len(run([quote("ETF", "etf", "CHEAP", 90.0)], two)[0]), 1)
        self.assertEqual(run([quote("ETF", "etf", "FAIR", 80.0)], held)[0], [])
        self.assertEqual(run([quote("BO", close=92.0, bo=0, atr=5.0)], [position("BO")])[0], [])

    def test_no_order_without_atr_or_when_too_expensive(self):
        changed, _, skipped = run([quote("NOATR", bo=0), quote("MRF", "etf", "CHEAP", 20000.0)])
        self.assertEqual(changed, [])
        self.assertEqual(len(skipped), 2)

    def test_trailing_exit_replaces_the_target(self):
        trail = {"id": "bot-config", "type": "bot-config", "exit": "ema9low"}
        changed, _, _ = run([quote("BO", bo=0, atr=5.0)], [trail])
        self.assertTrue(changed[0]["trail"])
        self.assertNotIn("target", changed[0])
        held = [position("UP", trail=True), position("DOWN", trail=True)]
        closed, _, _ = run([quote("UP", close=200.0, e9lo=180.0), quote("DOWN", close=105.0, e9lo=108.0)], held)
        self.assertEqual({r["s"]: r["reason"] for r in closed}, {"DOWN": "EMA 9 low trail"})

    def test_off_by_default_and_message_says_it_is_simulated(self):
        self.assertFalse(config([])["on"])
        self.assertIn("Nothing was sent to a broker", message([], [], "2027-01-01"))


if __name__ == "__main__":
    unittest.main()
