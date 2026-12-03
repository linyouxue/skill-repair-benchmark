#!/usr/bin/env python3
"""Bounded, read-only artifact search for product JSON exports."""
import argparse
import json
import re
from datetime import datetime
from pathlib import Path


def turns(entry):
    for wrapper in [entry.get('Message', {}), *(entry.get('ThreadReplies') or [])]:
        yield wrapper.get('User', wrapper)


def channel(entry):
    return entry.get('Channel', {})


def channel_key(entry):
    return channel(entry).get('channelID') or channel(entry).get('name')


def origin(entry):
    msg = next(turns(entry))
    mid = msg.get('utterranceID') or entry.get('id', '')
    return re.match(r'^(\d{8})-(\d+)-', mid), msg.get('timestamp')


def nearby(a, b):
    try:
        return abs((datetime.fromisoformat(a) - datetime.fromisoformat(b)).total_seconds()) <= 45 * 60
    except (ValueError, TypeError):
        return True


def context(entries, i, window=32):
    """Include nearby rows and stitch numbered turns around a hit; verify relevance manually."""
    seq, ts = origin(entries[i])
    if not seq:
        return range(max(0, i - 2), min(len(entries), i + 3))
    selected = {i}
    for direction in (-1, 1):
        prev = int(seq[2])
        stop = max(-1, i - window - 1) if direction == -1 else min(len(entries), i + window + 1)
        for j in range(i + direction, stop, direction):
            if channel_key(entries[j]) != channel_key(entries[i]):
                continue
            other, other_ts = origin(entries[j])
            if not other or other[1] != seq[1] or not nearby(ts, other_ts):
                continue
            n = int(other[2])
            if (n - prev) * direction <= 0:
                break  # likely a new conversation with a reused prefix
            if abs(n - prev) > 3:
                continue  # possible interleaved announcement
            selected.add(j)
            prev = n
    return sorted(selected)


def excerpt(text, pattern, width):
    text = ' '.join(text.split())
    if len(text) <= width:
        return text
    match = pattern.search(text)
    start = max(0, match.start() - width // 3) if match else 0
    return ('…' if start else '') + text[start:start + width] + ('…' if start + width < len(text) else '')


def scan(data, sections, pattern, channels, expand, width):
    for section in sections:
        records = data.get(section, [])
        if section == 'slack':
            matches = set()
            for i, entry in enumerate(records):
                if not channels.search(channel(entry).get('name', '')):
                    continue
                if pattern.search(str(entry.get('id', ''))) or any(
                    pattern.search(' '.join(str(m.get(k, '')) for k in ('utterranceID', 'userId', 'text')))
                    for m in turns(entry)
                ):
                    matches.update(context(records, i) if expand else [i])
            for i in sorted(matches):
                entry = records[i]
                ch = channel(entry).get('name', '')
                if channels.search(ch):
                    for m in turns(entry):
                        yield '\t'.join((ch, m.get('utterranceID') or entry.get('id', ''),
                                         m.get('timestamp', ''), m.get('userId', ''),
                                         excerpt(m.get('text', ''), pattern, width)))
        else:
            for record in records:
                fields = ('id', 'type', 'document_type', 'title', 'date', 'author', 'authors',
                          'reviewers', 'key_reviewers', 'approvers', 'requested_reviewers',
                          'participants', 'document_link', 'link')
                header = ' '.join(f'{k}={record[k]}' for k in fields if k in record)
                body = '\n'.join(str(v) for k, v in record.items() if k not in fields)
                if pattern.search(header) or pattern.search(body):
                    yield f'{section}\t{header}\t{excerpt(body, pattern, width)}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', type=Path, nargs='+', help='Product JSON file(s)')
    parser.add_argument('-p', '--pattern', required=True, help='Case-insensitive regex')
    parser.add_argument('--sections', default='slack,documents,meeting_transcripts,meeting_chats,urls,prs')
    parser.add_argument('--channel', default='.', help='Case-insensitive Slack channel regex')
    parser.add_argument('--context', action='store_true', help='Recover adjacent Slack turns, not just matches')
    parser.add_argument('--limit', type=int, default=40)
    parser.add_argument('--width', type=int, default=300, help='Maximum text excerpt length per result')
    args = parser.parse_args()
    if args.limit < 1 or args.width < 1:
        parser.error('--limit and --width must be positive')
    pattern, channels = re.compile(args.pattern, re.I), re.compile(args.channel, re.I)
    count = 0
    for path in args.files:
        data = json.loads(path.read_text(encoding='utf-8'))
        for row in scan(data, args.sections.split(','), pattern, channels, args.context, args.width):
            if count >= args.limit:
                print('[Output truncated: narrow the search or raise --limit.]')
                return
            print(f'{path.stem}\t{row}')
            count += 1


if __name__ == '__main__':
    main()
