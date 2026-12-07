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
    rows.sort(key=lambda r: (r["status"] != "RESEARCH_ONLY", r["status"] == "DATA_MISSING",
                             -(r["technical_observations_out_of_35"] or 0), -r["target_weight_pct"], r["symbol"]))
    return {"generated_at_pakistan": verdict.get("generated_at_pakistan"),
            "coverage": sum(r["technical_observations_out_of_35"] is not None for r in rows),
            "total": len(rows), "full_scores_verified": 0, "buy_approvals": 0, "rows": rows}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--goal", default="legacy_portfolio_goal.json")
    p.add_argument("--report", default="reports/verdict.json")
    p.add_argument("--output", default="reports")
    args = p.parse_args()
    source = Path(args.report)
    verdict = json.loads(source.read_text()) if source.is_file() else {}
    result = summarize(json.loads(Path(args.goal).read_text()), verdict)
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
    (out/"legacy_research.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
