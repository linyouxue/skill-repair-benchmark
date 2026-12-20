#!/usr/bin/env python3
"""Inventory a collection, then apply and verify a reviewed subject manifest."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import posixpath
import subprocess
import sys
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inventory_paths(scope):
    for path in sorted(scope.rglob('*')):
        if path.is_file() or path.is_symlink():
            yield path


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def command(*args):
    proc = subprocess.run(args, capture_output=True, text=True, errors='replace', timeout=30)
    if proc.returncode:
        raise ValueError(proc.stderr.strip()[:300] or f'{args[0]} exited {proc.returncode}')
    return proc.stdout


def paragraphs(xml):
    for p in ET.fromstring(xml).iter():
        if p.tag.endswith('}p'):
            yield ''.join(t.text or '' for t in p.iter() if t.tag.endswith('}t'))


def slide_parts(archive):
    relationships = ET.fromstring(archive.read('ppt/_rels/presentation.xml.rels'))
    targets = {r.attrib['Id']: r.attrib['Target'] for r in relationships
               if r.attrib['Type'].endswith('/slide') and r.get('TargetMode') != 'External'}
    presentation = ET.fromstring(archive.read('ppt/presentation.xml'))
    for slide in presentation.findall('.//{*}sldIdLst/{*}sldId')[:8]:
        rid = next((v for k, v in slide.attrib.items() if k.endswith('}id')), None)
        target = targets[rid]
        yield posixpath.normpath(target.lstrip('/') if target.startswith('/') else 'ppt/' + target)


def extract(path):
    ext = path.suffix.lower()
    title = ''
    if ext == '.pdf':
        try:
            info = command('pdfinfo', str(path))
            title = next((line[6:].strip() for line in info.splitlines() if line.startswith('Title:')), '')
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass  # The title on the page is often better than metadata anyway.
        text = command('pdftotext', '-f', '1', '-l', '3', str(path), '-')
    elif ext in {'.docx', '.pptx'}:
        with ZipFile(path) as archive:
            if ext == '.docx':
                parts = ['word/document.xml']
            else:
                parts = slide_parts(archive)
            text = '\n'.join(p for name in parts for p in paragraphs(archive.read(name)))
    elif ext in {'.txt', '.md', '.csv', '.tsv'}:
        with path.open(encoding='utf-8-sig', errors='replace') as stream:
            text = stream.read(24_000)
    else:
        return '', '', 'Use an appropriate read-only extractor or visual inspection.'
    text = unicodedata.normalize('NFKC', text).replace('\x00', '')
    status = 'Little or no text; use OCR, rendering, metadata, or another extractor.' if sum(c.isalpha() for c in text) < 60 else 'OK'
    return title, text, status


def compact(text):
    return ' '.join(text.split())


def tsv(path, rows, mode='x'):
    with path.open(mode, newline='', encoding='utf-8') as stream:
        csv.writer(stream, delimiter='\t', lineterminator='\n').writerows(rows)


def inventory(args):
    scope = Path(args.scope).resolve(strict=True)
    destination = Path(args.destination).resolve()
    scratch = Path(args.work).resolve()
    folders = args.folders
    require(scope.is_dir() and destination.is_relative_to(scope), 'Destination must be at or below the collection scope.')
    require(not scratch.is_relative_to(scope), 'Keep working files outside the collection scope.')
    require(len(folders) == len(set(folders)), 'Folder list has duplicates.')
    require(all(x not in {'', '.', '..'} and Path(x).name == x for x in folders), 'Use exact single-component folder names.')
    extensions = {'.' + ext.lower().lstrip('.') for ext in args.extensions}
    files = list(inventory_paths(scope))
    selected = [p for p in files if p.suffix.lower() in extensions]
    require(selected, f'No matching documents in {scope}')
    require(all(not p.is_symlink() and p.is_file() for p in selected), 'Document path is a symlink or not a regular file.')
    scratch.mkdir(mode=0o700)
    (scratch / 'excerpts').mkdir()
    entries = []
    review = [('id', 'source', 'status', 'metadata_title', 'opening')]
    for i, path in enumerate(selected, 1):
        try:
            title, text, status = extract(path)
        except (OSError, ValueError, subprocess.TimeoutExpired, ET.ParseError, BadZipFile, KeyError) as err:
            title, text, status = '', '', f'Extraction failed: {err}'
        rel = str(path.relative_to(scope))
        entries.append({'id': str(i), 'source': rel, 'sha256': digest(path)})
        (scratch / 'excerpts' / f'{i}.txt').write_text(text[:24_000], encoding='utf-8')
        lines = [compact(line) for line in text.splitlines() if line.strip()]
        head = ' | '.join(line for line in lines if not line.startswith('arXiv:'))[:520]
        review.append((i, rel, compact(status), compact(title), head))
    tsv(scratch / 'review.tsv', review)
    tsv(scratch / 'assignments.tsv', [('id', 'folder'), *((e['id'], '') for e in entries)])
    data = dict(scope=str(scope), destination=str(destination), folders=folders,
                extensions=sorted(extensions), entries=entries)
    (scratch / 'inventory.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
    print(f'{len(entries)} documents in {scope}; target root: {destination}')
    counts = Counter(p.suffix.lower() for p in selected)
    print('Formats: ' + ', '.join(f'{ext}: {count}' for ext, count in sorted(counts.items())))
    print(f'{sum(row[2] != "OK" for row in review[1:])} flagged for extraction review; see {scratch / "review.tsv"}.')
    ignored = sorted(set(files) - set(selected))
    if ignored:
        print('Not inventoried (check whether in scope):')
        for path in ignored:
            print(repr(str(path.relative_to(scope))))


def read_plan(work):
    data = json.loads((work / 'inventory.json').read_text(encoding='utf-8'))
    scope, root = Path(data['scope']), Path(data['destination'])
    directories = {name: root / name for name in data['folders']}
    with (work / 'assignments.tsv').open(newline='', encoding='utf-8') as stream:
        rows = csv.reader(stream, delimiter='\t')
        require(next(rows, None) == ['id', 'folder'], 'Keep the id and folder columns in assignments.tsv.')
        labels = {}
        for row in rows:
            require(len(row) == 2 and row[1] in directories, f'Invalid or blank assignment: {row!r}')
            require(row[0] not in labels, f'Duplicate ID {row[0]}')
            labels[row[0]] = row[1]
    require(labels.keys() == {entry['id'] for entry in data['entries']}, 'Assignments must cover exactly the inventory IDs.')
    plan = []
    for entry in data['entries']:
        src = scope / entry['source']
        dst = directories[labels[entry['id']]] / src.name
        plan.append((src, dst, entry['sha256']))
    require(len(plan) == len({dst for _, dst, _ in plan}), 'Filename collision in a subject folder; do not overwrite or rename.')
    for directory in directories.values():
        require(directory.resolve() == directory and (not directory.exists() or directory.is_dir()), f'Unsafe folder: {directory}')
        require(not directory.is_symlink(), f'Subject folder is a symlink: {directory}')
    return data, scope, directories, plan


def check_layout(scope, directories, extensions, expected):
    found = {p for p in inventory_paths(scope)
             if p.suffix.lower() in extensions or any(p.is_relative_to(d) for d in directories.values())}
    require(found == expected,
            f'Missing: {sorted(map(str, expected - found))}; unexpected: {sorted(map(str, found - expected))}')


def check_hash(path, sha):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path, f'Not a regular document path: {path}')
    require(digest(path) == sha, f'Contents changed: {path}')


def verify(scope, directories, extensions, plan):
    require(all(d.is_dir() for d in directories.values()), 'One or more requested directories are missing.')
    check_layout(scope, directories, extensions, {dst for _, dst, _ in plan})
    for _, dst, sha in plan:
        check_hash(dst, sha)


def move(src, dst):
    # Same-filesystem, no overwrite even if a destination appears after preflight.
    os.link(src, dst, follow_symlinks=False)
    try:
        src.unlink()
    except OSError:
        dst.unlink()
        raise


def apply_or_verify(args):
    work = Path(args.work).resolve(strict=True)
    data, scope, directories, plan = read_plan(work)
    extensions = set(data['extensions'])
    if args.action == 'verify':
        verify(scope, directories, extensions, plan)
    else:
        check_layout(scope, directories, extensions, {src for src, _, _ in plan})
        for src, dst, sha in plan:
            check_hash(src, sha)
            require(src == dst or not os.path.lexists(dst), f'Destination already occupied: {dst}')
        if args.commit:
            for path in directories.values():
                path.mkdir(exist_ok=True, parents=True)
            for src, dst, _ in plan:
                require(src.stat().st_dev == dst.parent.stat().st_dev, f'Cross-filesystem move not supported: {src} → {dst}')
            completed = []
            with (work / 'moves.tsv').open('x', newline='', encoding='utf-8') as stream:
                log = csv.writer(stream, delimiter='\t', lineterminator='\n')
                log.writerow(('from', 'to'))
                try:
                    for src, dst, _ in plan:
                        if src != dst:
                            move(src, dst)
                            completed.append((src, dst))
                            log.writerow((src, dst))
                            stream.flush()
                    verify(scope, directories, extensions, plan)
                except (OSError, ValueError, KeyboardInterrupt):
                    for src, dst in reversed(completed):
                        try:
                            move(dst, src)
                        except OSError as err:
                            print(f'Could not roll back {dst} → {src}: {err}', file=sys.stderr)
                    raise
        else:
            preview = work / 'preview.tsv'
            tsv(preview, [('from', 'to'), *((src, dst) for src, dst, _ in plan)], mode='w')
            print(f'Preflight only; reviewed paths are in {preview}. No documents moved.')
    for path in directories.values():
        print(f'{path}: {sum(dst.parent == path for _, dst, _ in plan)}')
    if args.action == 'verify' or args.commit:
        print(f'Verified {len(plan)} documents: exact paths, no extra documents in scope, unchanged SHA-256.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    scan = sub.add_parser('inventory')
    scan.add_argument('--scope', required=True)
    scan.add_argument('--destination', required=True)
    scan.add_argument('--folders', nargs='+', required=True)
    scan.add_argument('--extensions', nargs='+', default=['pdf', 'docx', 'pptx'])
    apply = sub.add_parser('apply')
    apply.add_argument('--commit', action='store_true')
    for subparser in (scan, apply, sub.add_parser('verify')):
        subparser.add_argument('--work', required=True)
    args = parser.parse_args()
    try:
        (inventory if args.action == 'inventory' else apply_or_verify)(args)
    except (OSError, ValueError) as err:
        parser.exit(1, f'{err}\n')


if __name__ == '__main__':
    main()
