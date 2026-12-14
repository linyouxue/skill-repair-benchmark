"""Replay a perfect submission and single-field errors for each split."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import shutil
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as pdf
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT / "verifier"))
from prepare_task import SPLITS, prepare
from score_accuracy import score as grade


def make_submission(src, dest, spec, mode, skip=None):
    with pdf.open(src) as doc:
        for reg in spec["regions"]:
            if reg["kind"] == "preserve" or reg["id"] == skip:
                continue
            if mode == "first_page" and reg["pieces"][0][0] != 1:
                continue
            if mode == "byline_only" and reg["kind"] != "byline":
                continue
            for p, *coords in reg["pieces"]:
                rect = pdf.Rect(coords) + (-0.3,-0.3,0.3,0.3)
                if mode == "overlay":
                    doc[p-1].draw_rect(rect, color=None, fill=(0,0,0), overlay=True)
                else:
                    fill = (0,0,0) if mode == "black" else (1,1,1)
                    doc[p-1].add_redact_annot(rect, fill=fill, cross_out=False)
        if mode != "overlay":
            for page in doc:
                page.apply_redactions(images=2, graphics=0)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(dest, garbage=4, deflate=True)


def brief(result):
    return {k: result[k] for k in ("correct", "total", "accuracy", "by_type")}


def controls(split, papers):
    if split == "train":
        return [
            ("miss_supplement", "paper1.pdf", "r15"),
            ("miss_crossline", "paper1.pdf", "r43"),
            ("miss_consortium", "paper2.pdf", "r43"),
            ("miss_credit", "paper3.pdf", "r47"),
            ("erase_roles", "paper3.pdf", "k05"),
        ]

    def first(name, kind):
        return next(r["id"] for r in papers[name]["regions"] if r["kind"] == kind)

    return [
        ("miss_byline", "paper2.pdf", first("paper2.pdf", "byline")),
        ("miss_outside", "paper3.pdf", first("paper3.pdf", "self_reference")),
        ("erase_content", "paper2.pdf", "k02"),
    ]


def verify_split(split):
    with TemporaryDirectory(prefix="paper-anon-check-") as folder:
        work = Path(folder)
        task = prepare(split, work / "tasks" / "paper-anonymizer")
        source = task / "environment"
        gt = json.loads((task / "verifier/expected_output.json").read_bytes())
        papers = gt["papers"]
        assert not list(source.rglob("expected_output.json"))
        total = json.loads((task / "EXPORT.json").read_bytes())["items"]

        def check(directory, expected):
            result = grade(gt, source, directory)
            missed = [(name, rid) for name, status in result["papers"].items()
                      for rid, item in status["regions"].items() if not item["correct"]]
            assert missed == expected, (split, directory.name, missed)
            assert result["correct"] == total - len(expected) and result["total"] == total
            return brief(result)

        gold = work / "reference"
        gold.mkdir()
        for name, spec in papers.items():
            make_submission(source / name, gold / name, spec, "white")
        tests = {"oracle": check(gold, [])}
        for test, name, rid in controls(split, papers):
            actual = work / test
            actual.mkdir()
            for p in gold.glob("paper*.pdf"):
                if p.name != name:
                    shutil.copyfile(p, actual / p.name)
            field = next(r for r in papers[name]["regions"] if r["id"] == rid)
            if field["kind"] == "preserve":
                with pdf.open(gold / name) as doc:
                    page, *coords = field["pieces"][0]
                    doc[page - 1].add_redact_annot(pdf.Rect(coords), fill=(1, 1, 1))
                    doc[page - 1].apply_redactions()
                    doc.save(actual / name, garbage=4, deflate=True)
            else:
                make_submission(source / name, actual / name, papers[name], "white", skip=rid)
            tests[test] = {"paper": name, "region": rid, **check(actual, [(name, rid)])}
        return tests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "tools/validation.json")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        result = dict(zip(SPLITS, pool.map(verify_split, SPLITS)))
    args.output.write_bytes((json.dumps(result, indent=2) + "\n").encode())
    for group, info in result.items():
        print(group, info["oracle"]["correct"], "/", info["oracle"]["total"])
