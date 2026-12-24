# PSX Wealth Creation Agent — research prototype

[StockHub local read-only collector setup](STOCKHUB_LOCAL.md) supports authorized displayed 30-bar history and private Drive handoff.


A **research-only** daily OHLCV monitor for Pakistan Stock Exchange tickers. It implements the technical part of the October 2026 **Contrarian–Momentum Framework**; it deliberately does **not** calculate or display an invented full 100-point rating or approve purchases. As of October 23, it records a **15-point EMA/RSI/Supertrend momentum component** and a separate **20-point SMA50/RSI mean-reversion research component**, plus a **3%-capital-risk / 7%-gross-target / minimum 1.618 net R:R hypothetical policy calculator**. The other 65 points remain unverified. **[Full trading policy and activation notes](TRADE_POLICY.md)**.

## Local Ollama vision screenshots → Drive → GitHub

**NEW:** A Windows companion can transcribe EClear OHLC-history screenshots into symbol CSV files via a **locally running Ollama vision model** and upload them to the existing Google Drive inbox using Desktop OAuth or Google Drive for Desktop sync. The normal GitHub runner supplements missing history only after the screenshot CSV has been manually checked and explicitly approved, retaining market-sourced candles when values conflict. Screenshot-derived data is labelled and automatically excluded from buy/sell email triggers pending independent verification.

**[Windows walkthrough, installation and commands](WINDOWS_OLLAMA_SETUP.md)**.

The script uploads only `SYMBOL.vision.csv` and `SYMBOL.vision.review.json` to prevent replacing other price exports. It does not upload screenshots or open broker sessions. GitHub's authenticated Drive reader requires `GDRIVE_FOLDER_ID` and `GDRIVE_SERVICE_ACCOUNT_JSON` secrets; local Google OAuth is **separate** from that reader account.

## Data source

**Default: tested free PSX public-history feed via [psx-dps](https://github.com/umairsandhu/psx-dps)**, pinned to a known commit. GitHub cloud tests on October 22, 2026 downloaded **117 valid daily OHLCV bars each for all seven monitored stocks** and calculated RSI, EMA and Supertrend successfully ([seven-stock run](https://github.com/zorays/Applications/actions/runs/39769549232)).

The psx-dps EOD route omits high and low, so the initial history bootstrap uses complete monthly OHLCV. A tested whole-market daily historical table provides open, high, low, close and volume for all traded stocks in **one** request. The earlier `psxdata` package failed with `PSXAuthError` from GitHub and is no longer installed by default. Free PSX data is unofficial and may change; comply with PSX market-data access and redistribution requirements.

Licensed Capital Stake API, Google Drive CSV and an authorized HTTPS CSV provider remain optional alternatives. No trading credentials or personal holdings are required.

## Editable watchlist — no Python changes required

The core watchlist for **all data feeds** is [`watchlist.txt`](https://github.com/zorays/Applications/blob/master/psx-wealth-agent/watchlist.txt), pre-populated with **43** core PSX symbols, including all tickers visible in the two EClear Trade Cast profiles supplied on October 22, 2026, and the existing research candidates.

**To add or remove a stock:** open [Edit watchlist.txt](https://github.com/zorays/Applications/edit/master/psx-wealth-agent/watchlist.txt), click the pencil if needed, add/remove a line containing its exact PSX ticker (e.g., `PABC`), and choose **Commit changes** to the `master` branch. Use one ticker per line; blank lines, `#` comments, mixed case and repeated tickers are accepted. Each weekday scheduled run uses the newest committed watchlist. You can also ask ChatGPT to edit this file through the connected GitHub account.

**Incremental free-source watchlist limit: 43 distinct core symbols.** The repository watchlist contains 43 symbols. The normal incremental collector backfills at most four uninitialized tickers per successful run; the standalone full-history bootstrap has a stricter request budget. To avoid repeatedly downloading 200 historical months, each normal market-data run makes **one whole-market daily OHLCV request** and bootstraps no more than **four** uninitialized tickers from five calendar months each (up to 21 standard market-data requests, before library transport probes). Five calendar months generally provide enough sessions for the 80-bar minimum; recently listed, illiquid or problematic symbols may remain pending. Invalid names, an empty file, or excessive tickers fail the run with a clear explanation. Symbols with no valid accessible history are marked unavailable rather than assigned a fake score; healthy symbols are still analyzed, with missing coverage explicitly disclosed. To expand substantially further, use a licensed feed and review capacity instead of simply increasing requests to the free PSX site.

**Privacy:** This repository is public. The file lists market ticker interests only, not ownership, share quantities, broker logins, capital amounts, entry prices, or family-specific positions. Do not place such private details in it.

## Run

Requires Python 3.11+.

```bash
cd psx-wealth-agent
python -m pip install -r requirements.txt
python -m unittest discover -p 'test_*.py' -v
# Put authorized CSV files such as SAZEW.csv, LUCK.csv and SYS.csv in a local data folder.
python agent.py --source csv --data-dir data --symbols SAZEW LUCK SYS --output reports
```

Outputs:

- `reports/verdict.json`: machine-readable indicators, data-quality flags, incomplete-gate indicators.
- `reports/verdict.md`: human-readable technical snapshot.

Data fetch or validation failure produces an explicit error and a nonzero process exit rather than inventing values.

## Scheduled workflow

The GitHub workflow `.github/workflows/psx-wealth-agent.yml` runs weekdays at roughly **17:45 PKT (12:45 UTC)**; GitHub schedule delivery may be delayed. Master-branch code pushes, manual runs and scheduled runs validate the workflow and refresh the signed WordPress research snapshot. Each run also fetches StockHub's 30-bar database history for the public watchlist. The free psx-dps cache remains a separate longer-history source when available. The **incremental_collector.py** updates established public-market candles with **one whole-market daily historical request**, while onboarding at most **four** missing histories per run. Reports are uploaded as artifacts retained for 14 days.

The original seven watchlist symbols passed a live GitHub-hosted end-to-end run on October 22, 2026, and the **whole-market history endpoint returned 640 securities in a single-call diagnostic**. The first 33-symbol full-history attempt loaded nine symbols before SRR experienced a transport error and the library entered protective cooldown. The incremental collector has now passed two live GitHub runs: the first initialized four symbols; the second restored their cached candles, fetched **one** full-market daily table (643 securities), initialized four additional symbols, and grew coverage to **8/33** without triggering cooldown. [Second-run proof](https://github.com/zorays/Applications/actions/runs/39782226090). Remaining histories will be added gradually; we have not claimed 33/33 coverage. Scheduled execution is configured; its next actual cron execution and email delivery remain separate verification steps. No trade execution. SMTP research alerts remain disabled until email credentials are configured.

Use **Actions → PSX Wealth Research → Run workflow** to test manually. A code-push success means the offline tests passed, not necessarily that live data was retrieved.

### StockHub database OHLCV research feed

The scheduled workflow now fetches StockHub's read-only `/api/multi-market/ohlcv` route for each watchlist ticker, requesting the same **30 recent database OHLCV bars** shown in the portal. It validates the symbol, dates, OHLC ranges, volume and freshness before writing to `data/independent_psx`, which feeds the signed WordPress research render. If one ticker request fails, its previous validated file is retained and the other tickers continue. A total outage is reported in the workflow step and the site's last published render is left intact.

The feed does not use StockHub login credentials, browser cookies, hidden session tokens or any trading functionality. The owner has confirmed that StockHub granted express redistribution rights for research and cross-platform affiliate marketing. Source attribution and the broker's permitted scope should remain in line with that authorization. The repo is public, so review that the provider's permission explicitly covers public availability of these derived research outputs.

The report can use 30 StockHub bars even when 80 or 120 bars are unavailable. This produces short-history research fields only and does not restore the missing full-history coverage or establish the unverified parts of the 100-point framework.

The WordPress plugin includes a **PSX Watchlist Dashboard** under the PSX Research admin menu. Administrators can manually add approved symbols, approve or reject public requests, and remove dashboard additions. Approved additions are read from a public ticker-only endpoint by the next GitHub research run. The public request form shortcode is `[psx_symbol_request]`. Add it to a page to let visitors request a ticker. Requests enter a review queue and do not affect the watchlist until an administrator approves them. The core 43-symbol list remains controlled by GitHub's `watchlist.txt`, while the dashboard can hold up to 57 approved additions. The separate GitHub `legacy_watchlist.txt` adds the legacy research-only names KTML, REWM and TRSM to the daily StockHub universe without expanding the free-feed request budget. All 11 positive-target legacy names are already in the core watchlist. These three additional symbols have no allocation or buy approval pending historical confirmation; see `legacy_portfolio_goal.json`. Repository symbols are prioritized within the existing 100-symbol StockHub ceiling; any excess dashboard additions are explicitly deferred, not deleted.

Every symbol card and table row now has expandable **Calculation ticks**. The 15-point technical component uses five checks worth 3 points each. A separate mean-reversion component is shown out of 20 when at least 50 bars are available. The widget explains both sets of checks and identifies the missing elements of the broader 100-point framework. These components are not added together into a full score or buy approval.

### Authorized provider configuration

For an **alternate** licensed CSV provider, in **Settings → Secrets and variables → Actions**, create a repository secret named `PSX_OHLCV_URL_TEMPLATE`, containing an authorized HTTPS CSV endpoint template, e.g. `https://your-licensed-provider.example/ohlcv/{symbol}.csv`. Optionally create `PSX_OHLCV_TOKEN` for bearer authentication. The endpoint must return CSV columns `date,open,high,low,close,volume` with at least 80 validated daily bars. Replace the example URL with an actual provider you have permission to use; the project **does not include** a provider subscription or access key. Do not put secrets in source control.

No API/Drive secret is required for the tested **free** data route. Alternative licensed feeds require the corresponding GitHub secrets.

On a successful scheduled or manually dispatched run, download the `psx-wealth-report` artifact to read the technical screening.

## Optional: Capital Stake documented PSX API → GitHub

The Capital Analytics website is operated by the Capital Stake group, which publishes its **separately authenticated developer API** documentation:

- [Capital Stake REST introduction](https://www.capitalstake.com/docs/rest/intro)
- [EOD unadjusted OHLCV](https://www.capitalstake.com/docs/rest/api/stocks/market-quotes-and-trading/charts-ohlc/end-of-day-stocks-unadjusted)
- [EOD adjusted OHLCV](https://www.capitalstake.com/docs/rest/api/stocks/market-quotes-and-trading/charts-ohlc/end-of-day-stocks-adjusted)
- [Daily technicals](https://www.capitalstake.com/docs/rest/api/stocks/performance-and-analytics/technical-indicators/technicals-by-symbol)

**A browser access link or logged-in Capital Analytics portal token is not a developer API entitlement.** Request a separate developer Bearer token and confirm permitted access, historical depth, rates, fees and scheduled research usage with `data.solutions@capitalstake.com`. This repository neither extracts nor reuses an EClear/browser login token.

**Activation:** In GitHub `zorays/Applications → Settings → Secrets and variables → Actions`, add a secret called `CAPITALSTAKE_API_TOKEN` with a dedicated authorized Capital Stake API token. Do not commit it or send it in chat.

The GitHub workflow then prioritizes `capitalstake_feed.py`, which calls only official documented HTTPS endpoint `https://csapis.com/3.0/market/eod` with the Bearer token in the **Authorization header**. It requests historical `time,open,high,low,close,volume` data for the public research watchlist, converts Unix timestamps to Pakistan session dates and writes temporary OHLCV CSV files for the existing indicator engine. The default is **unadjusted** history appropriate for real-price technical entry zones; an optional `--adjusted` flag is available for return/backtest contexts, but adjusted values are not executable order prices. It performs no trading.

No Google Drive folder, desktop OMS, or local Windows process is necessary for the tested free feed; the licensed API also works without them. Drive remains a fallback if the API subscription is unavailable. GitHub runs weekdays at about 17:45 PKT, and the only emailed outputs are tentative **technical review candidates** once the existing SMTP secrets have also been set.

Run the adapter locally once authenticated:

```bash
cd psx-wealth-agent
# Set CAPITALSTAKE_API_TOKEN in local environment, do not paste in code.
python capitalstake_feed.py --symbols SAZEW LUCK SYS --output data
python agent.py --source csv --symbols-from-data-dir --data-dir data --output reports
```

The current public repo is designed for **market-only** tickers. Do not upload private household position information. API imports are not considered proven until an authenticated GitHub Action has fetched and validated enough real candles.

## EClear OMS → Google Drive → GitHub → email integration

This integration is **implemented but not activated**. The desktop EClear OMS app must provide an **authorized historical OHLCV export**. Do not screen-scrape or capture hidden login services without EClear/StockHub permission. No EClear login/password is used.

### Private Google Drive inbox

A dedicated Google Drive folder named **PSX Wealth Agent - OHLCV Inbox** has been created in the user's connected Drive.

- Upload **raw CSV**, not an account statement, a PDF, an Excel spreadsheet, or screenshots.
- Filename must be **exactly** `SAZEW.csv`, `LUCK.csv`, `SYS.csv`, etc., matching a ticker in `DEFAULT_SYMBOLS` in `agent.py`. One CSV for each stock being monitored.
- Every file needs the headers `date,open,high,low,close,volume`, with ISO dates (e.g. `2026-10-22`) and preferably at least 250 trading sessions (minimum 80 validated candles). Numerical prices should be **adjusted consistently for corporate actions** when supplied by the authorized source. Date rows must be sorted by the analyzer; do not insert summaries or monetary values as text.
- Uploading updated versions of the same named CSV file is fine; importer chooses the newest item by modified time.
- Google Drive for Desktop can **sync** an export directory after the OMS has created the CSV. Drive does **not** itself trigger the desktop OMS to generate reports. Configure that only through documented OMS functionality or manual export.
- Never put account statements, broker credentials, trade records, portfolio balances, or personal files into this inbox.

### Enable read-only Google Drive API access

1. In Google Cloud, create or select a project, enable the **Google Drive API**, and create a service account with minimal privileges. Obtain its service-account email and JSON credentials through Google's authorized setup.
2. In Google Drive, share **only the OHLCV inbox folder** with that service-account email as **Viewer**. A linked ChatGPT Drive connection does **not** automatically authenticate GitHub Actions.
3. In GitHub `zorays/Applications → Settings → Secrets and variables → Actions`, add repository secrets:
   - `GDRIVE_FOLDER_ID`: Drive folder ID of the market-only inbox.
   - `GDRIVE_SERVICE_ACCOUNT_JSON`: **entire** service-account JSON, stored exclusively as a secret.
4. Keep these secrets out of commits, issue comments, chat messages, screen captures and CSV files. Rotate/delete keys if exposed.

The workflow scans at most 10 Drive API pages, reads only `{SYMBOL}.csv` matching its configured watchlist, verifies minimum OHLCV history, does not modify Drive files, and stores downloads only in the temporary GitHub runner. It will not read Google Sheets or PDFs.

### Enable email alerts

Use a dedicated SMTP-enabled sender account; Gmail may require two-factor authentication and an **app password**, not the normal account password. In GitHub repository Actions secrets, add:

- `ALERT_EMAIL_TO`: desired destination email address.
- `ALERT_SMTP_USER`: SMTP sender's email address.
- `ALERT_SMTP_APP_PASSWORD`: SMTP app-specific password or permitted SMTP credential.

The default SMTP server is `smtp.gmail.com` port 465. For a different provider add `ALERT_SMTP_HOST` to the workflow environment only after confirming its secure SMTP host and compatible authentication.

**Alert criteria are deliberately strict.** Same-day fresh daily bar; Supertrend green; EMA10 > EMA21; close above SMA20; RSI14 50–70; volume at least 1.2× prior 20-day average; SMA20 deviation 0–8%; 20-day turnover proxy at least Rs3m; illustrative reward/risk at least 2; no technical-data warnings; technical component 15/15. These criteria generate a **TECHNICAL REVIEW**, not a trading recommendation.

A technical signal cannot satisfy the remaining 85 points of the published 100-point system on its own. No financial, valuation, portfolio, current Shariah eligibility or execution-spread gates are yet approved. The agent never places an order.

The workflow runs once after the market on each weekday (normally 17:45 PKT) and can be started manually under **Actions → PSX Wealth Research → Run workflow**. GitHub scheduling may be delayed, and repeated manual runs with the same day's qualifying data can produce duplicate alert emails until persistent deduplication is implemented. The daily research report is uploaded as an Actions artifact, **not** as a publicly committed file.

Without SMTP secrets the agent still generates reports using its free feed but does not send emails. Without a successful feed it never invents verdicts.

## What is implemented

- Daily SMA20; EMA10/21; Wilder RSI14; Wilder-style ATR10; Supertrend(10,3).
- Volume versus prior 20 days; rolling median turnover proxy.
- 20-day swing low and 60-day high as **illustrative**, non-executable reward/risk references.
- A technical component out of 15 and provisional setup classification.
- Data staleness, anomalous bars, missing data and thin turnover flags.
- No recommendation or full score if safety and fundamental gates are not reviewed.

## What is intentionally NOT implemented

Fundamental resilience, audited debt/cash-flow analysis, intrinsic valuation discount, order-book liquidity/spreads, insider/governance screening, dated Shariah certification, portfolio correlation, and personal capital constraints must be integrated and verified independently before a full 100-point score or any buy approval. **No broker connection and no automatic trading.**

Do not treat RSI, EMA and Supertrend as independent evidence: they are correlated price-derived signals. This prototype has not been backtested or shown to be profitable.

## Next iterations

1. Verify the new incremental full-market daily update on a manual scheduled-style run and validate persistence across subsequent GitHub Actions runs; initial full-history coverage will grow by up to four tickers per successful run (around nine trading sessions for 33, excluding failures).
2. Cross-check representative bulk daily candles and historical bootstrap series against EClear OMS; confirm source licensing/fair-use limitations.
3. Add audited financial data, valuation and dated Shariah screening so a genuine 100-point verdict becomes possible.
4. Handle corporate-action-adjusted price histories for returns and executable unadjusted prices for entries.
5. Backtest with turnover, fees, missed fills and realistic liquidity.
6. Add deduplicated SMTP research alerts and securely stored private household portfolio risk controls.

### Understanding missing-ticker results

A stock listed under **AWAITING INITIAL HISTORY** is not rejected by the investment strategy. It simply has not yet accumulated at least 80 validated OHLCV sessions in the GitHub cache. Data-source cooldown means upstream transport temporarily stopped; the collector **halts further history requests** for that run. Verified prior candles are preserved and reused, rather than hammering the PSX website. For failed or thin symbols, the report explicitly records the missing coverage; it never invents a technical score. If the GitHub cache is unavailable/expired, a new gradual historical onboarding cycle is required.
