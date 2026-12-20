"""Synthetic fixtures only; never import or publish licensed StockHub data."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd

from agent import analyze, load_prices, normalize
from alerts import candidate
from stockhub_ingest import (SOURCE, RateLimitedSession, import_one, make_audit,
                             run_import, select_exports, unpack_export, validate)

TODAY = date(2026, 12, 20)
SYMBOLS = "NML NCPL NPL GTYR SEARL PTC ZAL".split()


def fixture(bars, end="2026-12-18", start_price=100):
    days = pd.bdate_range(end=end, periods=bars)
    return pd.DataFrame([{"date": day.strftime("%Y-%m-%d"), "open": start_price + i/10,
                          "high": start_price + i/10 + 2, "low": start_price + i/10 - 1,
                          "close": start_price + i/10 + 1, "volume": 100000 + i}
                         for i, day in enumerate(days)])


def csv_bytes(frame):
    return frame.to_csv(index=False).encode()


class StockHubTests(unittest.TestCase):
    def test_seven_symbols_120_30_and_engine_compatibility(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for i, symbol in enumerate(SYMBOLS):
                with self.subTest(symbol=symbol):
                    count = 120 if i % 2 == 0 else 30
                    data = csv_bytes(fixture(count))
                    self.assertEqual(import_one(out, symbol, data, make_audit(symbol, data), TODAY), count)
                    result = analyze(symbol, load_prices(symbol, "csv", d), TODAY)
                    self.assertEqual(result["validated_bar_count"], count)
                    self.assertIsNone(result["full_verdict_score"])
                    self.assertFalse(result["buy_approved"])
                    if count == 30:
                        self.assertIsNone(result["sma50"])
                        self.assertEqual(result["history_status"], "LIMITED")
                    self.assertIsNone(result["sma200"])
                    self.assertFalse(candidate(result, result["last_bar"]))
                    provenance = json.loads((out / "ocr_sources.json").read_text())[symbol]
                    self.assertEqual(provenance["verification"], SOURCE)
                    self.assertEqual(provenance["coverage"], "PREFERRED" if count == 120 else "FALLBACK")
                    self.assertEqual(provenance["batches"][0]["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(len(list(out.glob("*.csv"))), 7)

    def test_portal_headers_quoted_thousands_and_reverse_order(self):
        frame = fixture(30).rename(columns={"date": "TRADE DATE"})
        frame.columns = [c.upper() for c in frame.columns]
        frame["VOLUME"] = "100,000"
        frame["DAY %"] = "+1.00%"
        data = csv_bytes(frame.iloc[::-1])
        parsed = validate("NML", data, make_audit("NML", data), TODAY)
        self.assertEqual(len(parsed), 30)
        self.assertTrue(parsed.date.is_monotonic_increasing)
        self.assertEqual(parsed.volume.iloc[-1], 100000)

    def test_incremental_cache_idempotence_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            all_rows = fixture(120)
            for i in range(0, 120, 30):
                part = csv_bytes(all_rows.iloc[i:i+30])
                today = all_rows.iloc[i+29]["date"]
                day = date.fromisoformat(today)
                self.assertEqual(import_one(out, "NML", part, make_audit("NML", part), day), 30)
                self.assertEqual(import_one(out, "NML", part, make_audit("NML", part), day), 0)
            before = (out / "NML.csv").read_bytes()
            changed = all_rows.tail(30).copy()
            changed.loc[changed.index[-1], "close"] += 0.5
            data = csv_bytes(changed)
            with self.assertRaisesRegex(ValueError, "Conflicting overlap"):
                import_one(out, "NML", data, make_audit("NML", data), TODAY)
            self.assertEqual(before, (out / "NML.csv").read_bytes())
            state = json.loads((out / "ocr_sources.json").read_text())["NML"]
            self.assertEqual(state["coverage"], "PREFERRED")
            self.assertEqual(len(state["batches"]), 4)

    def test_reject_bad_bars_dates_and_account_columns(self):
        cases = []
        for col, bad in [("close", "NaN"), ("low", 0), ("high", 1),
                         ("volume", -1), ("volume", 1.5), ("open", "inf"),
                         ("date", "2026-12-20"), ("date", "2026-12-21"),
                         ("date", "12/18/2026"), ("date", "2026-12-18T15:30:00")]:
            frame = fixture(30).astype(object)
            frame.loc[0, col] = bad
            cases.append(frame)
        dup = fixture(30); dup.loc[0, "date"] = dup.loc[1, "date"]; cases.append(dup)
        cases += [fixture(29), fixture(30, end="2026-12-01"), fixture(30).assign(account="not allowed")]
        for frame in cases:
            with self.subTest(frame=frame.iloc[0].to_dict()):
                data = csv_bytes(frame)
                with self.assertRaises(ValueError):
                    validate("NML", data, make_audit("NML", data), TODAY)

    def test_completed_session_cutoff_and_sha(self):
        data = csv_bytes(fixture(30))
        with self.assertRaises(ValueError):
            validate("NML", data, make_audit("NML", data), TODAY, date(2026, 12, 17))
        with self.assertRaises(ValueError):
            validate("NML", data, make_audit("PTC", data), TODAY)
        with self.assertRaises(ValueError):
            validate("NML", data + b"\n", make_audit("NML", data), TODAY)

    def test_existing_unverified_data_not_mixed(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            data = csv_bytes(fixture(30))
            (out / "NML.csv").write_bytes(data)
            with self.assertRaisesRegex(ValueError, "matching checksum"):
                import_one(out, "NML", data, make_audit("NML", data), TODAY)

    def test_partial_import_and_private_status(self):
        with tempfile.TemporaryDirectory() as d:
            output = Path(d)
            data = csv_bytes(fixture(30))
            def reader(symbol):
                if symbol == "NML":
                    return data, make_audit(symbol, data)
                raise OSError("private path or credentials should not leak")
            results = run_import(["NML", "ZAL"], output, reader, TODAY, TODAY, "permission-ref")
            self.assertEqual(results["NML"]["status"], "IMPORTED")
            self.assertEqual(results["ZAL"], {"status": "UNAVAILABLE", "reason": "OSError"})
            self.assertNotIn("credentials", (output / "stockhub_import_status.json").read_text())
            env = {**os.environ, "GITHUB_ACTIONS": "true"}
            result = subprocess.run([sys.executable, "stockhub_ingest.py", "--input-dir", d,
                                     "--confirm-authorized", "--permission-reference", "test"],
                                    env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("private-local", result.stderr)

    def test_actual_private_render_preserves_provenance_and_scoring(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            data_dir = out / "data"
            # Use session dates relative to the actual clock so CI remains repeatable.
            from datetime import datetime
            from zoneinfo import ZoneInfo
            from psx_dps_feed import completed_session_date
            now = datetime.now(ZoneInfo("Asia/Karachi"))
            latest = completed_session_date(now)
            data = csv_bytes(fixture(120, end=latest.isoformat()))
            import_one(data_dir, "NML", data, make_audit("NML", data), now.date())
            result = subprocess.run([sys.executable, "agent.py", "--source", "csv",
                                     "--data-dir", str(data_dir), "--symbols", "NML", 
                                     "--output", str(out / "reports")], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            item = json.loads((out / "reports/verdict.json").read_text())["results"][0]
            self.assertEqual(item["stockhub_history_coverage"], "PREFERRED")
            self.assertIn("stockhub_manual_bars_need_independent_verification", item["warnings"])
            self.assertIsNone(item["full_verdict_score"])
            self.assertFalse(item["buy_approved"])
            self.assertFalse(candidate(item, item["last_bar"]))
            self.assertTrue((out / "reports/verdict.md").exists())

    def test_drive_bundle_and_rate_limit(self):
        data = csv_bytes(fixture(30))
        meta = json.loads(make_audit("NML", data)); meta["csv"] = data.decode()
        contents, audit = unpack_export("NML", json.dumps(meta).encode())
        self.assertEqual(len(validate("NML", contents, audit, TODAY)), 30)
        files = [{"name": "NML.stockhub.json", "mimeType": "application/json", "modifiedTime": "2026-12-20"},
                 {"name": "ZAL.stockhub.json", "mimeType": "application/json", "modifiedTime": "2026-12-20"},
                 {"name": "NML.csv", "mimeType": "text/csv"}]
        self.assertEqual(set(select_exports(files, {"NML"})), {"NML"})
        session = Mock()
        session.get.side_effect = [SimpleNamespace(status_code=200), SimpleNamespace(status_code=429)]
        sleeps = []
        rate = RateLimitedSession(session, clock=lambda: 1.0, sleep=sleeps.append)
        rate.get("test")
        rate.get("test")
        self.assertEqual(sleeps, [1.0])
        with self.assertRaises(RuntimeError):
            rate.get("test")
        self.assertEqual(session.get.call_count, 2)


if __name__ == "__main__":
    unittest.main()
