"""Offline tests for displayed StockHub table conversion."""
import unittest
from datetime import date, timedelta
from stockhub_local_collect import make_export
from stockhub_ingest import unpack_export, validate
import json


def sample_table():
    lines = ["TRADE DATE\tOPEN\tHIGH\tLOW\tCLOSE\tVOLUME\tDAY %"]
    day = date(2026, 12, 21)
    for i in range(30):
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        lines.append(f"{day.isoformat()}\t10.00\t12.00\t9.00\t11.00\t1,000\t+1%")
        day -= timedelta(days=1)
    return "\n".join(lines)


class StockHubCollectorTests(unittest.TestCase):
    def test_round_trip(self):
        payload = make_export("NML", sample_table(), date(2026, 12, 21))
        csv_data, audit = unpack_export("NML", json.dumps(payload).encode())
        frame = validate("NML", csv_data, audit, date(2026, 12, 21))
        self.assertEqual(len(frame), 30)
        self.assertEqual(frame.iloc[-1]["volume"], 1000)

    def test_reject_wrong_or_incomplete_table(self):
        for symbol, table in [("../NML", sample_table()), ("NML", "Loading OHLCV bars"),
                              ("NML", sample_table().replace("12.00", "8.00", 1))]:
            with self.assertRaises(ValueError):
                make_export(symbol, table, date(2026, 12, 21))

    def test_reject_tampering(self):
        payload = make_export("NML", sample_table(), date(2026, 12, 21))
        payload["csv"] += "tampered"
        csv_data, audit = unpack_export("NML", json.dumps(payload).encode())
        with self.assertRaises(ValueError):
            validate("NML", csv_data, audit, date(2026, 12, 21))


if __name__ == "__main__":
    unittest.main()
