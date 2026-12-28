import io
import json
import unittest
from unittest.mock import patch

from send_weekly_report import build_report, parse_watchlist, send_report, synced_watchlist


def stock(symbol, status, status_w, score, score_w, liquid=True, kind="stock"):
    return {
        "s": symbol,
        "k": kind,
        "close": 100,
        "rsi": 25,
        "e9": 105,
        "e20": 110,
        "e50": 120,
        "status": status,
        "status_w": status_w,
        "score": score,
        "score_w": score_w,
        "liq": liquid,
    }


class WeeklyReportTests(unittest.TestCase):
    def test_watchlist_secret_is_normalized_and_deduplicated(self):
        self.assertEqual(parse_watchlist("tcs, infy TCS"), ["TCS", "INFY"])
        self.assertEqual(parse_watchlist("  "), [])

    def test_synced_watchlist_reads_symbols_from_the_matching_gist(self):
        gist_list = [{
            "id": "abc123",
            "created_at": "2026-12-01T12:00:00Z",
            "files": {"nse-watchlist.json": {"filename": "nse-watchlist.json"}},
        }]
        gist = {"files": {"nse-watchlist.json": {
            "content": json.dumps({"symbols": ["tcs", "INFY", "TCS"], "trades": {"encrypted": True}})
        }}}

        def response(payload):
            return io.BytesIO(json.dumps(payload).encode())

        with patch("send_weekly_report.urlopen", side_effect=[response(gist_list), response(gist)]):
            self.assertEqual(synced_watchlist("gist-token"), ["TCS", "INFY"])

    def test_synced_watchlist_without_token_uses_no_remote_request(self):
        with patch("send_weekly_report.urlopen") as urlopen:
            self.assertIsNone(synced_watchlist(""))
        urlopen.assert_not_called()

    def test_report_contains_personal_watchlist_changes_and_cheap_picks(self):
        data = {
            "market_date": "2026-12-25",
            "stocks": [
                stock("TCS", "CHEAP", "FAIR", 20, 40),
                stock("INFY", "FAIR", "FAIR", 40, 45),
            ],
        }

        report = build_report(data, ["TCS", "INFY", "UNKNOWN"])

        self.assertIn("TCS: FAIR → CHEAP", report)
        self.assertIn("Cheap in your watchlist\n• TCS", report)
        self.assertNotIn("UNKNOWN", report)

    def test_market_section_excludes_illiquid_symbols_and_indices(self):
        data = {
            "market_date": "2026-12-25",
            "stocks": [
                stock("CHEAP", "CHEAP", "FAIR", 25, 45),
                stock("ILLIQUID", "CHEAP", "FAIR", 20, 40, liquid=False),
                stock("INDEX", "CHEAP", "FAIR", 20, 40, kind="index"),
            ],
        }

        report = build_report(data, [])

        self.assertIn("Becoming cheap on NSE\n• CHEAP", report)
        self.assertNotIn("ILLIQUID", report)
        self.assertNotIn("INDEX", report)

    def test_missing_repository_secrets_fails_before_sending(self):
        with self.assertRaisesRegex(RuntimeError, "TELEGRAM_BOT_TOKEN"):
            send_report("test", "", "")


if __name__ == "__main__":
    unittest.main()
