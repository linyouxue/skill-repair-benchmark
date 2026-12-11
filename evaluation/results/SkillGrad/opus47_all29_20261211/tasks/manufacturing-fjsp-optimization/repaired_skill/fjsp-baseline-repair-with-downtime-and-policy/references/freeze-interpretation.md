# Interpreting `freeze_until` and `lock_fields` safely

The policy's freeze horizon is a hint about what the planner has *already committed*. It is not a license to pin values that violate hard constraints, nor to pin values that are feasible in isolation but transitively block a downstream chain through the downtime cascade. When a candidate frozen op's pin is unsafe — either because its own `(machine, start, end)` tuple fails a hard constraint, or because pinning it removes the slack a heavy dependent needs — defer it into the repair search.

This chapter covers three interpretation branches and a verification step. Read it when at least one candidate frozen op is infeasible on its baseline tuple, when a candidate is borderline / downtime-shadowed, or when `lock_fields` is richer than `[start]`.

## Trigger

Enter this chapter when, during policy classification, the strict freeze predicate from SKILL.md rejects a candidate op (either because it is borderline / downtime-shadowed, or because its tuple fails local feasibility), OR when `lock_fields` contains `machine` or `end` (not only `start`) and you need to decide what a partial lock means.

## Branched algorithm

```python
def classify_freeze_candidates(baseline_ops, freeze_until, lock_fields,
                               downtime, precedence, horizon, job_chain):
    """Return (frozen, deferred). Frozen ops are safe to pin; deferred ops
    enter the repair search even though their baseline start < freeze_until.
    """
    frozen, deferred = [], []
    timeline = {}  # machine -> list of committed intervals, in commit order

    for op in precedence_aware_iter(baseline_ops):
        if op["start"] >= freeze_until:
            continue

        m, s, e = op["machine"], op["start"], op["end"]
        dt_ok   = not any(_overlaps(s, e, a, b) for a, b in downtime.get(m, []))
        mach_ok = not any(_overlaps(s, e, a, b) for a, b in timeline.get(m, []))
        prec_ok = _precedence_ok(op, frozen, precedence)
        local_ok = dt_ok and mach_ok and prec_ok

        # Borderline / downtime-shadowed test (new, distinct from local_ok).
        borderline = (s == freeze_until - 1) and not (e <= freeze_until)
        shadowed = _machine_has_downtime_in(m, downtime, horizon) \
            or _any_downstream_on_downtime_machine(op, job_chain, downtime)

        if local_ok and not borderline and not shadowed:
            # Branch A: full pin per lock_fields
            frozen.append(_apply_lock(op, lock_fields))
            timeline.setdefault(m, []).append((s, e))
            continue

        if local_ok and (borderline or shadowed):
            # Branch C': defer the borderline / shadowed op even though its
            # own tuple is feasible — pinning it would transitively block
            # a heavier dependent through the downtime cascade.
            deferred.append(op)
            continue

        # Branch B: tuple itself infeasible — choose a safe weakening.
        if "machine" in lock_fields and not dt_ok:
            deferred.append(op)
        elif lock_fields == ["start"] and not dt_ok:
            deferred.append(op)
        else:
            # Branch C: partial-lock salvage. Keep `start >= freeze_until`,
            # drop the machine/end pin, let the search re-pick.
            op_weak = dict(op)
            op_weak["min_start"] = max(freeze_until, op["start"])
            op_weak.pop("machine", None)
            op_weak.pop("end", None)
            deferred.append(op_weak)

    return frozen, deferred


def _overlaps(s, e, a, b):
    return s < b and a < e
```

## Worked micro-examples

**Example 1 — direct infeasibility.** Baseline: J2 op0 at `[5, 9]` on m1. Downtime: m1 unavailable on `[5, 20]`. Policy: `freeze_until=6`, `lock_fields=[machine, start, end]`.

- `op["start"] = 5 < 6`: candidate for freezing.
- `dt_ok` test: `[5, 9]` overlaps m1 downtime `[5, 20]`. `dt_ok = False`, so `local_ok = False`.
- Branch B: machine is in `lock_fields` and the baseline slot overlaps downtime. Defer entirely.

**Example 2 — borderline / downtime-shadowed.** Baseline: op X at `[5, 12)` on m0 and op Y at `[5, 11)` on m2. Policy: `freeze_until=6`. Downtime window on m1 ends at t=20, and the heavy job's chain routes through m1 after op X/Y complete.

- Both ops have `op["start"] = 5 == freeze_until - 1` → `borderline = True`.
- Their dependents land on m1, which has downtime in the horizon → `shadowed = True`.
- Local tuple feasibility passes, but Branch C' fires: defer both ops so the search can shift them and let the heavy chain overlap with lighter work.
- If instead they had been pinned, the dependents would wait until t=20, cascading makespan ≥ baseline and failing the "less makespan" objective.

## Verification step (and corrective action)

After classification, before running the main pipeline:

```python
# 1) Every frozen op's pinned tuple must be feasible against downtime,
#    the committed timeline of earlier frozen ops, and precedence.
for op in frozen:
    m, s, e = op["machine"], op["start"], op["end"]
    assert not any(_overlaps(s, e, a, b) for a, b in downtime.get(m, []))

# 2) No frozen op should sit on a machine not in its allowed set.
for op in frozen:
    assert op["machine"] in allowed[(op["job"], op["op"])]

# 3) No frozen op is borderline (start == freeze_until - 1 and end >
#    freeze_until) or downtime-shadowed. If this fires, move to deferred.
for op in frozen:
    s, e, m = op["start"], op["end"], op["machine"]
    borderline = (s == freeze_until - 1) and (e > freeze_until)
    shadowed = _machine_has_downtime_in(m, downtime, horizon)
    assert not (borderline or shadowed)
```

**If any assertion fires:** the classification has a bug — do not proceed to the main repair. Re-examine which branch the offending op took:

- Assertion 1 failure → a Branch-A commit was wrong; move the op to `deferred` via Branch B and re-run classification.
- Assertion 2 failure → treat the op the same as "invalid baseline machine" (see SKILL.md §"Handle an invalid baseline machine") and defer.
- Assertion 3 failure → a borderline / shadowed op was mis-routed to Branch A; move it to `deferred` via Branch C' and re-run classification.

After the main pipeline runs, the pre-emission objective gate in SKILL.md owns the retry loop (defer borderline → already-completed only → empty frozen → sweep THRESH → swap invalidity default). This chapter's job ends at classification; the gate drives further shrinkage mechanically.
