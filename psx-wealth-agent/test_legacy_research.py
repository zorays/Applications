import unittest
from legacy_research import summarize, supplement_watch_only

class LegacyResearchTests(unittest.TestCase):
    def test_missing_data_never_approved(self):
        result = summarize({"target_weights_pct":{"FABL":100}}, {})
        self.assertEqual(result["coverage"], 0)
        self.assertEqual(result["rows"][0]["status"], "DATA_MISSING")
        self.assertFalse(result["rows"][0]["buy_approved"])

    def test_rank_clean_before_warning_and_keep_full_score_null(self):
        def item(s, warning):
            return {"symbol":s, "mean_reversion_research_component_out_of_20":20,
                    "technical_component_out_of_15":15, "warnings":warning}
        result = summarize({"target_weights_pct":{"FABL":50,"AGTL":50}},
                           {"results":[item("FABL",["stale"]), item("AGTL",[])]})
        self.assertEqual(result["rows"][0]["symbol"], "AGTL")
        self.assertEqual(result["rows"][0]["technical_observations_out_of_35"], 35)
        self.assertIsNone(result["rows"][0]["full_score"])
        self.assertEqual(result["buy_approvals"], 0)

    def test_pending_names_reported_without_allocation_or_buy_approval(self):
        goal = {"target_weights_pct": {"FABL": 100},
                "watch_only_pending_historical_confirmation": ["KTML", "REWM", "TRSM"]}
        verdict = {"results": [{"symbol": "KTML", "technical_component_out_of_15": 12,
                                "setup": "WATCH", "close_pkr": 100.0}]}
        result = summarize(goal, verdict)
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(len(result["watch_only"]), 3)
        self.assertEqual(result["watch_only"][0]["momentum_out_of_15"], 12)
        self.assertEqual(result["watch_only"][1]["status"], "DATA_MISSING")
        self.assertTrue(all(row["target_weight_pct"] == 0 and not row["buy_approved"]
                            and row["full_score"] is None for row in result["watch_only"]))
        self.assertEqual(result["buy_approvals"], 0)

    def test_watch_only_independent_history_is_read_only_and_stale_is_ignored(self):
        from datetime import date, timedelta
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import pandas as pd
        today = date(2026, 12, 24)
        with TemporaryDirectory() as root:
            for symbol, lag in [("KTML", 0), ("REWM", 30)]:
                bars = []
                for i in range(30):
                    day = today - timedelta(days=29-i+lag)
                    close = 100 + i / 10
                    bars.append({"date": day.isoformat(), "open": close, "high": close+1,
                                 "low": close-1, "close": close, "volume": 100000})
                pd.DataFrame(bars).to_csv(Path(root) / f"{symbol}.csv", index=False)
            goal = {"target_weights_pct": {"FABL": 100},
                    "watch_only_pending_historical_confirmation": ["KTML", "REWM", "TRSM"]}
            result = summarize(goal, supplement_watch_only(goal, {}, root, today))
            by_symbol = {row["symbol"]: row for row in result["watch_only"]}
            self.assertIsNotNone(by_symbol["KTML"]["momentum_out_of_15"])
            self.assertEqual(by_symbol["REWM"]["status"], "DATA_MISSING")
            self.assertEqual(by_symbol["TRSM"]["status"], "DATA_MISSING")
            self.assertFalse(by_symbol["KTML"]["buy_approved"])

    def test_invalid_weights(self):
        with self.assertRaises(ValueError):
            summarize({"target_weights_pct":{"FABL":90}}, {})
