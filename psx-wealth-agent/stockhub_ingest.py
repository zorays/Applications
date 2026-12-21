"""Import owner-exported StockHub OHLCV from the private Drive inbox.

No broker login, session tokens or trading endpoints are used. The source is
provisional and cannot generate automatic entry or exit alerts.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from agent import MIN_BARS, normalize
from drive_ingest import download_csv, list_drive_files
from psx_dps_feed import read_watchlist

SOURCE = "stockhub_manual_provisional"
PKT = ZoneInfo("Asia/Karachi")
SUFFIX = ".stockhub.json"


def select_exports(items, symbols):
    selected = {}
    for item in items:
        name = item.get("name", "")
        if not isinstance(name, str) or not name.endswith(SUFFIX):
            continue
        symbol = name[:-len(SUFFIX)]
        if symbol not in symbols or item.get("mimeType") not in (
            "application/json", "application/octet-stream", "text/plain"
        ):
            continue
        if symbol not in selected or item.get("modifiedTime", "") > selected[symbol].get("modifiedTime", ""):
            selected[symbol] = item
    return selected


def unpack_export(symbol, payload):
    if len(payload) > 100_000:
        raise ValueError("Oversized StockHub export")
    meta = json.loads(payload)
    if not isinstance(meta, dict) or meta.get("symbol") != symbol or meta.get("source") != SOURCE:
        raise ValueError("StockHub export identity mismatch")
    csv_text = meta.get("csv")
    if not isinstance(csv_text, str):
        raise ValueError("Missing CSV")
    csv_data = csv_text.encode("utf-8")
    audit = json.dumps({k: v for k, v in meta.items() if k != "csv"}).encode("utf-8")
    return csv_data, audit


def validate(symbol, csv_data, audit_data, today):
    if len(csv_data) > 5_000_000 or len(audit_data) > 100_000:
        raise ValueError("Oversized export")
    meta = json.loads(audit_data)
    if (not isinstance(meta, dict) or meta.get("symbol") != symbol
        or meta.get("source") != SOURCE
        or meta.get("csv_sha256") != hashlib.sha256(csv_data).hexdigest()):
        raise ValueError("StockHub provenance or checksum mismatch")
    raw = pd.read_csv(io.BytesIO(csv_data), encoding="utf-8-sig")
    if list(raw.columns) != ["date", "open", "high", "low", "close", "volume"]:
        raise ValueError("Unexpected CSV columns")
    if not MIN_BARS <= len(raw) <= 300 or meta.get("row_count") != len(raw):
        raise ValueError("Invalid row count")
    dates = pd.to_datetime(raw["date"], errors="raise")
    if (dates.dt.tz is not None or dates.duplicated().any()
        or (dates.dt.weekday >= 5).any() or (dates.dt.date > today).any()):
        raise ValueError("Invalid session dates")
    for col in ("open", "high", "low", "close", "volume"):
        raw[col] = pd.to_numeric(raw[col], errors="raise")
        if not raw[col].map(lambda v: pd.notna(v) and float("-inf") < v < float("inf")).all():
            raise ValueError("Nonfinite OHLCV")
    if (raw["volume"] != raw["volume"].astype("int64")).any() or (raw["volume"] < 0).any():
        raise ValueError("Invalid volume")
    raw["date"] = dates
    clean = normalize(raw, min_bars=MIN_BARS)
    if len(clean) != len(raw):
        raise ValueError("Invalid candles")
    if (today - clean["date"].iloc[-1].date()).days > 7:
        raise ValueError("Stale StockHub export")
    return clean


def import_one(directory, symbol, csv_data, audit_data, today):
    incoming = validate(symbol, csv_data, audit_data, today)
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / (symbol + ".csv")
    prior = None
    if dest.exists():
        raw = pd.read_csv(dest)
        prior = normalize(raw, min_bars=MIN_BARS)
        if len(prior) != len(raw):
            raise ValueError("Existing history invalid")
    # Existing source wins on overlapping dates. Never replace exchange bars.
    added = incoming if prior is None else incoming[~incoming["date"].isin(prior["date"])]
    merged = incoming if prior is None else pd.concat([prior, added], ignore_index=True)
    merged = normalize(merged, min_bars=MIN_BARS).tail(300)
    dest.write_text(merged.to_csv(index=False), encoding="utf-8")
    state_path = directory / "ocr_sources.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    if not isinstance(state, dict):
        raise ValueError("Invalid provenance state")
    if len(added):
        old = state.get(symbol, {})
        dates = set(old.get("ocr_dates", [])) if isinstance(old, dict) else set()
        dates.update(added["date"].dt.strftime("%Y-%m-%d"))
        state[symbol] = {"source": SOURCE, "verification": SOURCE,
                         "ocr_dates": sorted(dates), "research_only": True}
        state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return len(added)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--watchlist", default="watchlist.txt")
    parser.add_argument("--output", default="data")
    parser.add_argument("--local-dir", help="Read owner-exported local JSON files instead of Drive")
    args = parser.parse_args()
    if args.local_dir:
        directory = Path(args.local_dir)
        if not directory.is_dir():
            parser.error("Local export directory not found")
        today = datetime.now(PKT).date()
        count = 0
        for symbol in read_watchlist(args.watchlist):
            source = directory / (symbol + SUFFIX)
            if not source.is_file():
                continue
            try:
                if source.stat().st_size > 100_000:
                    raise ValueError("Oversized export")
                csv_data, audit_data = unpack_export(symbol, source.read_bytes())
                added = import_one(Path(args.output), symbol, csv_data, audit_data, today)
                count += 1
                print(f"{symbol}: StockHub provisional export imported, {added} new rows")
            except Exception as exc:
                print(symbol + ": StockHub export skipped (" + type(exc).__name__ + ")")
        print(f"StockHub local exports imported: {count}")
        return
    folder = os.environ.get("GDRIVE_FOLDER_ID", "").strip()
    secret = os.environ.get("GDRIVE_SERVICE_ACCOUNT_JSON", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,256}", folder) or not secret:
        raise SystemExit("Private Drive reader is not configured")
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.service_account import Credentials
    try:
        session = AuthorizedSession(Credentials.from_service_account_info(
            json.loads(secret), scopes=["https://www.googleapis.com/auth/drive.readonly"]))
        exports = select_exports(list_drive_files(session, folder), set(read_watchlist(args.watchlist)))
        today = datetime.now(PKT).date()
        count = 0
        for symbol, item in sorted(exports.items()):
            try:
                csv_data, audit_data = unpack_export(symbol, download_csv(session, item))
                added = import_one(Path(args.output), symbol, csv_data, audit_data, today)
                count += 1
                print(f"{symbol}: StockHub provisional export imported, {added} new rows")
            except Exception as exc:
                print(symbol + ": StockHub export skipped (" + type(exc).__name__ + ")")
        print(f"StockHub manual exports imported: {count}")
    except Exception as exc:
        raise SystemExit("StockHub Drive import failed: " + type(exc).__name__) from None


if __name__ == "__main__":
    main()
