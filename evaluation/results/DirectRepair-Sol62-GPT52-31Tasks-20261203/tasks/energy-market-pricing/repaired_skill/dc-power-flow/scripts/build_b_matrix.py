#!/usr/bin/env python3
"""Build consistent, lossless DC branch-flow and nodal-export operators."""

import math


MODELS = ('reactance-only', 'matpower')


def branch_parameters(branch, model='reactance-only'):
    """Return (series coefficient in p.u./rad, phase shift in radians)."""
    if model not in MODELS:
        raise ValueError(f'Unknown DC model: {model}')
    if branch[10] <= 0:
        return 0.0, 0.0
    tap = (branch[8] or 1.0) if model == 'matpower' else 1.0
    x = branch[3]
    if not math.isfinite(x) or x == 0 or not math.isfinite(tap) or tap <= 0:
        raise ValueError(f'Invalid in-service reactance or tap on {branch[:2]}')
    shift = math.radians(branch[9]) if model == 'matpower' else 0.0
    if not math.isfinite(shift):
        raise ValueError(f'Invalid phase shift on {branch[:2]}')
    return 1.0 / (x * tap), shift


def build_dc_matrices(branches, buses, model='reactance-only'):
    """Return sparse (A, H), offset, and bus index; F_pu = H @ theta + offset.

    Nodal export is A.T @ F_pu. A has one row per original branch (including
    offline rows); H and offset give zero flow on offline rows.
    """
    import numpy as np
    from scipy.sparse import csr_matrix, diags

    index = {int(bus[0]): i for i, bus in enumerate(buses)}
    if len(index) != len(buses):
        raise ValueError('Duplicate bus IDs')
    endpoints = np.array([(index[int(br[0])], index[int(br[1])])
                          for br in branches], dtype=int).reshape(-1, 2)
    rows = np.repeat(np.arange(len(branches)), 2)
    A = csr_matrix((np.tile([1., -1.], len(branches)), (rows, endpoints.ravel())),
                   shape=(len(branches), len(buses)))
    params = np.array([branch_parameters(br, model) for br in branches]).reshape(-1, 2)
    b, shift = params.T
    H = (diags(b) @ A).tocsr() if len(branches) else A.copy()
    return A, H, -b * shift, index


def build_susceptance_matrix(branches, buses, model='reactance-only'):
    """Compatibility helper returning dense Bbus, branch coefficients, and index.

    If phase shifts are modeled, Bbus @ theta alone omits their affine term.
    Prefer build_dc_matrices for large grids and for optimization.
    """
    A, H, _, index = build_dc_matrices(branches, buses, model)
    b = [branch_parameters(br, model)[0] for br in branches]
    return (A.T @ H).toarray(), b, index


def calculate_line_flows(branches, branch_susceptances, theta, baseMVA,
                         bus_num_to_idx, model='reactance-only'):
    """Compute signed MW and rating utilization from original branch rows."""
    line_flows = []
    for i, br in enumerate(branches):
        f, t = (bus_num_to_idx[int(n)] for n in br[:2])
        _, shift = branch_parameters(br, model)
        flow = float(branch_susceptances[i] * (theta[f] - theta[t] - shift) * baseMVA)
        rate = float(br[5])
        line_flows.append({'from': int(br[0]), 'to': int(br[1]), 'flow_MW': flow,
                           'limit_MW': rate,
                           'loading_pct': 100 * abs(flow) / rate if rate > 0 else 0.0})
    return line_flows


if __name__ == '__main__':
    import argparse
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('network')
    cli.add_argument('--model', choices=MODELS, default='reactance-only')
    args = cli.parse_args()
    with open(args.network) as file:
        data = json.load(file)
    A, H, offset, _ = build_dc_matrices(data['branch'], data['bus'], args.model)
    B = A.T @ H
    print(f'Bbus: {B.shape}, {B.nnz} stored entries; {(offset != 0).sum()} phase offsets')
    print(f'Max |Bbus @ 1|: {abs(B.sum(axis=1)).max():.3g}')
