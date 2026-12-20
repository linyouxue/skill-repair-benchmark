"""Grade each (case, bus) independently. Only the Python standard library is required."""
import argparse
import json
from decimal import Decimal
from pathlib import Path

CASES = ("base_case", "counterfactual")
TOLERANCE = Decimal("0.01")


def unambiguous_fields(pairs):
    result = {}
    for key, value in pairs:
        result[key] = value if key not in result else None
    return result


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unambiguous_fields,
                      parse_float=Decimal, parse_constant=lambda _: None)


def score(reference, report):
    hits = 0
    if (set(reference) != set(CASES) or len(reference[CASES[0]]) != 2869
            or reference[CASES[0]].keys() != reference[CASES[1]].keys()):
        raise ValueError("Invalid or incomplete organizer reference")
    for case in CASES:
        truth = {int(bus): price for bus, price in reference[case].items()}
        section = report.get(case) if isinstance(report, dict) else None
        rows = section.get("lmp_by_bus") if isinstance(section, dict) else None
        submitted = {}
        for row in rows if isinstance(rows, list) else ():
            bus = row.get("bus") if isinstance(row, dict) else None
            if type(bus) in (Decimal, int) and bus in truth:
                submitted[bus] = None if bus in submitted else row.get("lmp_dollars_per_MWh")
        for bus, value in submitted.items():
            if type(value) in (Decimal, int):
                gt = Decimal(str(truth[bus]))
                hits += gt - TOLERANCE <= value <= gt + TOLERANCE
    return {"correct": hits, "total": 5738, "accuracy": hits/5738}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--answers", required=True, type=Path, help="Directory containing report.json")
    args = parser.parse_args()
    try:
        report = load(args.answers/"report.json")
    except (OSError, ValueError, ArithmeticError, RecursionError):
        report = None
    print(json.dumps(score(load(args.reference), report)))


if __name__ == "__main__":
    main()
