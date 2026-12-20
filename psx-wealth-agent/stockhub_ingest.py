"""Read only owner-authorized StockHub daily OHLCV; never connect to the broker.

Licensed exports and generated research stay on a private local filesystem.
The optional Drive reader downloads only named, authorized market-data bundles.
No portal credentials, scraping, order routing or automatic brokerage actions.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from agent import MIN_BARS, normalize
from drive_ingest import download_csv, list_drive_files
from psx_dps_feed import NAME, MAX_WATCHLIST, completed_session_date, read_watchlist

SOURCE = "stockhub_manual_provisional"
PKT = ZoneInfo("Asia/Karachi")
SUFFIX = ".stockhub.json"
PREFERRED_BARS = 120
MAX_BARS = 300
MAX_BYTES = 100_000
COLUMNS = ["date", "open", "high", "low", "close", "volume"]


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
    if len(payload) > MAX_BYTES:
        raise ValueError("Oversized StockHub export")
    meta = json.loads(payload)
    if not isinstance(meta, dict) or meta.get("symbol") != symbol or meta.get("source") != SOURCE:
        raise ValueError("StockHub export identity mismatch")
    csv_text = meta.get("csv")
    if not isinstance(csv_text, str):
        raise ValueError("Missing CSV")
    return csv_text.encode("utf-8"), json.dumps({k: v for k, v in meta.items() if k != "csv"}).encode("utf-8")


def parse_csv(csv_data):
    if not csv_data or len(csv_data) > MAX_BYTES:
        raise ValueError("Invalid CSV size")
    raw = pd.read_csv(io.BytesIO(csv_data), encoding="utf-8-sig", dtype=str,
                      keep_default_na=False)
    raw.columns = [str(c).strip().lower().replace(" ", "_") for c in raw.columns]
    raw = raw.rename(columns={"trade_date": "date", "day_%": "day_pct"})
    # Portal table's optional DAY % is informational, never used in analysis.
    if raw.columns.duplicated().any() or set(raw.columns) not in (
        set(COLUMNS), set(COLUMNS) | {"day_pct"}
    ):
        raise ValueError("Unexpected CSV columns; market-only OHLCV required")
    raw = raw[COLUMNS].copy()
    if not MIN_BARS <= len(raw) <= MAX_BARS:
        raise ValueError("Invalid row count; need 30–300 daily sessions")
    return raw


def make_audit(symbol, csv_data):
    """Bind manually obtained CSV bytes to their explicit symbol and checksum."""
    return json.dumps({"symbol": symbol, "source": SOURCE,
                       "csv_sha256": hashlib.sha256(csv_data).hexdigest(),
                       "row_count": len(parse_csv(csv_data))}).encode("utf-8")


def validate(symbol, csv_data, audit_data, today, cutoff=None):
    if not NAME.fullmatch(symbol) or len(audit_data) > MAX_BYTES:
        raise ValueError("Invalid symbol or provenance")
    meta = json.loads(audit_data)
    if (not isinstance(meta, dict) or meta.get("symbol") != symbol
        or meta.get("source") != SOURCE
        or meta.get("csv_sha256") != hashlib.sha256(csv_data).hexdigest()):
        raise ValueError("StockHub provenance or checksum mismatch")
    raw = parse_csv(csv_data)
    if type(meta.get("row_count")) is not int or meta["row_count"] != len(raw):
        raise ValueError("Inconsistent row count")
    if not raw["date"].str.fullmatch(r"\d{4}-\d{2}-\d{2}").all():
        raise ValueError("Trade dates must be ISO daily dates")
    dates = pd.to_datetime(raw["date"], format="%Y-%m-%d", errors="raise")
    if (dates.duplicated().any() or (dates.dt.weekday >= 5).any()
        or (dates.dt.date > (cutoff or today)).any()):
        raise ValueError("Duplicate, weekend or incomplete/future session")
    for col in COLUMNS[1:]:
        # Accept ordinary decimals and correctly formatted thousands separators.
        values = raw[col].str.strip()
        if not values.str.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?").all():
            raise ValueError("Invalid numeric field")
        raw[col] = pd.to_numeric(values.str.replace(",", "", regex=False), errors="raise")
        if not raw[col].map(lambda v: pd.notna(v) and 0 <= v < float("inf")).all():
            raise ValueError("Nonfinite or negative OHLCV")
    if (raw["volume"] >= 2**63).any() or (raw["volume"] % 1 != 0).any():
        raise ValueError("Invalid volume")
    raw["volume"] = raw["volume"].astype("int64")
    raw["date"] = dates
    clean = normalize(raw, min_bars=MIN_BARS)
    if len(clean) != len(raw):
        raise ValueError("Invalid candles")
    if (today - clean["date"].iloc[-1].date()).days > 7:
        raise ValueError("Stale StockHub export")
    return clean


def private_dir(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.is_symlink():
        raise ValueError("Private cache directory may not be a symlink")
    return directory


def atomic_text(path, value):
    # Tempfile defaults to owner-only permissions; atomic replace avoids partial CSV.
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".stockhub-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(value)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def import_one(directory, symbol, csv_data, audit_data, today, *,
               cutoff=None, permission_reference="operator-confirmed"):
    incoming = validate(symbol, csv_data, audit_data, today, cutoff)
    directory = private_dir(directory)
    dest = directory / (symbol + ".csv")
    state_path = directory / "ocr_sources.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    if not isinstance(state, dict):
        raise ValueError("Invalid provenance state")
    old = state.get(symbol, {})
    if not isinstance(old, dict):
        raise ValueError("Invalid symbol provenance")
    prior = None
    prior_dates = set()
    if dest.exists():
        cached_bytes = dest.read_bytes()
        if old.get("cache_sha256") != hashlib.sha256(cached_bytes).hexdigest():
            raise ValueError("Existing cache lacks a matching checksum; retain pending review")
        raw = pd.read_csv(io.BytesIO(cached_bytes))
        prior = normalize(raw, min_bars=MIN_BARS)
        if list(prior.columns) != COLUMNS or len(prior) != len(raw):
            raise ValueError("Existing history invalid")
        prior_dates = set(prior["date"].dt.strftime("%Y-%m-%d"))
        # Isolated StockHub cache only, never mix adjusted/unadjusted or other feeds.
        if old.get("verification") != SOURCE or not prior_dates.issubset(old.get("ocr_dates", [])):
            raise ValueError("Existing history lacks StockHub provenance; use a separate private cache")
        left = prior.set_index("date")
        right = incoming.set_index("date")
        overlap = left.index.intersection(right.index)
        if len(overlap) and not (left.loc[overlap, COLUMNS[1:]] ==
                                  right.loc[overlap, COLUMNS[1:]]).all().all():
            raise ValueError("Conflicting overlap; retain existing cache pending review")
    added = incoming if prior is None else incoming[~incoming["date"].isin(prior["date"])]
    merged = incoming if prior is None else pd.concat([prior, added], ignore_index=True)
    merged = normalize(merged, min_bars=MIN_BARS).tail(MAX_BARS)
    retained = set(merged["date"].dt.strftime("%Y-%m-%d"))
    new = set(added["date"].dt.strftime("%Y-%m-%d")) & retained
    if not new and dest.exists():
        return 0
    checksum = hashlib.sha256(csv_data).hexdigest()
    batches = old.get("batches", [])
    if not isinstance(batches, list):
        raise ValueError("Invalid batch provenance")
    batches = [{**b, "dates": sorted(set(b["dates"]) & retained)}
               for b in batches if set(b["dates"]) & retained]
    batches.append({"sha256": checksum, "dates": sorted(new),
                    "imported_at": datetime.now(PKT).isoformat(),
                    "permission_reference": permission_reference})
    cache_csv = merged.to_csv(index=False)
    state[symbol] = {"source": SOURCE, "verification": SOURCE,
                     "ocr_dates": sorted(retained),
                     "cache_sha256": hashlib.sha256(cache_csv.encode("utf-8")).hexdigest(),
                     "research_only": True, "batches": batches,
                     "cached_bars": len(merged), "preferred_bars": PREFERRED_BARS,
                     "coverage": "PREFERRED" if len(merged) >= PREFERRED_BARS else "FALLBACK",
                     "latest_session": merged["date"].iloc[-1].date().isoformat()}
    # Write provenance first. A crash cannot make a newly imported CSV appear
    # independently verified; interrupted writes conservatively remain provisional.
    atomic_text(state_path, json.dumps(state, indent=2) + "\n")
    atomic_text(dest, cache_csv)
    return len(new)


class RateLimitedSession:
    """At most one Drive request/second, no retries; stop on access/rate denial."""
    def __init__(self, session, interval=1.0, clock=time.monotonic, sleep=time.sleep):
        self.session, self.interval, self.clock, self.sleep = session, interval, clock, sleep
        self.last = None
        self.blocked = False

    def get(self, *args, **kwargs):
        if self.blocked:
            raise RuntimeError("Drive access/rate limit; halted")
        if self.last is not None:
            self.sleep(max(0.0, self.interval - (self.clock() - self.last)))
        self.last = self.clock()
        response = self.session.get(*args, **kwargs)
        if response.status_code in (401, 403, 429):
            self.blocked = True
        return response


def run_import(symbols, output, reader, today, cutoff, permission_reference):
    summary = {}
    for symbol in symbols:
        try:
            csv_data, audit_data = reader(symbol)
            added = import_one(output, symbol, csv_data, audit_data, today,
                               cutoff=cutoff, permission_reference=permission_reference)
            state = json.loads((output / "ocr_sources.json").read_text())[symbol]
            summary[symbol] = {"status": "IMPORTED", "new_bars": added,
                               "cached_bars": state["cached_bars"],
                               "coverage": state["coverage"],
                               "latest_session": state["latest_session"]}
        except Exception as exc:
            # Keep last good cache intact; do not disclose paths, credentials or payloads.
            summary[symbol] = {"status": "UNAVAILABLE", "reason": type(exc).__name__}
    atomic_text(output / "stockhub_import_status.json", json.dumps(summary, indent=2) + "\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--watchlist", default="watchlist.txt")
    selection.add_argument("--symbols", nargs="+")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input-dir", type=Path, help="Private folder with authorized SYMBOL.csv files")
    source.add_argument("--drive", action="store_true", help="Private Drive JSON bundles; local runner only")
    parser.add_argument("--output", type=Path, default=Path(".private/stockhub/data"))
    parser.add_argument("--confirm-authorized", action="store_true",
                        help="Confirm provider granted acquisition, private storage and personal analysis")
    parser.add_argument("--permission-reference", required=True, help="Non-secret license/permission reference")
    args = parser.parse_args()
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
        parser.error("StockHub imports are private-local only, not public GitHub Actions")
    if not args.confirm_authorized or not args.permission_reference.strip():
        parser.error("Obtain provider permission for export/private storage before importing")
    symbols = list(dict.fromkeys(s.upper() for s in args.symbols)) if args.symbols else read_watchlist(args.watchlist)
    if not symbols or len(symbols) > MAX_WATCHLIST or any(not NAME.fullmatch(s) for s in symbols):
        parser.error("Invalid symbol selection")
    output = args.output.resolve()
    local_private = Path(__file__).resolve().parent / ".private"
    # Refuse publicly used data/reports directories inside the source tree.
    repo_dir = local_private.parent.parent
    if output.is_relative_to(repo_dir) and not output.is_relative_to(local_private):
        parser.error("Use .private/stockhub/data or a private directory outside the repository")
    output = private_dir(output)
    now = datetime.now(PKT)
    if args.input_dir:
        def reader(symbol):
            path = args.input_dir / (symbol + ".csv")
            if path.stat().st_size > MAX_BYTES:
                raise ValueError("Oversized StockHub export")
            content = path.read_bytes()
            return content, make_audit(symbol, content)
    else:
        folder = os.getenv("GDRIVE_FOLDER_ID", "").strip()
        secret = os.getenv("GDRIVE_SERVICE_ACCOUNT_JSON", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,256}", folder) or not secret:
            parser.error("Private Drive reader is not configured")
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.service_account import Credentials
        try:
            session = RateLimitedSession(AuthorizedSession(Credentials.from_service_account_info(
                json.loads(secret), scopes=["https://www.googleapis.com/auth/drive.readonly"])))
            exports = select_exports(list_drive_files(session, folder), set(symbols))
        except Exception as exc:
            raise SystemExit("Drive scan failed: " + type(exc).__name__) from None
        def reader(symbol):
            return unpack_export(symbol, download_csv(session, exports[symbol]))
    summary = run_import(symbols, output, reader, now.date(),
                         completed_session_date(now), args.permission_reference)
    count = sum(v["status"] == "IMPORTED" for v in summary.values())
    print(f"Authorized private StockHub imports: {count}/{len(symbols)}; see local stockhub_import_status.json")
    return 0 if count else 1


if __name__ == "__main__":
    raise SystemExit(main())
