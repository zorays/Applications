import unittest
from legacy_research import summarize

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

    def test_invalid_weights(self):
        with self.assertRaises(ValueError):
            summarize({"target_weights_pct":{"FABL":90}}, {})
