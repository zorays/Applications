# PSX Portfolio Research Widgets

A WordPress plugin for daily public PSX watchlist research. It creates a dated
research post for each accepted market date, exposes a shortcode and a sidebar
widget, and preserves the last successful report when the feed is unavailable.
It never receives account holdings, quantities, costs or credentials.

## Install

1. Zip the psx-portfolio-widget directory and install it under Plugins → Add New
   → Upload Plugin. Activate it.
2. Generate a random signing secret with `openssl rand -hex 32`. In
   `wp-config.php`, before the stop-editing line, set
   `define('ZPSX_INGEST_SECRET', 'YOUR_RANDOM_SECRET');`.
3. In the GitHub repository Actions secrets, set `ZPSX_INGEST_SECRET` to that
   same value and `ZPSX_WP_ENDPOINT` to
   `https://zorayskhalid.com/wp-json/zpsx/v1/reports`. Keep secrets out of Git.
4. Confirm that your data provider permits public redistribution of the selected
   PSX prices and derived indicators. Then set the Actions repository variable
   `ZPSX_PUBLIC_DATA_LICENSED` to `true`. Leave it unset otherwise.
5. Merge the bridge into master and manually run PSX Wealth Research, or wait
   for the weekday 17:45 Pakistan time schedule. GitHub may delay schedules.
   Check the publishing step for confirmation. The current collector must first
   obtain at least 30 validated, recent independent PSX bars per symbol.

## Display

Use a Shortcode block on your homepage or in a page builder.

`[psx_research limit="5" view="cards"]`

`[psx_research limit="43" view="table"]`

A dated archive is available at `/psx-research/` after the first successful
publication. A historical snapshot can be embedded with
`[psx_research date="YYYY-MM-DD" view="table"]`. The PSX Research widget is
also available in compatible widget areas.

## Operation and limitations

The sender reads only `data/independent_psx/`, never the broker overlay or
private holdings. It publishes a field allowlist with prices, technical
indicators, 5- and 20-session returns, and a partial technical score out of 15.
Rows older than seven calendar days are excluded. The date is the latest
included market date; individual rows may have earlier dates. A report can
cover only part of the watchlist while history is collected. Scores are research
signals and do not approve trades. No content is sent if no qualifying rows
exist. The website keeps its previous snapshot and displays its market date.

Requests use HMAC-SHA256 over the timestamp, a period, and the raw JSON body.
The endpoint requires HTTPS, a shared secret of at least 32 characters and a
five-minute timestamp window. Older market dates and older same-day generated
reports are rejected. Rotate both copies of the secret if it is exposed.
Configure HTTPS and allow POST to the WordPress REST endpoint through any
security plugin or firewall. Clear any page cache after a new report if needed.

## Local preview

From psx-wealth-agent run `python wordpress_publish.py --preview` after
collecting independent PSX history. The preview makes no network request.
The publishing step runs only on non-push events on master and requires the
explicit redistribution variable and signing configuration.
