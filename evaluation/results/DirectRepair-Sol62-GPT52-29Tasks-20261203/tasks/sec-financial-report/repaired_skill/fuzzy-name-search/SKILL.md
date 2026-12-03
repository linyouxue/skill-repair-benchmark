---
name: fuzzy-name-search
description: Resolve a manager name to the correct SEC 13F filing accession, or resolve a stock issuer name to its CUSIP, using quarterly TSV files.
---

## Locate the scripts and data

Run Python 3 with `pandas` and `rapidfuzz`. Use the `scripts/` directory next to this `SKILL.md`, not a path relative to the current working directory. In the supplied skill bundle this is `/work/skills/fuzzy-name-search/scripts`:

```bash
SEARCH=/work/skills/fuzzy-name-search/scripts
```

Each script reads `/root/<quarter>/` by default. Use `--data-root /other/path` to point at a parent of the quarter folders. Keep accession numbers and CUSIPs as strings, including all leading zeros.

## Look up a manager in COVERPAGE

```bash
python3 "$SEARCH/search_fund.py" --keywords 'renaissance technologies' --quarter 2025-q3 --topk 3 --json
python3 "$SEARCH/search_fund.py" --keywords 'berkshire hathaway' --quarter 2025-q2 --topk 3 --json
python3 "$SEARCH/search_fund.py" --keywords 'berkshire hathaway' --quarter 2025-q3 --topk 3 --json
```

Take `ACCESSION_NUMBER` from the best match after checking `FILINGMANAGER_NAME` and `REPORTCALENDARORQUARTER`. Verify the parent corporation, not a similarly named subsidiary; the same manager's `FORM13FFILENUMBER` can help confirm its identity across periods. Search separately for each quarter. The quarter directory can contain filings or amendments for **earlier reporting periods**. Keyword search filters `REPORTCALENDARORQUARTER` to the requested quarter-end, keeps original holdings/combination filings (`ISAMENDMENT` blank or `N`), and scores case- and punctuation-normalized names. A blank `ISAMENDMENT` is not a reason to discard a filing. If investigating amendments separately, `NEW HOLDINGS` means a supplement to the stated reporting period, not a complete replacement.

For exact accession lookup, supply the ID rather than keywords. This can also retrieve amendments within the selected folder:

```bash
python3 "$SEARCH/search_fund.py" --accession_number 0001172661-25-003151 --quarter 2025-q2
```

## Look up an issuer's share CUSIP in INFOTABLE

```bash
python3 "$SEARCH/search_stock_cusip.py" --keywords 'palantir' --quarter 2025-q3 --topk 3 --json
```

Use `cusip` from the best-supported match for the **direct share class**, not a put, call, or fund with the issuer's name in its title. Search considers stock-like classes, excludes option rows, normalizes CUSIP case, and reports each candidate CUSIP once. Use the resulting CUSIP and the same quarter with `13f-analyzer`. Both search commands print human-readable results if `--json` is omitted.

If you have only this documentation, read the TSVs directly using their headers. Quarter-filter `COVERPAGE.tsv` and case-fold both the query and each eligible `FILINGMANAGER_NAME` before applying a fuzzy scorer (e.g. RapidFuzz `WRatio`); return the accession from the matched row. For issuer lookup scan `INFOTABLE.tsv` for the best-matching `NAMEOFISSUER`, verify `TITLEOFCLASS`, `SSHPRNAMTTYPE=SH`, and blank `PUTCALL`, and prefer the CUSIP consistently reported across filings. Do not assume `/root/scripts` exists.
