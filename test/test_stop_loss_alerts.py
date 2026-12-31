import unittest
from unittest.mock import patch

from send_stop_loss_alerts import send_alerts, triggered_trades


def trade(symbol, stop, **changes):
    return {"id": symbol.lower(), "s": symbol, "price": 100, "qty": 1, "stop_price": stop, **changes}


class StopLossAlertTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "market_date": "2026-12-28",
            "stocks": [
                {"s": "HIT", "n": "Hit Ltd", "k": "stock", "close": 90},
                {"s": "SAFE", "n": "Safe Ltd", "k": "stock", "close": 95},
                {"s": "ETF", "n": "ETF", "k": "etf", "close": 80},
            ],
        }

    def test_only_new_stock_stop_triggers_are_selected(self):
        trades = [
            trade("HIT", 90),
            trade("SAFE", 90),
            trade("ETF", 100),
            trade("HIT", 100, stop_alert_sent=True),
            trade("HIT", 100, **{"del": True}),
            trade("HIT", 100, type="sell"),
        ]

        found = triggered_trades(self.data, trades)

        self.assertEqual([item[0]["id"] for item in found], ["hit"])

    def test_ema9_low_stop_follows_the_latest_figure(self):
        self.data["stocks"][1]["e9lo"] = 96
        found = triggered_trades(self.data, [trade("SAFE", 80, stop_type="ema9low")])
        self.assertEqual(len(found), 1)

    def test_successful_alert_is_marked_and_not_sent_again(self):
        state = {"marks": {}, "trades": [trade("HIT", 90)]}
        sent = []
        with patch("send_stop_loss_alerts.save_trade_alert") as save:
            count = send_alerts(
                self.data, state, {"token": "token", "chat_id": "chat"}, "key",
                sender=lambda text, token, chat: sent.append(text),
            )
            again = send_alerts(
                self.data, state, {"token": "token", "chat_id": "chat"}, "key",
                sender=lambda text, token, chat: sent.append(text),
            )

        self.assertEqual((count, again), (1, 0))
        self.assertEqual(len(sent), 1)
        self.assertIn("no trade was placed automatically", sent[0])
        save.assert_called_once_with("key", "hit")


if __name__ == "__main__":
    unittest.main()
