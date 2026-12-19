# Manual StockHub OHLCV capture

Use this optional path when you have permission from StockHub to export the displayed market history for your own research. No brokerage password, session token or account data belongs in GitHub. The public PSX collector remains the primary source.

1. Sign in to [StockHub](https://portal.stockhubsecurities.com/) yourself. Open Terminal, select a watchlist ticker and click Historical Data. Confirm the ticker and the 30 Database Bars table.
2. On that page open the browser developer console. Paste and run the contents of [stockhub_capture.js](stockhub_capture.js) only if you have reviewed it and are permitted to use it. It reads the displayed dialog and downloads `SYMBOL.stockhub.json` containing only the ticker, dated OHLCV, capture time and checksum. Repeat for each desired ticker. No background login or hidden API is used.
3. Upload those JSON files to the private **PSX Wealth Agent - OHLCV Inbox** Google Drive folder already configured for the GitHub reader. Replace the same ticker file when refreshing. Ensure the existing service account retains Viewer access.
4. Run **Actions → PSX Wealth Research → Run workflow**, then download **psx-wealth-report**. Scheduled runs also read the latest exports. Import requires the existing `GDRIVE_FOLDER_ID` and `GDRIVE_SERVICE_ACCOUNT_JSON` secrets.

Thirty actual daily bars can render RSI14, SMA20, EMA10/21 and a provisional Supertrend. Short histories have initialization uncertainty. SMA50, SMA200 and the 60-session high remain unavailable until enough real bars exist. The mean-reversion score stays unavailable until 50 bars. StockHub captures are marked provisional and cannot generate automatic entry or exit alerts. A checksum detects changes to the export, not whether the data is authentic. Existing historical rows take precedence on overlapping dates.

The private import runs after the market-only cache save. Do not commit exports or credentials. GitHub Actions artifacts and logs may be visible to repository visitors, so use a private repository and private workflow if the provider does not permit redistribution. The existing report contains market-derived values, which may also be subject to data licensing. Use a licensed provider if required.
