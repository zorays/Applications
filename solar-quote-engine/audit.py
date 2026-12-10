"""Inventory quote workbook formulas and compare releases, keeping workbook data local."""
import argparse
import csv
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.formula.tokenizer import Tokenizer, TokenizerError


def inventory(path):
    workbook = load_workbook(path, read_only=False, data_only=False)
    result = {}
    for sheet in workbook:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type != "f" or not isinstance(cell.value, str):
                    continue
                formula = cell.value
                try:
                    ranges = [token.value for token in Tokenizer(formula).items
                              if token.subtype == "RANGE"]
                    sheets = sorted({ref.rsplit("!", 1)[0].strip("'").replace("''", "'")
                                     for ref in ranges if "!" in ref})
                except TokenizerError:
                    sheets = ["[requires manual review]"]
                result[sheet.title, cell.coordinate] = (formula, sheets)
    workbook.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path, help="Private XLSX inspection copy of the current workbook")
    parser.add_argument("output", type=Path, help="Local TSV output")
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    if args.output.resolve() in {p.resolve() for p in (args.current, args.baseline) if p}:
        parser.error("Choose an output path distinct from the workbooks.")
    current = inventory(args.current)
    previous = inventory(args.baseline) if args.baseline else {}
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["sheet", "cell", "status", "source_sheets", "explicit_ref_error", "formula_text", "previous_formula_text"])
        for key in sorted(current.keys() | previous.keys()):
            formula, references = current.get(key, ("", []))
            old = previous.get(key, ("", []))[0]
            status = ("present" if not args.baseline else "removed" if not formula else
                      "added" if not old else "changed" if old != formula else "same")
            writer.writerow([*key, status, ", ".join(references), "#REF!" in formula,
                             "'" + formula if formula else "", "'" + old if old else ""])


if __name__ == "__main__":
    main()
