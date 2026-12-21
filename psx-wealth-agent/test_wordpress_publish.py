import hashlib
import hmac
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

import pandas as pd
from wordpress_publish import build_snapshot, percentage, publish, signature


class WordPressPublishTests(unittest.TestCase):
    def test_signature(self):
        self.assertEqual(signature("a" * 32, "123", b"{}"),
                         hmac.new(b"a" * 32, b"123.{}", hashlib.sha256).hexdigest())

    def test_returns(self):
        self.assertEqual(percentage(pd.Series([100, 110, 120]), 2), 20)
        self.assertIsNone(percentage(pd.Series([100]), 5))

    def test_reject_untrusted_endpoint(self):
        for endpoint in ("http://zorayskhalid.com/wp-json/zpsx/v1/reports",
                         "https://evil.example/wp-json/zpsx/v1/reports",
                         "https://zorayskhalid.com@evil.example/wp-json/zpsx/v1/reports"):
            with self.assertRaises(ValueError):
                publish(endpoint, "a" * 32, {}, "123")

    def test_reference_only_and_staleness(self):
        now = datetime(2026, 12, 21, 18, tzinfo=ZoneInfo("Asia/Karachi"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def save(symbol, end):
                rows = []
                for i in range(35):
                    day = end - timedelta(days=34-i)
                    rows.append(dict(date=day.date().isoformat(), open=100+i,
                                     high=102+i, low=99+i, close=101+i, volume=50000))
                pd.DataFrame(rows).to_csv(root / (symbol + ".csv"), index=False)
            save("FRESH", now)
            save("STALE", now - timedelta(days=10))
            save("FUTURE", now + timedelta(days=1))
            snapshot = build_snapshot(root, ["FRESH", "STALE", "FUTURE", "MISSING"], now)
            self.assertEqual([r["symbol"] for r in snapshot["rows"]], ["FRESH"])
            self.assertIn("return_20d_pct", snapshot["rows"][0])
            self.assertEqual(len(snapshot["rows"][0]["momentum_checks"]), 5)
            self.assertEqual(len(snapshot["rows"][0]["mean_reversion_checks"]), 5)
            self.assertIsNone(snapshot["rows"][0]["mean_reversion_score"])
            self.assertNotIn("warnings", snapshot["rows"][0])
            self.assertIsNone(build_snapshot(root, ["STALE"], now))


if __name__ == "__main__":
    unittest.main()
