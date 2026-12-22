"""Redact academic PDFs by reading order and glyph position, then audit saved copies."""

import argparse
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

import fitz


ABSTRACT = re.compile(r"^abstract\b", re.I)
HEADING = r"^(?:\d+(?:\.\d+)*[.)]?\s+)?"
BIBLIOGRAPHY = re.compile(HEADING + r"(?:references|bibliography)[.:]?$", re.I)
ACKNOWLEDGMENT = re.compile(HEADING + r"(?:acknowledg(?:e)?ments?|funding(?: statement)?)[.:]?$", re.I)
CREDIT = re.compile(
    r"^(?:conceptualization|data curation|formal analysis|funding acquisition|"
    r"investigation|methodology|project administration|resources|software|"
    r"supervision|validation|visualization|writing\s*[-–—:]\s*(?:original draft|"
    r"review (?:&|and) editing))\s*:", re.I
)
NEXT_SECTION = re.compile(
    r"^(?:\d+(?:\.\d+)*[.)]?\s+[A-Z]|[A-Z]\.\s+[A-Z]|author contributions?|"
    r"appendix|declarations?|supplementary material|competing interests?|data availability|"
    r"conflicts? of interest|ethics? (?:statement|approval)|limitations?|conclusions?)", re.I
)
SUPPORT = re.compile(
    r"\b(?:grants?|funde?d|support(?:ed|ing)?|funding|project number|fellowship|"
    r"university|institute|foundation|financial assistance|sponsor(?:ed)?)\b", re.I
)
NEUTRAL = re.compile(r"\b(?:no (?:specific )?(?:funding|financial support)|did not receive)\b", re.I)
VENUE = re.compile(r"\b(?:journal|interspeech|conference|symposium|workshop|proceedings|transactions)\b", re.I)
DOI = re.compile(r"\b10\.\d{4,9}/[-a-z0-9._;()/]+", re.I)
REPOSITORY = re.compile(r"(?:github\.com|gitlab\.com|bitbucket\.org)/([^/\s]+)/[^\s]+", re.I)
PUBLICATION = re.compile(r"^(?:citation|published|accepted|received|peer review history)\s*:", re.I)
CONTACT = re.compile(r"(?:\bcorrespond(?:ence|ing author)|\bequal contribution|@|orcid\.org/)", re.I)
ARXIV = re.compile(r"arxiv\s*:\s*[\w./-]+", re.I)


@dataclass
class Line:
    page: int
    block: int
    box: fitz.Rect
    text: str
    chars: list
    size: float
    column: int

    def span(self, start=0, end=None):
        selected = self.chars[start:end]
        box = fitz.Rect()
        for char in selected:
            if not char["c"].isspace():
                box |= fitz.Rect(char["bbox"])
        return box


def layout(page):
    rows = []
    for number, block in enumerate(page.get_text("rawdict", flags=0)["blocks"]):
        for line in block.get("lines", []):
            spans = line["spans"]
            chars = [char for span in spans for char in span["chars"]]
            text = "".join(char["c"] for char in chars)
            if not text.strip():
                continue
            box = fitz.Rect(line["bbox"])
            size = max(spans, key=lambda span: len(span["chars"]))["size"]
            rows.append(Line(page.number, number, box, text, chars, size,
                             int(box.x0 >= page.rect.width / 2)))
    return sorted(rows, key=lambda line: (line.column, line.box.y0, line.box.x0))


def identifier(text):
    return re.sub(r"[^a-z0-9]", "", text.casefold())


class Plan:
    def __init__(self):
        self.targets = defaultdict(dict)
        self.protected = defaultdict(list)
        self.links = set()
        self.notes = []

    def mark(self, line, kind, start=0, end=None):
        box = line.span(start, end)
        if not box.is_empty:
            self.targets[line.page][tuple(box)] = kind

    def keep(self, line, end=None):
        self.protected[line.page].append((line.span(0, end), line.text[:end].strip()))


def front_matter(page, rows, plan):
    """Find the main byline by typography, keeping parallel journal sidebars separate."""
    abstract = next((line for line in rows if ABSTRACT.match(line.text.strip())), None)
    limit = abstract.box.y0 if abstract else page.rect.height * .36
    candidates = [line for line in rows if line.box.y1 < limit and len(line.text.strip()) >= 14
                  and not DOI.search(line.text) and not CONTACT.search(line.text)]
    if not candidates:
        plan.notes.append("Check title, byline and address boundaries manually.")
        return ""
    title = max(candidates, key=lambda line: line.size)
    title_rows = [line for line in candidates if line.size >= title.size * .94
                  and (line.block == title.block or abs(line.box.y0 - title.box.y0) < 3 * title.size)]
    title_end = max(line.box.y1 for line in title_rows)
    title_left = min(line.box.x0 for line in title_rows)
    sidebar = (abstract is not None and title_left > page.rect.width * .28
               and abs(abstract.box.x0 - title_left) < title.size)
    for line in title_rows:
        plan.keep(line)
    byline = []
    for line in rows:
        if not (title_end <= line.box.y0 < limit):
            continue
        if sidebar and line.box.x1 < title_left - 6:
            continue
        if re.match(r"^(?:editor|academic editor)\s*:", line.text.strip(), re.I):
            continue
        plan.mark(line, "byline")
        byline.append(line.text)
    if not byline:
        plan.notes.append("No byline detected. Inspect the first page.")
    return " ".join(byline)


def publication_marks(doc, pages, plan, byline):
    """Use the paper's imprints and own DOI to find repeated publication identifiers."""
    own_dois = set()
    imprints = set()
    for line in pages[0]:
        if line.box.y0 > doc[0].rect.height * .85 or line.box.y1 < doc[0].rect.height * .10:
            own_dois.update(x.rstrip(".,;)").casefold() for x in DOI.findall(line.text))
            if "|" in line.text and DOI.search(line.text):
                imprints.add(identifier(line.text.split("|", 1)[0]))
    author_words = set(re.findall(r"[a-z]{3,}", byline.lower()))
    for page, rows in zip(doc, pages):
        blocks = defaultdict(list)
        for line in rows:
            blocks[line.block].append(line)
        for block in blocks.values():
            joined = " ".join(line.text.strip() for line in block)
            top = max(line.box.y1 for line in block) <= page.rect.height * .10
            if page.number == 0 and top and VENUE.search(joined):
                for line in block:
                    plan.mark(line, "venue")
            if page.number == 0 and PUBLICATION.match(joined):
                for line in block:
                    plan.mark(line, "publication details")
            if re.match(r"^funding\s*:", joined, re.I) and not NEUTRAL.search(joined):
                for line in block:
                    end = re.search(r"\bthe funders? (?:had|have|did)\b", line.text, re.I)
                    plan.mark(line, "funding", end=end.start() if end else None)
                    if end:
                        break
            if re.match(r"^data availability", joined, re.I) and CONTACT.search(joined):
                contact = False
                for line in block:
                    start = re.search(r"\b(?:data )?requests? (?:can|may|should)|\bcontact\b", line.text, re.I)
                    contact = contact or start is not None or bool(CONTACT.search(line.text))
                    if contact:
                        plan.mark(line, "data contact", start.start() if start else 0)
            for line in block:
                text = line.text.strip()
                margin = line.box.y0 < page.rect.height * .09 or line.box.y1 > page.rect.height * .91
                if margin and identifier(text) in imprints:
                    plan.mark(line, "venue")
                if page.number and line.box.y1 < page.rect.height * .09:
                    words = set(re.findall(r"[a-z]{3,}", text.lower()))
                    if ("," in text or "et al" in text.lower()) and len(words & author_words) >= 2:
                        plan.mark(line, "author header")
                if any(doi in text.casefold() for doi in own_dois):
                    plan.mark(line, "article DOI")
                if ARXIV.search(text) and (margin or page.number == 0):
                    plan.mark(line, "preprint")
                if not page.number and re.match(r"^(?:copyright\b|©)", text, re.I):
                    end = re.search(r"\bthis is an open\b", line.text, re.I)
                    plan.mark(line, "copyright", end=end.start() if end else None)
                if not page.number and margin and re.search(r"https?://[^ ]+/(?:papers?|articles?)/", text, re.I):
                    plan.mark(line, "publication URL")
                if not page.number and line.box.y0 > page.rect.height * .72 and CONTACT.search(text):
                    plan.mark(line, "contact note")

        for link in page.get_links():
            uri = link.get("uri", "")
            decoded = unquote(uri).casefold()
            if any(doi in decoded for doi in own_dois):
                plan.links.add(uri)
            if page.number == 0 and ("orcid.org/" in decoded or decoded.startswith("mailto:")):
                plan.links.add(uri)


def declarations(doc, pages, plan, byline):
    """Process each column in reading order, including the text above References."""
    in_ack = False
    previous = None
    previous_credit = False
    byline_words = set(re.findall(r"[a-z]{4,}", byline.lower()))
    for page, rows in zip(doc, pages):
        for line in rows:
            text = line.text.strip()
            if line.box.y1 < page.rect.height * .075 or line.box.y0 > page.rect.height * .93:
                continue
            if BIBLIOGRAPHY.fullmatch(text):
                plan.keep(line)
                return
            if ACKNOWLEDGMENT.fullmatch(text):
                plan.keep(line)
                in_ack = True
                previous = line
                continue
            role = CREDIT.match(line.text.lstrip())
            if role:
                in_ack = False
                end = line.text.index(":") + 1
                plan.keep(line, end)
                plan.mark(line, "contributor", end)
                previous_credit = text.endswith((",", ";", "-"))
                previous = line
                continue
            if previous_credit and not NEXT_SECTION.match(text):
                plan.mark(line, "contributor continuation")
                previous_credit = text.endswith((",", ";", "-"))
                previous = line
                continue
            previous_credit = False
            if in_ack:
                starts_section = NEXT_SECTION.match(text) or line.size > previous.size * 1.17
                if starts_section or (previous.page != line.page and previous.text.endswith(".")):
                    in_ack = False
                else:
                    block = " ".join(row.text for row in rows if row.block == line.block)
                    if SUPPORT.search(block) and not NEUTRAL.search(block):
                        end = re.search(r"\bwe (?:would (?:also )?like to )?thank\b", line.text, re.I)
                        plan.mark(line, "support", end=end.start() if end else None)
                        if end:
                            in_ack = False
                    previous = line
            for match in REPOSITORY.finditer(line.text):
                owner = identifier(match.group(1))
                context = " ".join(row.text for row in rows if row.block == line.block)
                if any(word in owner for word in byline_words) or re.search(
                        r"(?:our (?:code|project|data)|code for (?:replicating|this)|we release)", context, re.I):
                    plan.mark(line, "author project", match.start(), match.end())


def make_plan(doc):
    pages = [layout(page) for page in doc]
    plan = Plan()
    byline = front_matter(doc[0], pages[0], plan)
    publication_marks(doc, pages, plan, byline)
    declarations(doc, pages, plan, byline)
    return plan


def apply(doc, plan, destination):
    for page in doc:
        targets = plan.targets[page.number]
        for link in page.get_links():
            uri = link.get("uri")
            if uri and (uri in plan.links or any(fitz.Rect(link["from"]).intersects(box) for box in targets)):
                plan.links.add(uri)
                page.delete_link(link)
        for box in targets:
            page.add_redact_annot(fitz.Rect(box), fill=(1, 1, 1), cross_out=False)
        if targets:
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE,
                                  graphics=fitz.PDF_REDACT_LINE_ART_NONE)
    doc.set_metadata({})
    doc.del_xml_metadata()
    doc.save(destination, garbage=4, deflate=True)


def verify(original, saved, plan):
    if len(original) != len(saved):
        raise ValueError("Page count changed")
    issues = list(plan.notes)
    if saved.get_xml_metadata() or any(saved.metadata.get(k) for k in ("author", "title", "subject", "keywords")):
        issues.append("Check PDF properties and XMP.")
    for before, after in zip(original, saved):
        if before.rect != after.rect or before.rotation != after.rotation:
            raise ValueError(f"Geometry changed on page {before.number + 1}")
        page_number = after.number + 1
        if any(link.get("uri") in plan.links for link in after.get_links()):
            issues.append(f"p{page_number}: residual identifying link")
        for box, expected in plan.protected[after.number]:
            if identifier(expected) not in identifier(after.get_textbox(box + (-.5, -.5, .5, .5))):
                issues.append(f"p{page_number}: inspect preserved heading or label {expected[:45]!r}")
        for box, kind in plan.targets[after.number].items():
            if identifier(after.get_textbox(fitz.Rect(box))):
                issues.append(f"p{page_number}: inspect residual {kind}")
        if len(before.get_text()) > 500 and len(after.get_text()) < 100:
            issues.append(f"p{page_number}: unusually little text left")
    return issues


def process(source, output, check):
    with fitz.open(source) as original:
        plan = make_plan(original)
        if not check:
            with TemporaryDirectory(dir=output.parent) as directory:
                draft = Path(directory) / output.name
                with fitz.open(source) as copy:
                    apply(copy, plan, draft)
                with fitz.open(draft) as saved:
                    issues = verify(original, saved, plan)
                draft.replace(output)
        else:
            with fitz.open(output) as saved:
                issues = verify(original, saved, plan)
        counts = Counter(kind for targets in plan.targets.values() for kind in targets.values())
        print(f"{source.name}: checked {len(original)} pages; target lines {dict(counts)}", flush=True)
        for warning in dict.fromkeys(issues):
            print("REVIEW", warning, flush=True)
        if not issues:
            print("Saved PDF checks passed for identified fields and protected text.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("/root"))
    parser.add_argument("--output", type=Path, default=Path("/root/redacted"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("Choose a separate output folder.")
    files = sorted(args.source.glob("paper*.pdf"))
    if not files:
        parser.error("No paper PDFs found.")
    args.output.mkdir(parents=True, exist_ok=True)
    fitz.TOOLS.set_small_glyph_heights(True)
    failures = []
    for source in files:
        try:
            process(source, args.output / source.name, args.check)
        except Exception as error:
            failures.append(source.name)
            print(f"ERROR {source.name}: {error}", flush=True)
    if failures:
        raise SystemExit(f"Inspect failed documents: {failures}")


if __name__ == "__main__":
    main()
