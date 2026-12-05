# Segment normalization (merge/clamp/recompute duration)

Read this when you need to combine removal segments from multiple sources (e.g., opening + pauses) and then invert them into keep ranges for trimming/concatenation.

## Goal

Produce a removal list that is:

- numeric `start`/`end` in seconds
- clamped to the valid timeline `[0, total_duration]` (when total duration is known)
- sorted by `(start, end)`
- merged so it is non-overlapping (and optionally merges touching segments)
- has `duration == end - start` for every segment

If you skip normalization, downstream “invert intervals” logic can generate zero/negative keep windows, jump forward unexpectedly due to overlaps, or emit invalid ffmpeg trim ranges.

## Procedure (with branch)

```python
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional


@dataclass
class Segment:
    start: float
    end: float


def normalize(
    segments: Iterable[Segment],
    *,
    total_duration: Optional[float],
    epsilon: float = 1e-6,
) -> List[Segment]:
    cleaned: List[Segment] = []

    for s in segments:
        start, end = float(s.start), float(s.end)

        # Branch A: clamp when total duration is known.
        if total_duration is not None:
            start = max(0.0, min(start, total_duration))
            end = max(0.0, min(end, total_duration))

        if start < end:
            cleaned.append(Segment(start, end))

    cleaned.sort(key=lambda x: (x.start, x.end))

    merged: List[Segment] = []
    for s in cleaned:
        if not merged:
            merged.append(s)
            continue

        cur = merged[-1]
        # Branch B: merge overlaps; also merge touching when gap <= epsilon.
        if s.start <= cur.end + epsilon:
            cur.end = max(cur.end, s.end)
        else:
            merged.append(s)

    return merged


def invert_to_keep(remove: List[Segment], *, total_duration: float) -> List[Segment]:
    keep: List[Segment] = []
    t = 0.0
    for s in remove:
        if t < s.start:
            keep.append(Segment(t, s.start))
        t = max(t, s.end)  # never move backwards
    if t < total_duration:
        keep.append(Segment(t, total_duration))
    return [k for k in keep if k.start < k.end]


# --- Example wiring ---
raw = [Segment(0, 10), Segment(9, 12), Segment(15, 15.0), Segment(-5, 2)]
remove = normalize(raw, total_duration=20.0, epsilon=1e-3)
keep = invert_to_keep(remove, total_duration=20.0)
print("remove:", remove)
print("keep:", keep)
```

## Verification (and corrective action)

After normalization, verify all are true:

1) `all(seg.start < seg.end for seg in remove)`
2) segments are sorted: `remove[i].start <= remove[i+1].start`
3) segments are non-overlapping/touching only by your rule:
   `remove[i+1].start > remove[i].end + epsilon` for all `i`
4) clamped: `0 <= seg.start <= total_duration` and `0 <= seg.end <= total_duration` when duration is known

If any check fails:

- **Failing (1):** drop or fix the segment; then rerun normalization.
- **Failing (2) or (3):** rerun normalization with the intended `epsilon` (you likely skipped sort/merge or used inconsistent units).
- **Failing (4):** ensure you pass the same `total_duration` used by your trimming tool, then rerun normalization.
