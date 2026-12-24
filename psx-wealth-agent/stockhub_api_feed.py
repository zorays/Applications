"""Fetch StockHub's displayed 30-bar database history for the public research watchlist.

Uses the broker's same-origin read-only historical endpoint, with no login
credentials or session cookies. Each response is validated before it is
written to the independent research directory. Existing files are retained
when an individual symbol request fails.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from agent import normalize
from psx_dps_feed import read_watchlist

PKT = ZoneInfo("Asia/Karachi")
BASE_URL = "https://portal.stockhubsecurities.com/api/multi-market/ohlcv"
APPROVED_WATCHLIST_URL = "https://zorayskhalid.com/wp-json/zpsx/v1/watchlist"
MAX_WATCHLIST = 100
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9]{1,11}$")
MAX_BARS = 30
FIELDS = ["date", "open", "high", "low", "close", "volume"]


def validate_payload(symbol: str, payload: object, today: date) -> pd.DataFrame:
    if not SYMBOL_RE.fullmatch(symbol):
        raise ValueError("Invalid watchlist ticker")
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise ValueError("Unexpected StockHub response")
    if str(payload.get("symbol", "")).upper() != symbol:
        raise ValueError("Response ticker mismatch")
    rows = payload.get("bars")
    if not isinstance(rows, list) or len(rows) < MAX_BARS:
        raise ValueError("StockHub did not return 30 database bars")
    frame = pd.DataFrame(rows)
    frame = frame.rename(columns={"trade_date": "date"})
    frame = normalize(frame[FIELDS], min_bars=MAX_BARS)
    if len(frame) != MAX_BARS:
        raise ValueError("Expected exactly 30 unique valid database bars")
    if frame["date"].dt.date.max() > today:
        raise ValueError("Future StockHub bar")
    if (today - frame["date"].iloc[-1].date()).days > 7:
        raise ValueError("Stale StockHub history")
    if (frame["volume"] != frame["volume"].astype("int64")).any():
        raise ValueError("Non-integer volume")
    frame["volume"] = frame["volume"].astype("int64")
    return frame


def fetch_symbol(session: requests.Session, symbol: str, today: date,
                 timeout: float = 20.0) -> pd.DataFrame:
    response = session.get(
        BASE_URL,
        params={"symbol": symbol, "limit": MAX_BARS},
        timeout=timeout,
        headers={"Accept": "application/json", "User-Agent": "PSX-Research/1.0"},
    )
    response.raise_for_status()
    return validate_payload(symbol, response.json(), today)


def load_approved_extensions(session: requests.Session) -> list[str]:
    """Read only admin-approved additions from the public WordPress endpoint."""
    try:
        response = session.get(APPROVED_WATCHLIST_URL, timeout=15.0,
                               headers={"Accept": "application/json"})
        response.raise_for_status()
        payload = response.json()
        symbols = payload.get("symbols") if isinstance(payload, dict) else None
        if not isinstance(symbols, list):
            raise ValueError("Unexpected approved-watchlist response")
        result = []
        seen = set()
        for item in symbols:
            symbol = str(item).upper()
            if not SYMBOL_RE.fullmatch(symbol):
                raise ValueError("Invalid approved ticker")
            if symbol not in seen:
                seen.add(symbol)
                result.append(symbol)
        return result
    except (requests.RequestException, ValueError, json.JSONDecodeError) as exc:
        print(f"Approved WordPress extensions unavailable ({type(exc).__name__}); "
              "using the repository watchlist only")
        return []


def collect(session: requests.Session, symbols: list[str], directory: Path,
            today: date, pause: float = 0.25) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    completed, errors = [], {}
    for index, symbol in enumerate(symbols):
        try:
            frame = fetch_symbol(session, symbol, today)
            path = directory / (symbol + ".csv")
            temp = path.with_suffix(".csv.tmp")
            temp.write_text(frame.to_csv(index=False, date_format="%Y-%m-%d"),
                            encoding="utf-8")
            temp.replace(path)
            completed.append(symbol)
            print(f"{symbol}: validated {len(frame)} StockHub database bars "
                  f"through {frame['date'].iloc[-1].date()}")
        except (requests.RequestException, ValueError, KeyError, TypeError,
                json.JSONDecodeError) as exc:
            errors[symbol] = type(exc).__name__
            print(f"{symbol}: StockHub history unavailable ({type(exc).__name__}); "
                  "prior validated file retained")
        if index + 1 < len(symbols) and pause:
            time.sleep(pause)
    summary = {
        "source": "StockHub database OHLCV",
        "generated_at_pakistan": datetime.now(PKT).isoformat(),
        "requested": len(symbols),
        "completed": len(completed),
        "missing": len(symbols) - len(completed),
        "symbols": completed,
        "errors": errors,
        "history_limit": MAX_BARS,
    }
    (directory / "stockhub_collection_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    if not completed:
        raise RuntimeError("StockHub returned no validated watchlist histories")
    return summary


def merge_research_watchlists(base: list[str], legacy: list[str], extensions: list[str]) -> tuple[list[str], list[str]]:
    """Reserve capacity for repository research without deleting approved additions."""
    required = list(dict.fromkeys(base + legacy))
    if len(required) > MAX_WATCHLIST:
        raise ValueError("Repository research watchlists exceed StockHub request ceiling")
    combined = list(dict.fromkeys(required + extensions))
    return combined[:MAX_WATCHLIST], combined[MAX_WATCHLIST:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--watchlist", default="watchlist.txt")
    parser.add_argument("--legacy-watchlist", default=str(Path(__file__).with_name("legacy_watchlist.txt")))
    parser.add_argument("--output", default="data/independent_psx")
    parser.add_argument("--merged-watchlist", default="data/approved_watchlist.txt")
    args = parser.parse_args()
    base_symbols = read_watchlist(args.watchlist)
    legacy_symbols = read_watchlist(args.legacy_watchlist)
    with requests.Session() as session:
        extensions = load_approved_extensions(session)
        symbols, deferred = merge_research_watchlists(base_symbols, legacy_symbols, extensions)
        if deferred:
            print(f"StockHub request ceiling reached; {len(deferred)} approved dashboard additions deferred (not deleted): " + ", ".join(deferred))
        if args.merged_watchlist:
            merged_path = Path(args.merged_watchlist)
            merged_path.parent.mkdir(parents=True, exist_ok=True)
            merged_path.write_text("\n".join(symbols) + "\n", encoding="utf-8")
        summary = collect(session, symbols, Path(args.output),
                          datetime.now(PKT).date())
    legacy_added = len(set(legacy_symbols) - set(base_symbols))
    print(f"Research universe: {len(base_symbols)} core symbols + "
          f"{legacy_added} legacy watch-only additions + "
          f"{len(symbols) - len(base_symbols) - legacy_added} approved dashboard extensions")
    print(f"StockHub coverage {summary['completed']}/{summary['requested']}")


if __name__ == "__main__":
    main()
