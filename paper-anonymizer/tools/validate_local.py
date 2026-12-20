"""Replay a perfect submission and single-field errors for each split."""

import argparse
from collections import defaultdict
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


def redact(source, spec, output, skip=None, color=(0, 0, 0)):
    """skip(field, page, slice index) leaves the requested physical location unchanged."""
    with pdf.open(source) as doc:
        annots = set()
        masks = defaultdict(list)
        for field in spec["regions"]:
            if field["kind"] == "preserve":
                continue
            for idx, z in enumerate(field["pieces"]):
                if skip and skip(field, z["page"], idx):
                    continue
                for bb in z["boxes"]:
                    r = pdf.Rect(bb)
                    masks[z["page"]].append(
                        (r, bool(z.get("graphic") or z.get("orcid")), field["kind"])
                    )
            if not skip or not skip(field, 1, 0):
                annots.update(field["links"])
        # Preserve unrelated external links. For PLOS, convert internal targets with a leaking
        # production ID into ordinary page destinations before removing the named destinations.
        for pg, p in enumerate(doc, 1):
            targets = []
            active = masks[pg]
            for link in p.get_links():
                if link.get("uri") in annots:
                    p.delete_link(link)
                elif spec["id"].startswith("p-") and link.get("nameddest"):
                    if 0 <= link.get("page", -1) < len(doc):
                        targets.append(
                            dict(
                                kind=pdf.LINK_GOTO,
                                **{"from": link["from"]},
                                page=link["page"],
                                to=link.get("to", pdf.Point(0, 0)),
                            )
                        )
                    p.delete_link(link)
            if active:
                # Redact glyphs in a narrow central band to avoid deleting text on adjacent lines.
                # Only cover target graphic objects. The visible fill is drawn independently.
                visual = []
                graphics = False
                for r, graphic, kind in active:
                    if graphic:
                        hit = r + (-0.22, -0.22, 0.22, 0.22)
                        graphics = True
                    else:
                        if r.height > 2 * r.width and r.height > 30:
                            # Narrow across a rotated DOI, keeping its full length.
                            dx, dy = 0.32 * r.width, 0.15
                        else:
                            dy = 0.32 * r.height
                            dx = min(0.35, 0.08 * r.width)
                        hit = r + (dx, dy, -dx, -dy)
                    p.add_redact_annot(hit, fill=False, cross_out=False)
                    visual.append(r + (0, -0.15, 0, 0.25) if graphic else r)
                p.apply_redactions(
                    images=pdf.PDF_REDACT_IMAGE_PIXELS if graphics else 0,
                    graphics=pdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED
                    if graphics
                    else 0,
                    text=0,
                )
                shape = p.new_shape()
                for r in visual:
                    h = 0 if r.height > 17 or r.width < 14 else r.height * 0.035
                    shape.draw_rect(r + (-0.04, h, 0.04, -h))
                shape.finish(color=None, fill=color, even_odd=False)
                shape.commit()
            for dest in targets:
                p.insert_link(dest)
        if spec["id"].startswith("p-"):
            for key in ("Names", "Dests", "StructTreeRoot", "MarkInfo", "PieceInfo"):
                if doc.xref_get_key(doc.pdf_catalog(), key)[0] != "null":
                    doc.xref_set_key(doc.pdf_catalog(), key, "null")
        doc.set_metadata({})
        doc.del_xml_metadata()
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            raise FileExistsError(output)
        doc.save(output, garbage=4, deflate=True)


def brief(result):
    return {k: result[k] for k in ("correct", "total", "accuracy", "by_type")}


def controls(split, papers):
    def first(name, kind):
        return next(r["id"] for r in papers[name]["regions"] if r["kind"] == kind)

    queries = [
        ("miss_byline", "paper2.pdf", first("paper2.pdf", "署名")),
        ("miss_credit", "paper3.pdf", first("paper3.pdf", "贡献人")),
        ("erase_content", "paper2.pdf", papers["paper2.pdf"]["id"] + "-keep-02"),
    ]
    if split == "train":
        queries.extend(
            [
                ("miss_address", "paper3.pdf", "p-0311210-013"),
                ("miss_college", "paper3.pdf", "p-0311210-011"),
                ("erase_roles", "paper3.pdf", "p-0311210-keep-24"),
            ]
        )
    if split == "group_02":
        queries.extend([
            ("internship_affiliation", "paper1.pdf", "c-zhang23am-011"),
            ("current_affiliation", "paper1.pdf", "c-zhang23am-016"),
        ])
        queries.extend(
            (f"body_p18_{n}", "paper3.pdf", f"p-0240468-{n:03d}") for n in (41, 42, 43)
        )
    if split == "group_03":
        queries.extend([
            ("additional_author", "paper2.pdf", "i-sainath21-023"),
            ("wrapped_credit", "paper3.pdf", "p-0323755-020"),
            ("erase_roles", "paper3.pdf", "p-0323755-keep-23"),
        ])
    return queries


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
            missed = [
                (name, rid)
                for name, status in result["papers"].items()
                for rid, item in status["regions"].items()
                if not item["correct"]
            ]
            assert missed == expected, (split, directory.name, missed)
            assert (
                result["correct"] == total - len(expected) and result["total"] == total
            )
            return brief(result)

        gold = work / "reference"
        gold.mkdir()
        for name, spec in papers.items():
            redact(source / name, spec, gold / name)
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
                    piece = next(
                        (x for x in field["pieces"] if x.get("purpose") == "role"),
                        field["pieces"][0],
                    )
                    page, coords = piece["page"], piece["boxes"][0]
                    doc[page - 1].add_redact_annot(
                        pdf.Rect(coords) + (0, 2, 0, -2), fill=(1, 1, 1)
                    )
                    doc[page - 1].apply_redactions()
                    doc.save(actual / name, garbage=4, deflate=True)
            else:
                if test in {"miss_address", "miss_college"}:
                    phrase = (
                        "Sivakasi, India"
                        if test == "miss_address"
                        else "College of Applied Medical Sciences"
                    )
                    with (
                        pdf.open(source / name) as original,
                        pdf.open(gold / name) as doc,
                    ):
                        scale = pdf.Matrix(2, 2)
                        clip = original[0].search_for(phrase)[0]
                        pix = original[0].get_pixmap(
                            matrix=scale, clip=clip, alpha=False
                        )
                        doc[0].insert_image(pdf.Rect(pix.irect) / scale, pixmap=pix)
                        doc.save(actual / name, garbage=4, deflate=True)
                else:
                    redact(
                        source / name,
                        papers[name],
                        actual / name,
                        skip=lambda r, page, idx: r["id"] == rid,
                    )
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
