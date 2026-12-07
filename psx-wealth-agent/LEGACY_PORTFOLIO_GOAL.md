# Legacy portfolio goal

This is a forward-looking, Shariah-only accumulation model, not a claim about surviving historical holdings or their original market-value weights. Historical dividend records establish positions at specific dates, not a verified current ledger. No personal identifiers, account balances, certificates or tax records belong in this repository.

## Usage

- `legacy_watchlist.txt` is a dedicated research list; all eleven positive-target symbols are also in the scheduled 40-symbol `watchlist.txt`. Displaced research symbols remain in `overflow_watchlist.txt` for separate, budget-respecting research.
- From this directory, run `python incremental_collector.py --watchlist legacy_watchlist.txt --months 5 --bootstrap-limit 4 --output data` or use the authorized licensed feed with `python capitalstake_feed.py --watchlist legacy_watchlist.txt --output data`. Respect the feed's request limits and incremental coverage.
- Run `python agent.py --source csv --data-dir data --watchlist legacy_watchlist.txt --output reports` after valid histories are available. Do not use symbols-from-data-dir if limiting research to this list.
- `legacy_portfolio_goal.json` defines target market-value weights and manual buy gates. This is a declarative plan, not an implemented automated allocator or workflow switch. Full 100-point scoring is not implemented in the existing engine; only 35 technical points are calculated. The proposed 75/100 floor is a new manual review preference, not a validated or backtested threshold.
- For each candidate: gap PKR = target weight x post-contribution investable equity value minus current position value. Among positive gaps, review only eligible names; never buy merely because a gap exists. Use actual fees, tax, lot sizes, structural stop and existing aggregate risk in trade_policy.py. No forced allocation; retain cash if evidence is missing or the trade fails. Rebalance with new contributions rather than forced sales.
- Keep long-term positions separate from tactical trades in private PORTFOLIO_HOLDINGS_JSON. Existing position_guard.py issues human reviews on stop breach, confirmed breakdown and tactical +7% gross; no mechanical +7% exit for long-term positions. Routine review after 30 days, with earlier review for stop breach, compliance changes or serious thesis failure. Screenshots require validation and do not trigger automatic sell alerts.

## Daily output

The scheduled job writes `legacy_research.json` and `legacy_research.md` alongside the technical verdict when available. These rank research candidates by coverage and technical observations, not buy approval or private portfolio gaps. The full 100-point rubric remains fail-closed; no personal balances are committed or published.

## Source and exclusions

Official PSX Shariah review (23 Nov 2026, June 2026 financial period): https://www.psx.com.pk/psx/themes/psx/uploads/PSX-KMI-All-Share-Index-23-11-26.pdf. Refresh before every purchase; HUBC and SSGC have explicit exceptions, and FEM uses last available accounts. Historical identifiers mapped to present research names: Engro Chemical -> Engro Corp -> ENGROH; ICI Pakistan -> LCI; BOC -> Linde -> PAKOXY; General Tyre -> GTYR; First Grindlays -> Standard Chartered -> OLP Modaraba (OLPM). BRR -> BRRG, PNSC, conventional bank/insurance, SPCL and JOVC are excluded from new purchases. Unilever Pakistan was delisted in 2013 and is not UPFL; Gillette Pakistan was delisted in May 2026. PICIC Growth Fund conversion and other old fund entitlements need separate verification. KTML, REWM, TRSM are provisional historical leads, not positive target allocations until corroborated. No current price, ownership, or buy signal is asserted.

The new model preserves all original risk gates in TRADE_POLICY.md; allocations are illustrative goals, not promises or instructions to place orders.
