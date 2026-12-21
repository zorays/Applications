"""Collect displayed StockHub daily bars using an owner-signed-in local browser.

No credentials, cookies, network endpoints or trading controls are read.
Exports remain provisional and must be transferred through the private inbox.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from psx_dps_feed import read_watchlist

URL = "https://portal.stockhubsecurities.com/"
SOURCE = "stockhub_manual_provisional"
SYMBOL = re.compile(r"^[A-Z][A-Z0-9]{1,11}$")
FIELDS = ["date", "open", "high", "low", "close", "volume"]


def make_export(symbol, table, today):
    if not SYMBOL.fullmatch(symbol):
        raise ValueError("Invalid symbol")
    lines = table.strip().splitlines()
    if not lines or lines[0].split("\t")[:6] != [
        "TRADE DATE", "OPEN", "HIGH", "LOW", "CLOSE", "VOLUME"
    ]:
        raise ValueError("Unexpected table header")
    rows = {}
    for line in lines[1:]:
        cells = line.split("\t")
        if len(cells) < 6:
            raise ValueError("Incomplete row")
        day = date.fromisoformat(cells[0])
        if day > today or day.weekday() >= 5 or day in rows:
            raise ValueError("Invalid session date")
        if not all(re.fullmatch(r"\d[\d,]*(?:\.\d+)?", s) for s in cells[1:6]):
            raise ValueError("Invalid number")
        prices = [float(s.replace(",", "")) for s in cells[1:5]]
        volume_text = cells[5].replace(",", "")
        if not volume_text.isdigit():
            raise ValueError("Invalid volume")
        o, h, l, c = prices
        if min(prices) <= 0 or h < max(prices) or l > min(prices):
            raise ValueError("Invalid candle")
        rows[day] = [day.isoformat(), *prices, int(volume_text)]
    if not 30 <= len(rows) <= 300 or (today - max(rows)).days > 7:
        raise ValueError("Insufficient or stale history")
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows[d] for d in sorted(rows))
    csv_text = buf.getvalue()
    return {"symbol": symbol, "source": SOURCE, "row_count": len(rows),
            "csv_sha256": hashlib.sha256(csv_text.encode()).hexdigest(),
            "csv": csv_text, "captured_at": datetime.now(timezone.utc).isoformat()}


def collect(page, symbol, today):
    if not SYMBOL.fullmatch(symbol):
        raise ValueError("Invalid symbol")
    close = page.locator("#mmkt-ohlcv-modal .mmkt-btn-close")
    if close.is_visible():
        close.click()
    search = page.locator("#screener-search")
    search.fill(symbol)
    item = page.locator(".autocomplete-item").filter(
        has=page.locator(".ac-sym", has_text=re.compile("^" + re.escape(symbol) + "$"))
    )
    item.first.click(timeout=15000)
    page.locator("#chart-ohlcv-btn").click(timeout=15000)
    header = page.locator("#mmkt-ohlcv-modal .mmkt-modal-header")
    header.get_by_text(symbol, exact=True).wait_for(state="visible", timeout=15000)
    body = page.locator("#mmkt-ohlcv-modal #mmkt-modal-ohlcv-tbody tr")
    body.filter(has_text=re.compile(r"\d{4}-\d{2}-\d{2}")).first.wait_for(
        state="visible", timeout=15000)
    table = page.locator("#mmkt-ohlcv-modal table").inner_text()
    return make_export(symbol, table, today)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--watchlist", default="watchlist.txt")
    parser.add_argument("--output", default=".private/stockhub-exports")
    parser.add_argument("--profile", default=".private/stockhub-browser")
    parser.add_argument("--symbols", nargs="+", help="Optional subset of the watchlist")
    parser.add_argument("--reuse-session", action="store_true", help="Use an existing signed-in local profile")
    parser.add_argument("--sync-folder", help="Optional private Google Drive for Desktop inbox")
    parser.add_argument("--headless", action="store_true", help="For an already authenticated local profile")
    args = parser.parse_args()
    if args.headless and not args.reuse_session:
        parser.error("Headless mode requires --reuse-session")
    from playwright.sync_api import sync_playwright

    symbols = read_watchlist(args.watchlist)
    if args.symbols:
        requested = list(dict.fromkeys(s.upper() for s in args.symbols))
        if any(s not in symbols for s in requested):
            parser.error("Every requested symbol must be in the watchlist")
        symbols = requested
    sync = Path(args.sync_folder).resolve() if args.sync_folder else None
    if sync and not sync.is_dir():
        parser.error("Private sync folder not found")
    output = Path(args.output).resolve()
    profile = Path(args.profile).resolve()
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    profile.mkdir(parents=True, exist_ok=True, mode=0o700)
    failures = []
    completed = set()
    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(str(profile), headless=args.headless)
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(URL, wait_until="domcontentloaded")
            if not args.reuse_session:
                input("Sign in to StockHub and open Terminal, then press Enter here: ")
            if page.url.startswith(URL) and not page.locator("#screener-search").is_visible():
                terminal = page.locator("#view-btn-terminal")
                if terminal.is_visible():
                    terminal.click()
            if not page.url.startswith(URL) or not page.locator("#screener-search").is_visible():
                raise SystemExit("Open the StockHub Terminal before continuing.")
            for symbol in symbols:
                if not page.url.startswith(URL) or not page.locator("#screener-search").is_visible():
                    failures.extend(s for s in symbols if s not in failures and s not in completed)
                    break
                try:
                    today = datetime.now(ZoneInfo("Asia/Karachi")).date()
                    payload = collect(page, symbol, today)
                    dest = output / (symbol + ".stockhub.json")
                    temp = dest.with_suffix(".tmp")
                    with open(temp, "w", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) as f:
                        json.dump(payload, f)
                    os.replace(temp, dest)
                    if sync:
                        target = sync / dest.name
                        staged = sync / (dest.name + ".tmp")
                        staged.write_bytes(dest.read_bytes())
                        os.replace(staged, target)
                    completed.add(symbol)
                    print(f"{symbol}: {payload['row_count']} displayed bars exported")
                except Exception as exc:
                    failures.append(symbol)
                    print(f"{symbol}: skipped ({type(exc).__name__}); previous export retained")
                    if not page.url.startswith(URL):
                        failures.extend(s for s in symbols if s not in failures and s not in completed)
                        break
                page.wait_for_timeout(1500)
        finally:
            context.close()
    if failures:
        raise SystemExit("Incomplete collection: " + ", ".join(failures))


if __name__ == "__main__":
    main()
