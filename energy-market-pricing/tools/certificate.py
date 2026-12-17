"""Sufficient uniqueness test for the sum of topology prices in all three periods."""

from fractions import Fraction
import numpy as np
from scipy.sparse import coo_matrix, block_diag, vstack
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu
from joint import EMERGENCY
from uniqueness import PRIME, MARGIN, modular_pivots


def field(x):
    q = Fraction(str(x))
    return q.numerator * pow(q.denominator, -1, PRIME) % PRIME


def chunks(links):
    first = 0
    for t, linked in enumerate([*links, False]):
        if not linked:
            yield range(first, t + 1)
            first = t + 1


def certify(j, r, rates):
    m = j.m
    n, g, k = j.n, j.ng, j.k
    gen = r.x.reshape(3, -1)[:, :g]
    slack = np.minimum(m.reserve, m.pmax - gen).sum(axis=1) - m.requirement
    assert min(slack) > MARGIN
    states = [None, *j.sec.outages]
    ns = len(states)
    size = 3 * ns * n
    anchor = []

    def relation(terms):
        # Unknowns are raw cost derivatives (no division by interval length).
        row = {}
        for t, bus, coeff in terms:
            for s in range(ns):
                col = (t * ns + s) * n + int(bus)
                row[col] = row.get(col, Fraction(0)) + coeff
        if any(row.values()):
            anchor.append(row)

    # A connected component of generators linked by tight ramps may move as
    # one unless any member has hit its box limit. Ramp multipliers cancel.
    free = np.minimum(gen - m.pmin, m.pmax - gen) > MARGIN
    delta = np.diff(gen, axis=0)
    tight_ramps = np.minimum(j.up - delta, j.down + delta) <= MARGIN
    for i, b in enumerate(m.gen_bus):
        for ts in chunks(tight_ramps[:, i]):
            if all(free[t, i] for t in ts):
                relation([(t, b, 1) for t in ts])
    gen_anchors = len(anchor)
    # Interior state of charge ties the energy multipliers on adjacent
    # periods. Each pair of free controls gives one homogeneous price relation.
    controls = r.x.reshape(3, -1)[:, -2 * k :].reshape(3, 2, k)
    soc = np.stack([j.initial + a @ r.x for a in j.accum])
    links = np.minimum(soc[:-1], j.capacity - soc[:-1]) > MARGIN
    for i, b in enumerate(j.bat):
        for ts in chunks(links[:, i]):
            terms = []
            for t in ts:
                for mode in range(2):
                    if MARGIN < controls[t, mode, i] < j.power[i] - MARGIN:
                        mult = (
                            1 / Fraction(str(j.eff[i]))
                            if mode == 0
                            else Fraction(str(j.dis_eff[i]))
                        )
                        terms.append((t, b, mult / Fraction(str(j.d[t]))))
            if terms:
                t0, b0, a0 = terms[0]
                for term in terms[1:]:
                    relation([(t0, b0, -a0), term])
    storage_anchors = len(anchor) - gen_anchors
    rows = []
    blocks = []
    active = []
    weights = [field(1 / Fraction(str(x))) for x in m.x]
    for t in range(3):
        counts = []
        for s, out in enumerate(states):
            keep = np.ones(len(rates), bool)
            if out is not None:
                keep[out] = False
            tight = keep & (rates * (1 if s == 0 else EMERGENCY) - abs(r.flows[t, s]) <= MARGIN)
            counts.append(int(tight.sum()))
            edges = m.ends[tight]
            graph = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n))
            groups, labels = connected_components(graph, directed=False)
            combine = coo_matrix((np.ones(n), (labels, np.arange(n))), shape=(groups, n)).tocsr()
            blocks.append((combine @ (m.inc[keep].T @ m.flow[keep]))[:-1])
            # Sum angle stationarity over each component of binding lines,
            # eliminating thermal multipliers. One equation is redundant.
            local = [{} for _ in range(groups - 1)]
            start = (t * ns + s) * n
            for e in np.flatnonzero(keep):
                u, v = m.ends[e]
                a, b = labels[u], labels[v]
                if a == b:
                    continue
                for node, sgn in ((u, 1), (v, -1)):
                    col = start + int(node)
                    for comp, val in ((a, sgn * weights[e]), (b, -sgn * weights[e])):
                        if comp < groups - 1:
                            local[comp][col] = local[comp].get(col, 0) + val
            rows.extend(local)
            # Fix the split of the common price constant among topologies.
            if s:
                anchor.append({start: 1})
        active.append(counts)
    assert len(rows) + len(anchor) == size, (
        len(rows) + len(anchor) - size,
        gen_anchors,
        storage_anchors,
        active,
    )
    triples = [(i, col, float(a)) for i, row in enumerate(anchor) for col, a in row.items() if a]
    ii, jj, v = zip(*triples)
    tail = coo_matrix((v, (ii, jj)), shape=(len(anchor), size))
    lu = splu(vstack([block_diag(blocks), tail], format="csc"))
    rows.extend({col: field(a) for col, a in row.items()} for row in anchor)
    product = modular_pivots(rows, np.argsort(lu.perm_r), np.argsort(lu.perm_c))
    assert product
    return dict(
        rank=size,
        prime=PRIME,
        pivot_product_mod_prime=product,
        price_count=3 * n,
        scored_prices=n,
        active_lines_by_period_and_state=active,
        binding_ramps=int(tight_ramps.sum()),
        generator_relations=gen_anchors,
        storage_relations=storage_anchors,
        reserve_slack_mw=slack.tolist(),
        storage_charge_mw=controls[:, 0].sum(axis=1).tolist(),
        storage_discharge_mw=controls[:, 1].sum(axis=1).tolist(),
        simultaneous_charge_discharge_mw=float(np.max(np.minimum(controls[:, 0], controls[:, 1]))),
    )
