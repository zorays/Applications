# StockHub local read-only collection

Use only within the scope of your broker's authorization and data licensing. The collector opens a local Playwright Chromium profile, lets you sign in, and reads the displayed Terminal Historical Data table. It never reads passwords, cookies, private APIs, orders or holdings. The browser profile itself contains a login session and must remain private.

## Windows setup

From the psx-wealth-agent directory, with Python 3.11+ installed:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt playwright
.\.venv\Scripts\python -m playwright install chromium
.\.venv\Scripts\python stockhub_local_collect.py --watchlist stockhub_test_watchlist.txt
```

Sign in manually in the opened browser, then press Enter in the terminal. The default output is .private/stockhub-exports, and the separate browser profile is .private/stockhub-browser. Keep both off GitHub. Subsequent runs can reuse the local session:

```powershell
.\.venv\Scripts\python stockhub_local_collect.py --reuse-session --symbols NML NCPL NPL GTYR SEARL PTC ZAL
```

Omit --watchlist to collect the entire active watchlist. The included seven-symbol sample can be used for local verification. The GitHub importer accepts only symbols in the active watchlist.txt, which has a 43-symbol limit. Add any missing symbols there by replacing lower-priority entries if you want them in the scheduled report. A session expiry requires another visible sign-in. Avoid running multiple instances against the same profile. A small delay separates symbols. A failed symbol retains its prior export and the process exits nonzero. No automatic login is attempted.

## Private handoff

If Google Drive for Desktop is configured, pass the actual local path of your private PSX Wealth Agent - OHLCV Inbox:

```powershell
.\.venv\Scripts\python stockhub_local_collect.py --reuse-session --sync-folder "G:\My Drive\PSX Wealth Agent - OHLCV Inbox"
```

The existing GitHub workflow imports these files after its public cache save. The Drive service account needs read access to that folder. The workflow must have GDRIVE_FOLDER_ID and GDRIVE_SERVICE_ACCOUNT_JSON configured. Run PSX Wealth Research manually after sync completes or wait for its schedule. A local run without --sync-folder does not upload anything.

The dialog currently exposes 30 daily bars. Each export contains only symbol, OHLCV, capture timestamp, source label and checksum. Existing validated history wins on overlapping dates. The importer validates dates, prices, volume and checksum. Data remains provisional, research-only, and cannot approve trades. The latest candle may be an in-progress session. SMA50, SMA200 and longer-window calculations require sufficient actual history. No missing candles are fabricated. Reports may contain market-derived values, so review repository visibility and redistribution rights.

GitHub Actions cannot access the local browser profile. Do not commit credentials, browser profiles or exports. An optional licensed 120-session feed can be configured through the existing provider settings if the broker supplies one.

The repository is currently public. The workflow imports StockHub exports only in a private repository to keep broker-derived reports out of public artifacts and logs. Use a private copy of the repository for cloud research, or run the analyzer locally. The public workflow continues rendering its existing non-StockHub sources.

## Render locally

From the project directory, use a separate output directory to keep broker data out of Git. These commands import the local exports and render the existing research report.

```powershell
.\.venv\Scripts\python stockhub_ingest.py --local-dir .private/stockhub-exports --output .private/stockhub-data
.\.venv\Scripts\python agent.py --source csv --data-dir .private/stockhub-data --watchlist watchlist.txt --output .private/stockhub-reports
```

Only exported symbols with at least 30 valid bars render in a fresh local directory. To combine with existing trusted history, use a private data directory containing those validated CSVs as the output of the import. The report stays local.
