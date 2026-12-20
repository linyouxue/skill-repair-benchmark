"""Rebuild references from the reviewed page boxes and verify the five frozen splits."""
import argparse
import json
from pathlib import Path

import pymupdf as pdf
from matched_references import matched

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Replace frozen references after review")
    args = parser.parse_args()
    snapshot = json.loads((ROOT / "source/snapshot.json").read_bytes())
    labels = json.loads((ROOT / "source/line_labels.json").read_bytes())
    for split, papers in snapshot.items():
        folder = ROOT if split == "train" else ROOT / "evaluation" / split
        inputs = folder / ("environment" if split == "train" else "inputs")
        reference = folder / "verifier/expected_output.json"
        annotated = {}
        for paper in papers:
            with pdf.open(inputs / paper["file"]) as doc:
                regions = matched(doc, paper, labels)
                annotated[paper["file"]] = {"id": paper["source_id"], "pages": len(doc), "regions": regions}
        result = {"split": split, "papers": annotated}
        if args.write:
            reference.write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode())
        elif result != json.loads(reference.read_bytes()):
            raise ValueError(f"Region annotations differ for {split}")
        print(f"{split}: {len(papers)} PDFs")


if __name__ == "__main__":
    main()
