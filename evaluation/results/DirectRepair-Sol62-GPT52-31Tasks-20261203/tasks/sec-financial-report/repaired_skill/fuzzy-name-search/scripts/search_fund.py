import argparse
import json
import re
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

FIELDS = [
    "ACCESSION_NUMBER", "REPORTCALENDARORQUARTER", "FILINGMANAGER_NAME",
    "FILINGMANAGER_STREET1", "FILINGMANAGER_CITY", "FILINGMANAGER_STATEORCOUNTRY",
    "FORM13FFILENUMBER", "ISAMENDMENT", "AMENDMENTTYPE", "REPORTTYPE",
]


def normalize(name):
    return " ".join(re.findall(r"\w+", name.casefold()))


def search_funds(cover, quarter, keywords, accession_number, topk):
    if accession_number:
        rows = cover.loc[cover["ACCESSION_NUMBER"].eq(accession_number)]
        return [dict(row, score=100.0) for row in rows.to_dict("records")]

    match = re.fullmatch(r"(\d{4})-q([1-4])", quarter)
    if match:
        year, number = match.groups()
        end_date = ["31-MAR", "30-JUN", "30-SEP", "31-DEC"][int(number) - 1] + "-" + year
        cover = cover.loc[cover["REPORTCALENDARORQUARTER"].str.strip().str.upper().eq(end_date)]
    cover = cover.loc[
        cover["ISAMENDMENT"].str.strip().str.upper().isin(["", "N"])
        & cover["REPORTTYPE"].str.strip().str.upper().ne("13F NOTICE")
    ].copy()
    cover["match_name"] = cover["FILINGMANAGER_NAME"].map(normalize)
    cover = cover.loc[cover["match_name"].ne("")].drop_duplicates("match_name")
    matches = process.extract(normalize(keywords), cover["match_name"].tolist(),
                              scorer=fuzz.WRatio, limit=topk)
    return [dict(cover.iloc[index][FIELDS], score=score) for _, score, index in matches]


def main():
    parser = argparse.ArgumentParser(description="Search Form 13F COVERPAGE for a filing manager")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--keywords")
    mode.add_argument("--accession_number")
    parser.add_argument("--quarter", required=True)
    parser.add_argument("--topk", type=int, default=10)
    parser.add_argument("--data-root", type=Path, default=Path("/root"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.topk < 1 or not (args.accession_number or normalize(args.keywords or "")):
        parser.error("supply a non-empty search term or accession and a positive --topk")
    try:
        cover = pd.read_csv(args.data_root / args.quarter / "COVERPAGE.tsv", sep="\t",
                            dtype=str, usecols=FIELDS, keep_default_na=False)
        rows = search_funds(cover, args.quarter, args.keywords, args.accession_number, args.topk)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    if args.json:
        print(json.dumps(rows))
    elif not rows:
        print(f"No matching filing found in {args.quarter}")
    else:
        for rank, row in enumerate(rows, 1):
            print(f"** Rank {rank} (score = {row['score']:.3f}) **")
            for field in FIELDS:
                print(f"  {field}: {row[field]}")
            print()


if __name__ == "__main__":
    main()
