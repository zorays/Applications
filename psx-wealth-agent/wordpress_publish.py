"""Publish a limited, signed public research snapshot from independent PSX bars."""
import argparse
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

import pandas as pd
from agent import analyze, normalize
from psx_dps_feed import read_watchlist

PKT = ZoneInfo("Asia/Karachi")


def percentage(close, sessions):
    if len(close) <= sessions:
        return None
    value = 100 * (float(close.iloc[-1]) / float(close.iloc[-1-sessions]) - 1)
    return round(value, 2) if math.isfinite(value) else None


def build_snapshot(reference_dir, symbols, now):
    rows = []
    for symbol in symbols:
        path = Path(reference_dir) / (symbol + ".csv")
        if not path.is_file():
            continue
        try:
            bars = normalize(pd.read_csv(path), min_bars=30)
            result = analyze(symbol, bars, today=now.date())
            last = datetime.fromisoformat(result["last_bar"]).date()
            if not 0 <= (now.date() - last).days <= 7:
                continue
            row = {
                "symbol": symbol, "last_bar": last.isoformat(),
                "close_pkr": result["close_pkr"], "setup": result["setup"],
                "technical_score": result["technical_component_out_of_15"],
                "rsi14": result["rsi14"], "sma20": result["sma20"],
                "ema10": result["ema10"], "ema21": result["ema21"],
                "history_bars": min(len(bars), 300),
                "momentum_checks": result["indicators"],
                "mean_reversion_checks": result["mean_reversion_checks"],
                "mean_reversion_score": result["mean_reversion_research_component_out_of_20"],
                "mean_reversion_state": result["mean_reversion_state"],
                "return_5d_pct": percentage(bars["close"], 5),
                "return_20d_pct": percentage(bars["close"], 20),
            }
            rows.append(row)
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            print(f"Skipping invalid independent history for {symbol}")
    if not rows:
        return None
    as_of = max(r["last_bar"] for r in rows)
    cutoff = (datetime.fromisoformat(as_of).date() - timedelta(days=7)).isoformat()
    rows = [r for r in rows if r["last_bar"] >= cutoff]
    rows.sort(key=lambda r: (r["return_20d_pct"] is None, -(r["return_20d_pct"] or 0), r["symbol"]))
    return {"schema_version": 1, "as_of": as_of,
            "generated_at": now.isoformat(), "rows": rows}


def signature(secret, timestamp, body):
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def publish(endpoint, secret, payload, timestamp):
    url = urlparse(endpoint)
    if (url.scheme != "https" or url.hostname not in ("zorayskhalid.com", "www.zorayskhalid.com")
        or url.username or url.password or url.port not in (None, 443)
        or url.path != "/wp-json/zpsx/v1/reports" or url.query or url.fragment):
        raise ValueError("Endpoint must be the HTTPS Zorays Khalid WordPress ingestion URL")
    if len(secret) < 32:
        raise ValueError("Signing secret must have at least 32 characters")
    body = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode()
    request = Request(endpoint, data=body, method="POST", headers={
        "Content-Type": "application/json", "X-ZPSX-Timestamp": timestamp,
        "X-ZPSX-Signature": signature(secret, timestamp, body),
    })
    with build_opener(NoRedirect()).open(request, timeout=30) as response:
        result = json.loads(response.read(100000))
    if not result.get("ok") or result.get("rows") != len(payload["rows"]):
        raise ValueError("WordPress did not confirm the expected report")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference-dir", default="data/independent_psx")
    parser.add_argument("--watchlist", default="watchlist.txt")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    now = datetime.now(PKT)
    snapshot = build_snapshot(args.reference_dir, read_watchlist(args.watchlist, max_symbols=100), now)
    if not snapshot:
        print("No fresh independent PSX histories. Existing website content retained.")
        return
    if args.preview:
        print(json.dumps(snapshot, indent=2, allow_nan=False))
        return
    if os.getenv("ZPSX_PUBLIC_DATA_LICENSED", "").lower() != "true":
        print("Public data publication is disabled until redistribution rights are confirmed.")
        return
    endpoint = os.getenv("ZPSX_WP_ENDPOINT", "")
    secret = os.getenv("ZPSX_INGEST_SECRET", "")
    if not endpoint or not secret:
        raise SystemExit("WordPress endpoint and signing secret must both be configured.")
    result = publish(endpoint, secret, snapshot, str(int(now.timestamp())))
    print(f"Published {result['rows']} research rows for {result['date']}.")


if __name__ == "__main__":
    main()
