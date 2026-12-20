"""Check the frozen field positions against each PDF and the source inventory."""
from collections import Counter

import pymupdf as pdf


def matched(doc, paper, labels):
    if doc.needs_pass or len(doc) != paper["pages"]:
        raise ValueError(f"Page count or permissions changed for {paper['file']}")
    regions = labels[paper["source_id"]]
    counts = Counter(r["kind"] for r in regions)
    if counts != paper["by_kind"] or len({r["id"] for r in regions}) != len(regions):
        raise ValueError(f"Annotation counts changed for {paper['file']}")
    redact = {r["id"] for r in regions if r["kind"] != "preserve"}
    inside = set(paper["inside_header"])
    if not inside <= redact or len(redact) != paper["redact"] or len(redact - inside) != paper["outside"]:
        raise ValueError(f"Author block mismatch for {paper['file']}")
    pages = [page.rect for page in doc]
    anchors = []
    for r in regions:
        if not r["pieces"]:
            raise ValueError(f"Empty field {r['id']}")
        for part in r["pieces"]:
            p = part["page"]
            if not 1 <= p <= len(doc) or not part["boxes"]:
                raise ValueError(f"Missing page or boxes for {r['id']}")
            for box in part["boxes"]:
                if not pdf.Rect(box).intersects(pages[p - 1]):
                    raise ValueError(f"Invalid page or box for {r['id']}")
            if r["id"] in inside and p != 1:
                raise ValueError(f"Author block outside first page for {r['id']}")
        if r["kind"] == "preserve":
            anchors.append(r["pieces"][0]["page"])
        elif (r["location"] == "栏内") != (r["id"] in inside):
            raise ValueError(f"Affiliation position mismatch for {r['id']}")
    if sorted(anchors) != list(range(1, len(doc) + 1)):
        raise ValueError(f"Expected one preservation region per page in {paper['file']}")
    return regions
