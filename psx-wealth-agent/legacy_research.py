"""Public, non-personal legacy research summary; never approves trades."""
import argparse
import json
from pathlib import Path

def summarize(goal, verdict):
    weights = goal["target_weights_pct"]
    if sum(weights.values()) != 100:
        raise ValueError("Legacy target weights must total 100")
    items = {row["symbol"]: row for row in verdict.get("results", [])}
    rows = []
    for symbol, weight in weights.items():
        item = items.get(symbol, {})
        warnings = item.get("warnings", [])
        a = item.get("mean_reversion_research_component_out_of_20")
        b = item.get("technical_component_out_of_15")
        ready = (type(a) is int and 0 <= a <= 20 and type(b) is int and 0 <= b <= 15)
        rows.append({"symbol": symbol, "target_weight_pct": weight,
                     "last_bar": item.get("last_bar"), "close_pkr": item.get("close_pkr"),
                     "technical_observations_out_of_35": a+b if ready else None,
                     "mean_reversion": item.get("mean_reversion_state"),
                     "trend": item.get("setup"), "warnings": warnings,
                     "status": "DATA_MISSING" if not ready else ("CAUTION" if warnings else "RESEARCH_ONLY"),
                     "full_score": None, "buy_approved": False})
    # Keep pending historical matches out of the 100% allocation and ranking.
    watch_only = []
    for symbol in goal.get("watch_only_pending_historical_confirmation", []):
        if symbol in weights:
            continue
        item = items.get(symbol, {})
        momentum = item.get("technical_component_out_of_15")
        ready = type(momentum) is int and 0 <= momentum <= 15
        watch_only.append({"symbol": symbol, "target_weight_pct": 0,
                           "last_bar": item.get("last_bar"), "close_pkr": item.get("close_pkr"),
                           "momentum_out_of_15": momentum if ready else None,
                           "trend": item.get("setup"),
                           "warnings": item.get("warnings", []),
                           "status": "WATCH_ONLY_PENDING_CONFIRMATION" if ready else "DATA_MISSING",
                           "historical_confirmation_pending": True,
                           "full_score": None, "buy_approved": False})
    rows.sort(key=lambda r: (r["status"] != "RESEARCH_ONLY", r["status"] == "DATA_MISSING",
                             -(r["technical_observations_out_of_35"] or 0), -r["target_weight_pct"], r["symbol"]))
    return {"generated_at_pakistan": verdict.get("generated_at_pakistan"),
            "coverage": sum(r["technical_observations_out_of_35"] is not None for r in rows),
            "total": len(rows), "full_scores_verified": 0, "buy_approvals": 0, "rows": rows,
            "watch_only": watch_only}

def supplement_watch_only(goal, verdict, reference_dir, today):
    """Use independently collected daily OHLCV for pending names; never approve."""
    import pandas as pd
    from agent import analyze
    results = list(verdict.get("results", []))
    present = {r["symbol"] for r in results}
    for symbol in goal.get("watch_only_pending_historical_confirmation", []):
        if symbol in present:
            continue
        path = Path(reference_dir) / (symbol + ".csv")
        try:
            item = analyze(symbol, pd.read_csv(path), today=today)
            from datetime import date
            if not 0 <= (today - date.fromisoformat(item["last_bar"])).days <= 7:
                continue
            results.append(item)
            present.add(symbol)
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            continue
    return {**verdict, "results": results}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--goal", default="legacy_portfolio_goal.json")
    p.add_argument("--report", default="reports/verdict.json")
    p.add_argument("--output", default="reports")
    p.add_argument("--reference-dir", default="data/independent_psx")
    args = p.parse_args()
    source = Path(args.report)
    verdict = json.loads(source.read_text()) if source.is_file() else {}
    from datetime import datetime
    from zoneinfo import ZoneInfo
    goal = json.loads(Path(args.goal).read_text())
    verdict = supplement_watch_only(goal, verdict, args.reference_dir, datetime.now(ZoneInfo("Asia/Karachi")).date())
    result = summarize(goal, verdict)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    (out/"legacy_research.json").write_text(json.dumps(result, indent=2)+"\n")
    lines = ["# Legacy portfolio research", "", f"Coverage: {result['coverage']}/{result['total']}. Full scores and buy approvals: 0.",
             "Technical observations only; independently verified Shariah, fundamentals, costs and private allocation gaps are still required.", "",
             "| Symbol | Target % | Close PKR | Technical /35 | Status |", "|---|---:|---:|---:|---|"]
    for row in result["rows"]:
        close = row["close_pkr"] if row["close_pkr"] is not None else "—"
        score = row["technical_observations_out_of_35"] if row["technical_observations_out_of_35"] is not None else "—"
        lines.append(f"| {row['symbol']} | {row['target_weight_pct']} | {close} | {score} | {row['status']} |")
    if result["watch_only"]:
        lines.extend(["", "## Watch-only: historical confirmation pending", "",
                      "Zero allocation; not included in the target ranking or purchase approval.", "",
                      "| Symbol | Close PKR | Momentum /15 | Setup | Status |",
                      "|---|---:|---:|---|---|"])
        for row in result["watch_only"]:
            close = row["close_pkr"] if row["close_pkr"] is not None else "—"
            score = row["momentum_out_of_15"] if row["momentum_out_of_15"] is not None else "—"
            lines.append(f"| {row['symbol']} | {close} | {score} | {row['trend'] or '—'} | {row['status']} |")
    (out/"legacy_research.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
