# Reserve constraints from data blocks

Use this chapter when the network file carries `reserve_capacity` and/or
`reserve_requirement` and your formulation is an economic dispatch or OPF whose
objective minimizes cost. A cost-minimizing formulation with no reserve
variables will always be feasible without them, so nothing will tell you they
were required — the check has to be deliberate.

## The obligation

Spinning reserve requires that each committed unit keep headroom above its
scheduled output, and that the system hold enough total headroom to cover a
contingency. Three groups of constraints, over reserve variables `r_k`:

| Group | Form | Purpose |
|-------|------|---------|
| Availability | `0 <= r_k <= r_bar_k` | Unit can physically deliver it |
| Coupling | `Pg_k + r_k <= Pmax_k` | Reserve is headroom above schedule |
| System | `sum_k r_k >= R` | Aggregate obligation met |

The coupling group is the one that changes the answer. Without it, `r_k` floats
freely up to `r_bar_k` and can satisfy `sum r_k >= R` while generators sit at
`Pmax` — the reserve is fictional. With it, cheap units must back off their
schedule to hold reserve, and the load shifts to dearer units, raising cost.

## Branch on the data before building

```python
import numpy as np

def classify_reserve_block(data):
    """Decide whether the reserve obligation must be modelled.

    Branch A: field absent      -> record the omission, build no reserve vars.
    Branch B: partial block     -> stop; do not guess the missing half.
    Branch C: full block        -> model all three constraint groups.
    """
    has_cap = 'reserve_capacity' in data
    has_req = 'reserve_requirement' in data

    if not has_cap and not has_req:
        print("[reserve] absent from data -> pure dispatch formulation")
        return 'absent', None, None
    if has_cap != has_req:
        missing = 'reserve_requirement' if has_cap else 'reserve_capacity'
        raise ValueError(
            f"reserve block is partial: {missing} missing. Decide explicitly "
            f"whether to model reserves and state it in the assumptions."
        )
    return ('full',
            np.array(data['reserve_capacity'], dtype=float),
            float(data['reserve_requirement']))
```

Branch A is legal but must be justified in the deliverable, not applied
silently. Branch B has no safe default — a capacity vector with no requirement
could mean "requirement is elsewhere" or "this case has no reserve scope", and
the two give different optima.

## Build the three groups

With `r = ca.MX.sym("r", n_gen)` declared and stacked into `x`, write the
coupling and system rows directly over the decision vector:

```python
g_expr, lbg, ubg = [], [], []

# Coupling: Pg_k + r_k - Pmax_k <= 0
for k in range(n_gen):
    g_expr.append(Pg[k] + r[k])
    lbg.append(-ca.inf)
    ubg.append(Pmax[k])

# System obligation: -sum(r) <= -R
g_expr.append(-ca.sum1(r))
lbg.append(-ca.inf)
ubg.append(-R)

# Availability is a plain variable bound on r
lbx_r = np.zeros(n_gen)
ubx_r = r_bar
```

Stack `lbx_r`/`ubx_r` into `lbx`/`ubx` at the position where `r` sits in `x`.
If they are not stacked, the availability group silently vanishes and the
solver may over-provision reserve on units that cannot deliver it.

## Verification

A constraint that never changed the answer is a constraint that was not
actually coded. Solve twice — once with the reserve block, once with it
removed — and compare:

```python
if R > 0:
    if cost_R < cost_0 - 1e-4:
        raise AssertionError(
            "reserve-constrained cost is below the relaxed cost; "
            "the reserve constraints are not active in the model"
        )
    if abs(cost_R - cost_0) < 1e-9:
        # Not necessarily wrong: the obligation may be non-binding.
        # Confirm that by checking the relaxed optimum's own headroom.
        headroom_0 = float((Pmax - Pg_0).sum())
        if headroom_0 >= R:
            print("[reserve] obligation non-binding at the relaxed optimum")
        else:
            raise AssertionError(
                "reserve obligation is binding but cost did not move; "
                "re-check the coupling constraint Pg_k + r_k <= Pmax_k"
            )
```

On failure the corrective order is: (1) confirm `r` is in the decision vector
and its bounds are stacked; (2) confirm the coupling row is `Pg_k + r_k` and
not `r_k` alone; (3) confirm the system row is negative-sum with `ubg = -R`;
then re-solve. Never report results from the relaxed formulation as if it were
the constrained one.
