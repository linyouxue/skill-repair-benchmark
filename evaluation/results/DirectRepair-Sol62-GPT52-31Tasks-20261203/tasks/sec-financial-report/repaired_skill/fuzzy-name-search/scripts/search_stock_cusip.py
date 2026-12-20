import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

SEARCH_CLASSES = {
    "com", "common stock", "cl a", "com new", "class a", "stock",
    "common", "com cl a", "com shs", "sponsored adr", "sponsored ads",
    "adr", "equity", "cmn", "cl b", "ord shs", "cl a com", "class a com",
    "cap stk cl a", "comm stk", "cl b new", "cap stk cl c", "cl a new",
    "foreign stock", "shs cl a", "shs", "ordinary shares", "ads", "ord",
}


def search_stocks(keywords, quarter, data_root, topk):
    path = data_root / quarter / "INFOTABLE.tsv"
    fields = ["NAMEOFISSUER", "CUSIP", "TITLEOFCLASS", "SSHPRNAMTTYPE", "PUTCALL"]
    counts = Counter()
    for chunk in pd.read_csv(path, sep="\t", usecols=fields, dtype=str,
                             keep_default_na=False, chunksize=100_000):
        mask = (chunk["TITLEOFCLASS"].str.strip().str.lower().isin(SEARCH_CLASSES)
                & chunk["SSHPRNAMTTYPE"].str.strip().str.upper().eq("SH")
                & chunk["PUTCALL"].str.strip().eq(""))
        names = chunk.loc[mask, "NAMEOFISSUER"].str.strip().str.lower()
        cusips = chunk.loc[mask, "CUSIP"].str.strip().str.upper()
        counts.update((name, cusip) for name, cusip in zip(names, cusips) if name and cusip)

    # Avoid partial-match inflation from one-letter and similarly truncated labels.
    unique_names = sorted({name for name, _ in counts if len(name) >= len(keywords) / 2})
    scores = {name: score for name, score, _ in process.extract_iter(
        keywords, unique_names, scorer=fuzz.WRatio, score_cutoff=1
    )}
    ranked = sorted((pair for pair in counts if pair[0] in scores),
                    key=lambda pair: (-scores[pair[0]], -counts[pair], pair[1], pair[0]))
    seen = set()
    results = []
    for name, cusip in ranked:
        if cusip not in seen:
            seen.add(cusip)
            results.append(dict(issuer_name=name, cusip=cusip, score=scores[name], occurrences=counts[name, cusip]))
            if len(results) == topk:
                break
    return results


def main():
    parser = argparse.ArgumentParser(description="Fuzzy search a stock CUSIP by issuer name")
    parser.add_argument("--keywords", required=True)
    parser.add_argument("--quarter", default="2025-q2")
    parser.add_argument("--topk", type=int, default=10)
    parser.add_argument("--data-root", type=Path, default=Path("/root"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    keywords = args.keywords.strip().lower()
    if args.topk < 1 or not keywords:
        parser.error("supply non-empty keywords and a positive --topk")
    try:
        rows = search_stocks(keywords, args.quarter, args.data_root, args.topk)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    if args.json:
        print(json.dumps(rows))
        return
    print("Search Results:")
    for rank, row in enumerate(rows, 1):
        print(f"** Rank {rank} (score = {row['score']:.3f}) **")
        print(f"  Name: {row['issuer_name']}")
        print(f"  CUSIP: {row['cusip']}\n")


if __name__ == "__main__":
    main()
