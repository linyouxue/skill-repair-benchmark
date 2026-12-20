"""Offline PID gain search helpers.

The pattern: the deliverable simulator exposes a pure plant function, the search lives
outside it, and only the winning gains are written to a results file that the simulator
loads at runtime.

This module deliberately contains **no gains and no plant**: supply your own ``plant``
and ``score`` callables.

    def plant(gains: dict, cfg: dict) -> dict:
        '''Run one simulation with the given gains overridden; return observations.'''
        ...

    def score(obs: dict) -> dict:
        '''Return metric values, e.g. {'rise': 8.0, 'overshoot': 0.0, 'sse': 0.01}.'''
        ...

    best = search(plant, score, base_cfg, space, key=integer_violations,
                  constraints={'rise': (0, 10), 'overshoot': (0, 5)})
"""

import copy
import itertools


def grid(space):
    """Expand a dict of lists into a list of dicts (Cartesian product).

    ``grid({'kp': [0.2, 0.5], 'ki': [0.0]})`` -> ``[{'kp': 0.2, 'ki': 0.0}, ...]``
    """
    keys = list(space)
    return [dict(zip(keys, combo)) for combo in itertools.product(*(space[k] for k in keys))]


def _fraction_of_range(value, bounds):
    """Penalty when a gain sits on a search bound (usually a mis-specified search)."""
    lo, hi = bounds
    if hi == lo:
        return 0.0
    return 0.0 if value in (lo, hi) else 1.0


def integer_violations(observed, constraints, upper_is_bad=True):
    """Count how many constraints a run violates; 0 means "feasible".

    ``constraints`` maps metric name -> (lower, upper); either bound may be ``None``.
    ``upper_is_bad`` says whether exceeding the upper bound counts as a violation, which
    flips for metrics such as a minimum distance where being *below* the bound is bad.
    """
    violations = 0
    for name, (lower, upper) in constraints.items():
        value = observed.get(name)
        if value is None:
            continue
        if upper_is_bad:
            if upper is not None and value > upper:
                violations += 1
            if lower is not None and value < lower:
                violations += 1
        else:
            if lower is not None and value < lower:
                violations += 1
            if upper is not None and value > upper:
                violations += 1
    return violations


def search(plant, score, base_cfg, space, key=None, constraints=None,
           ranges=None, max_runs=None):
    """Try every gain combination, return ``(best_gains, best_metrics, trace)``.

    ``space`` is a dict mapping a dotted config path to a list of candidate values, e.g.
    ``{'pid_speed.kp': [0.5, 1.0, 2.0, 3.0], 'pid_distance.kp': [0.1, 0.2, 0.5]}``; values
    under the same dotted prefix are combined together when several keys share a prefix.

    ``key`` maps the metric dict to a sortable value (lower is better). Default: the sum of
    the metrics, which is only sensible when the metrics are already comparable.
    """
    traces = []
    best = None

    combos = grid(space)
    if max_runs is not None:
        combos = combos[:max_runs]

    for combo in combos:
        cfg = copy.deepcopy(base_cfg)
        for dotted, value in combo.items():
            node = cfg
            parts = dotted.split(".")
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value

        observed = score(plant(cfg))
        violations = integer_violations(observed, constraints) if constraints else 0

        penalty = 0
        if ranges:
            for dotted, value in combo.items():
                root = dotted.rsplit(".", 1)[0] if "." in dotted else dotted
                if root in ranges:
                    penalty += 1 - _fraction_of_range(value, ranges[root])

        record = {"gains": combo, "metrics": observed,
                  "violations": violations, "boundary_penalty": penalty}
        traces.append(record)

        primary = key(observed) if callable(key) else sum(observed.values())
        sort_key = (violations, penalty, primary)
        if best is None or sort_key < best[0]:
            best = (sort_key, record)

    if best is None:
        raise ValueError("empty gain space")
    return best[1]["gains"], best[1]["metrics"], traces


def write_results(path, speed_gains, distance_gains, metric_block=None):
    """Write a results YAML without depending on the gains used here.

    ``speed_gains`` / ``distance_gains`` are dicts with ``kp``/``ki``/``kd`` keys.
    ``metric_block`` (optional) is dumped under a ``metrics`` key for provenance.
    """
    lines = []
    for name, gains in (("pid_speed", speed_gains), ("pid_distance", distance_gains)):
        lines.append(f"{name}:")
        for k in ("kp", "ki", "kd"):
            lines.append(f"  {k}: {float(gains[k])!r}")
    if metric_block:
        lines.append("metrics:")
        for k, v in metric_block.items():
            lines.append(f"  {k}: {float(v)!r}")
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
