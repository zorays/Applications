from datetime import date, timedelta
import unittest
from unittest.mock import Mock

import pandas as pd

from stockhub_api_feed import load_approved_extensions, validate_payload, merge_research_watchlists


def sample_payload(symbol="NML", count=30):
    start = date(2026, 11, 22)
    bars = []
    for i in range(count):
        day = start + timedelta(days=i)
        close = 100 + i
        bars.append({
            "trade_date": day.isoformat(),
            "open": close - 0.5,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": 1000 + i,
        })
    return {"status": "success", "symbol": symbol, "bars": bars}


class StockHubAPIFeedTests(unittest.TestCase):
    def test_accepts_exactly_thirty_valid_bars(self):
        frame = validate_payload("NML", sample_payload(), date(2026, 12, 21))
        self.assertEqual(len(frame), 30)
        self.assertEqual(frame.iloc[-1]["close"], 129)
        self.assertTrue(pd.api.types.is_integer_dtype(frame["volume"]))

    def test_rejects_short_or_mismatched_payload(self):
        with self.assertRaises(ValueError):
            validate_payload("NML", sample_payload(count=29), date(2026, 12, 21))
        with self.assertRaises(ValueError):
            validate_payload("NML", sample_payload(symbol="LUCK"), date(2026, 12, 21))

    def test_rejects_invalid_and_future_candle(self):
        payload = sample_payload()
        payload["bars"][4]["high"] = 1
        with self.assertRaises(ValueError):
            validate_payload("NML", payload, date(2026, 12, 21))
        payload = sample_payload()
        payload["bars"][-1]["trade_date"] = "2027-01-01"
        with self.assertRaises(ValueError):
            validate_payload("NML", payload, date(2026, 12, 21))

    def test_legacy_watchlist_merges_with_core_without_duplicate_or_overflow(self):
        from pathlib import Path
        import json
        from psx_dps_feed import read_watchlist
        root = Path(__file__).parent
        core = read_watchlist(str(root / "watchlist.txt"))
        legacy = read_watchlist(str(root / "legacy_watchlist.txt"))
        goal = json.loads((root / "legacy_portfolio_goal.json").read_text())
        self.assertEqual(set(legacy), set(goal["target_weights_pct"]) | set(goal["watch_only_pending_historical_confirmation"]))
        self.assertEqual(len(core), 43)
        merged, deferred = merge_research_watchlists(core, legacy, ["NML", "KTML", "XYZ"])
        self.assertEqual(len(merged), 47)
        self.assertEqual(deferred, [])
        self.assertEqual(merged[:43], core)
        self.assertTrue({"KTML", "REWM", "TRSM"}.issubset(merged))
        self.assertFalse(set(goal["excluded_from_new_buys"]) & set(legacy))

    def test_combined_ceiling_prioritizes_repository_and_defers_dashboard(self):
        base = [f"B{i:02d}" for i in range(43)]
        legacy = ["KTML", "REWM", "TRSM"]
        extensions = [f"X{i:02d}" for i in range(57)]
        merged, deferred = merge_research_watchlists(base, legacy, extensions)
        self.assertEqual(len(merged), 100)
        self.assertEqual(merged[:46], base + legacy)
        self.assertEqual(deferred, extensions[-3:])

    def test_loads_deduplicated_approved_extensions(self):
        response = Mock()
        response.json.return_value = {"status": "success", "symbols": ["NML", "NPL", "NML"]}
        response.raise_for_status.return_value = None
        session = Mock()
        session.get.return_value = response
        self.assertEqual(load_approved_extensions(session), ["NML", "NPL"])
        session.get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
