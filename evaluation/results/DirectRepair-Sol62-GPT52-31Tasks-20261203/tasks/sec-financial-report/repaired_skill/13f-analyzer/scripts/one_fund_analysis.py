import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd

# The established 13F analyzer metric is a narrow, exact class allowlist.
STOCK_CLASSES = frozenset({
    "com", "common stock", "cl a", "com new", "class a", "stock",
    "common", "com cl a", "com shs",
})
EXPANDED_STOCK_CLASSES = STOCK_CLASSES | {
    "sponsored adr", "sponsored ads", "adr", "equity", "cmn", "cl b",
    "ord shs", "cl a com", "class a com", "cap stk cl a", "comm stk",
    "cl b new", "cap stk cl c", "cl a new", "foreign stock", "shs cl a",
}
COLUMNS = [
    "ACCESSION_NUMBER", "VALUE", "CUSIP", "NAMEOFISSUER", "TITLEOFCLASS",
    "SSHPRNAMTTYPE", "PUTCALL",
]


def read_one_quarter_data(accession_number, quarter, data_root, stock_classes):
    holdings = stocks = aum = stock_aum = 0
    values = Counter()
    issuers = {}
    path = data_root / quarter / "INFOTABLE.tsv"
    for chunk in pd.read_csv(path, sep="\t", dtype=str, usecols=COLUMNS,
                             keep_default_na=False, chunksize=100_000):
        rows = chunk.loc[chunk["ACCESSION_NUMBER"].eq(accession_number)]
        if rows.empty:
            continue
        for value, cusip, issuer, title, amount_type, option in rows[COLUMNS[1:]].itertuples(index=False, name=None):
            value = int(value)
            holdings += 1
            aum += value
            if title.strip().lower() in stock_classes and amount_type.strip().upper() == "SH" and not option.strip():
                stocks += 1
                stock_aum += value
                if cusip.strip():
                    cusip = cusip.strip().upper()
                    values[cusip] += value
                    issuers.setdefault(cusip, issuer)
    if not holdings:
        raise ValueError(f"No holdings for accession {accession_number} in {path}")
    summary = dict(quarter=quarter, accession_number=accession_number,
                   total_holdings=holdings, aum=aum, stock_holdings=stocks,
                   stock_aum=stock_aum)
    return summary, values, issuers


def compare_holdings(current, baseline, issuers, topk):
    changes = []
    for cusip in current.keys() | baseline.keys():
        before, after = baseline[cusip], current[cusip]
        if after != before:
            changes.append(dict(cusip=cusip, issuer=issuers[cusip],
                                value_before=before, value_after=after, dollar_change=after - before))
    increases = sorted((r for r in changes if r["dollar_change"] > 0),
                       key=lambda r: (-r["dollar_change"], r["cusip"]))
    decreases = sorted((r for r in changes if r["dollar_change"] < 0),
                       key=lambda r: (r["dollar_change"], r["cusip"]))
    return increases[:topk], decreases[:topk]


def print_summary(summary):
    print(f"Summary stats for quarter: {summary['quarter']}, accession_number: {summary['accession_number']}")
    print(f"- Total number of holdings: {summary['total_holdings']}")
    print(f"- Total AUM: {summary['aum']}")
    print(f"- Number of stock holdings: {summary['stock_holdings']}")
    print(f"- Total stock AUM: {summary['stock_aum']}")


def main():
    parser = argparse.ArgumentParser(description="Analyze a Form 13F filing and optionally compare with a baseline")
    parser.add_argument("--accession_number", required=True)
    parser.add_argument("--quarter", required=True)
    parser.add_argument("--baseline_quarter")
    parser.add_argument("--baseline_accession_number")
    parser.add_argument("--data-root", type=Path, default=Path("/root"))
    parser.add_argument("--stock-scope", choices=("original", "expanded"), default="original")
    parser.add_argument("--topk", type=int, default=10)
    parser.add_argument("--json", action="store_true", help="Emit machine-readable results")
    args = parser.parse_args()
    if bool(args.baseline_quarter) != bool(args.baseline_accession_number):
        parser.error("supply both --baseline_quarter and --baseline_accession_number to compare")
    if args.topk < 1:
        parser.error("--topk must be positive")
    classes = STOCK_CLASSES if args.stock_scope == "original" else EXPANDED_STOCK_CLASSES
    try:
        summary, current, issuers = read_one_quarter_data(args.accession_number, args.quarter, args.data_root, classes)
        result = {"summary": summary, "stock_scope": args.stock_scope}
        if args.baseline_quarter:
            base, baseline, base_issuers = read_one_quarter_data(
                args.baseline_accession_number, args.baseline_quarter, args.data_root, classes)
            increases, decreases = compare_holdings(current, baseline, base_issuers | issuers, args.topk)
            result.update(baseline_summary=base, top_increases=increases, top_decreases=decreases)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    if args.json:
        print(json.dumps(result))
        return
    print_summary(summary)
    if args.baseline_quarter:
        print_summary(base)
        for label, rows in (("increases", increases), ("decreases", decreases)):
            print(f"Top {args.topk} reported stock value {label} from {args.baseline_quarter} to {args.quarter}:")
            for rank, row in enumerate(rows, 1):
                print(f"[{rank}] CUSIP: {row['cusip']}, Name: {row['issuer']} | Dollar change: {row['dollar_change']}")


if __name__ == "__main__":
    main()
