from datetime import date, timedelta
import unittest

import pandas as pd

from stockhub_api_feed import validate_payload


def sample_payload(symbol="NML", count=30):
    start = date(2026, 11, 10)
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


if __name__ == "__main__":
    unittest.main()
