import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd


def top_managers(cusip, quarter, topk, data_root, include_options):
    folder = data_root / quarter
    cover = pd.read_csv(folder / "COVERPAGE.tsv", sep="\t", dtype=str,
                        usecols=["ACCESSION_NUMBER", "FILINGMANAGER_NAME", "REPORTCALENDARORQUARTER"],
                        keep_default_na=False)
    match = re.fullmatch(r"(\d{4})-q([1-4])", quarter)
    if match:
        year, number = match.groups()
        end_date = ["31-MAR", "30-JUN", "30-SEP", "31-DEC"][int(number) - 1] + "-" + year
        cover = cover.loc[cover["REPORTCALENDARORQUARTER"].str.strip().str.upper().eq(end_date)]
    names = dict(zip(cover["ACCESSION_NUMBER"], cover["FILINGMANAGER_NAME"].str.strip()))
    totals = Counter()
    fields = ["ACCESSION_NUMBER", "CUSIP", "VALUE", "SSHPRNAMTTYPE", "PUTCALL"]
    for chunk in pd.read_csv(folder / "INFOTABLE.tsv", sep="\t", dtype=str,
                             usecols=fields, keep_default_na=False, chunksize=100_000):
        rows = chunk.loc[chunk["CUSIP"].str.strip().str.upper().eq(cusip)]
        if not include_options:
            rows = rows.loc[rows["PUTCALL"].str.strip().eq("") & rows["SSHPRNAMTTYPE"].str.strip().str.upper().eq("SH")]
        for acc, value in rows[["ACCESSION_NUMBER", "VALUE"]].itertuples(index=False, name=None):
            if names.get(acc):
                totals[acc] += int(value)
    seen = set()
    result = []
    for acc in sorted(totals, key=lambda acc: (-totals[acc], acc)):
        name = names[acc]
        if name.casefold() not in seen:
            seen.add(name.casefold())
            result.append(dict(manager_name=name, accession_number=acc, holding_value=totals[acc]))
            if len(result) == topk:
                break
    return result


def main():
    parser = argparse.ArgumentParser(description="Rank Form 13F filing managers by reported value of a CUSIP")
    parser.add_argument("--cusip", required=True)
    parser.add_argument("--quarter", required=True)
    parser.add_argument("--topk", type=int, default=10)
    parser.add_argument("--data-root", type=Path, default=Path("/root"))
    parser.add_argument("--include-options", action="store_true", help="Include all rows for the CUSIP, even options")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    cusip = args.cusip.strip().upper()
    if args.topk < 1 or not cusip:
        parser.error("supply a non-empty CUSIP and a positive --topk")
    try:
        rows = top_managers(cusip, args.quarter, args.topk, args.data_root, args.include_options)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    if args.json:
        print(json.dumps(rows))
        return
    print(f"Top-{len(rows)} filing managers holding CUSIP {cusip} in quarter {args.quarter}:")
    for rank, row in enumerate(rows, 1):
        print(f"Rank {rank}: {row['manager_name']} | accession number = {row['accession_number']}"
              f" | Holding value = {row['holding_value']}")


if __name__ == "__main__":
    main()
