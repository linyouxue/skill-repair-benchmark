"""Control-system performance metrics for simulation traces.

Every function takes plain lists (times, values) so nothing here depends on pandas or numpy.
Metric definitions are conventional; the important part is *which window* you evaluate them
over - see the ``window`` helpers and the SKILL.md rule zero.
"""


def _pairs(predicate=None, times=None, values=None):
    if times is None or values is None:
        raise ValueError("times and values are required")
    for t, v in zip(times, values):
        if v is None:
            continue
        if predicate is not None and not predicate(t):
            continue
        yield t, v


def window(times, values, start=None, end=None):
    """Return the (times, values) inside [start, end], dropping missing values."""
    predicate = lambda t: (start is None or t >= start) and (end is None or t <= end)  # noqa: E731
    kept = list(_pairs(predicate, times, values))
    return [t for t, _ in kept], [v for _, v in kept]


def rise_time(times, values, target):
    """Time from 10% to 90% of ``target``; None if either crossing is absent."""
    t10 = t90 = None
    for t, v in _pairs(None, times, values):
        if t10 is None and v >= 0.1 * target:
            t10 = t
        if t90 is None and v >= 0.9 * target:
            t90 = t
            break
    if t10 is not None and t90 is not None:
        return t90 - t10
    return None


def overshoot_percent(values, target):
    """How far the maximum exceeds ``target``, as a percentage of target."""
    present = [v for v in values if v is not None]
    if not present:
        return None
    max_val = max(present)
    if max_val <= target:
        return 0.0
    return ((max_val - target) / target) * 100.0


def steady_state_error(values, target, final_fraction=0.1):
    """Absolute difference between target and the mean of the final portion of data."""
    present = [v for v in values if v is not None]
    if not present:
        return None
    n = len(present)
    start = max(0, int(n * (1 - final_fraction)))
    tail = present[start:] or present
    return abs(target - sum(tail) / len(tail))


def ss_error_in_window(times, values, target, start, end):
    """Absolute mean tracking error inside an explicit time window."""
    _, kept = window(times, values, start, end)
    if not kept:
        return None
    return abs(target - sum(kept) / len(kept))


def settling_time(times, values, target, tolerance=0.02, min_band=1e-9):
    """Latest time the signal re-enters the tolerance band and then stays inside it."""
    band = max(abs(target) * tolerance, min_band)
    lower, upper = target - band, target + band
    settled_at = None
    for t, v in _pairs(None, times, values):
        if v < lower or v > upper:
            settled_at = None
        elif settled_at is None:
            settled_at = t
    return settled_at


def minimum_gap(rows, key="distance"):
    """Smallest non-missing value of ``key`` across result rows."""
    gaps = [r[key] for r in rows if r.get(key) is not None]
    return min(gaps) if gaps else None


def minimum_ttc(rows, key="ttc"):
    """Smallest non-missing TTC across result rows (positive values only)."""
    values = [r[key] for r in rows if r.get(key) is not None and r[key] > 0]
    return min(values) if values else None


def mode_counts(rows, key="mode"):
    """How many steps each mode occupied."""
    counts = {}
    for r in rows:
        counts[r.get(key)] = counts.get(r.get(key), 0) + 1
    return counts


def score_key(metrics, targets):
    """(violations, normalised_penalty) - lower is better.

    ``targets`` maps metric name -> ``(direction, limit)`` where direction is
    ``'max'`` (value must stay below the limit) or ``'min'`` (value must stay above it).
    Missing metrics count as a violation so an undefined run never wins.
    """
    violations = 0
    penalty = 0.0
    for name, (direction, limit) in targets.items():
        value = metrics.get(name)
        if value is None:
            violations += 1
            continue
        err = (value - limit) if direction == "max" else (limit - value)
        if err > 0:
            violations += 1
            penalty += err / max(abs(limit), 1e-9)
    return violations, penalty
