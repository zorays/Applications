# StockHub: private research data import

## Portal findings (20 December 2026)

Authenticated StockHub Securities / Capital Midway terminal: **Historical Data**
opens a 30-day Database OHLCV Bars inspector with trade date, open, high, low,
close, volume and day percentage. Daily and other chart timeframes are present.
NML, NCPL, NPL, GTYR, SEARL, PTC and ZAL (not ZALR) each displayed 30 bars.
120 daily sessions may exist in a larger licensed export, but the visible
inspector only demonstrated 30. No historical CSV download control or documented
developer endpoint was verified. No private endpoint was probed.

The Terms of Platform Use (footer **Terms**, section 2) limit the license to
authorized evaluation and prohibit unauthorized scraping and redistribution.
The site mentions APIs but does not give a verified user entitlement or a public
API specification. Contact the provider's published technical support address
(support@capitalmidway.com) to request written authorization for personal
research, CSV export, private retention, corporate-action treatment, and, if
offered, an official read-only API with documented limits. No automated portal
acquisition is enabled. A manually copied table is not assumed to be authorized.
Do not use the importer until acquisition and storage permission is established.

## Manual authorized CSV → private cache → existing research

Keep data on an access-controlled local machine or authorized private storage,
not in a public repository, public Actions artifact, cache or logs. No account
statement, credentials, session tokens, holdings, or trade records are inputs.

Obtain the official authorized CSVs from the provider. Each must be named
`SYMBOL.csv` (e.g. NML.csv). Standard headers:

```csv
date,open,high,low,close,volume
2026-01-05,100.00,102.00,99.00,101.00,150000
```

The example is synthetic, not StockHub market data. An authorized CSV with
`TRADE DATE,OPEN,HIGH,LOW,CLOSE,VOLUME,DAY %` is also accepted; quote comma-grouped
numbers. Dates must be ISO calendar dates of completed PSX trading sessions
and all rows must be daily, consistently unadjusted bars from the same provider.
Confirm corporate actions and actual exchange session gaps with the provider;
the importer detects duplicates/weekends/future and stale bars but cannot prove
the complete PSX holiday calendar or independently verify adjusted prices.

Run locally (Python 3.11+, install requirements.txt from the project):

```bash
cd psx-wealth-agent
python stockhub_ingest.py --input-dir /path/to/private/exports --symbols NML NCPL NPL GTYR SEARL PTC ZAL --confirm-authorized --permission-reference "provider permission reference"
python agent.py --source csv --data-dir .private/stockhub/data --symbols NML NCPL NPL GTYR SEARL PTC ZAL --output .private/stockhub/reports
python legacy_research.py --report .private/stockhub/reports/verdict.json --output .private/stockhub/reports
```

For the unchanged main watchlist, omit the seven-symbol override and use
`--watchlist watchlist.txt` in both import and analysis. NCPL, NPL and ZAL are
test symbols, not additions to the 40-symbol watchlist. Repeat imports on new
authorized 30-session exports. Validated, nonconflicting new dates accumulate
in the private cache. The adapter prefers at least 120 sessions; 30 is the
minimum (30–119 is labelled FALLBACK; the engine's existing 80-bar indicator
gate remains unchanged). It retains up to 300 sessions so SMA200 can eventually
be available; it does not fabricate missing data or silently revise overlaps.

The cache uses `SYMBOL.csv` and `ocr_sources.json` for compatibility with the
existing analyzer; each import records file SHA-256, retained dates, time and
permission reference, as well as coverage. `stockhub_import_status.json` records
per-symbol success/failure without including account data or the CSV itself.
If conflicts or other validation failures occur, the old cache stays intact.
Review any stale or unavailable data before rendering; the analyzer will flag
stale history and all manual StockHub history as provisional. The full 100-point
verdict and buy approval remain unavailable until their independent gates are met.
Entry/exit alert guards already reject manual StockHub provenance. Do not send
or publicly publish private reports.

The default output is gitignored `.private/stockhub/data`; analysis outputs
must also stay in the private directory. Use a controlled local filesystem;
owner-only temp files are used where supported. Do not point other public
collectors at this directory. For externally stored exports, maintain appropriate
OS and cloud permissions. Existing generic public-source workflow is unchanged;
the previous StockHub-specific public Actions steps and secrets are disabled.

## Optional authorized private Drive bundles

For an already-authorized private Drive inbox, the local adapter also accepts
`SYMBOL.stockhub.json` bundles containing `symbol`, `source` =
`stockhub_manual_provisional`, `csv` (UTF-8 CSV text), `csv_sha256` (SHA-256
of the exact CSV bytes), and integer `row_count`. The local operator must still
confirm provider permission. Use `--drive` instead of `--input-dir` and the
existing, separately configured read-only Drive service-account environment.
The Drive transport uses one request per second, bounded existing pagination,
and stops requests on authentication/access/rate-limit denial. It does not
connect to StockHub. Do not run this mode on a public CI runner.

## Tests

`python -m unittest test_stockhub_ingest -v` exercises synthetic OHLCV with all
seven requested tickers and validates the existing analyzer and alert safeguards,
not live downloaded StockHub data. No actual licensed bars are committed.
