"""Exact bounds, joint route search and load feasibility for peak pickup instances."""

import numpy as np
from numba import njit


@njit(cache=True)
def support_bounds(cycle, n, cap):
    """Disjoint capacity-feasible upper bound and unrestricted lower bound for each service set."""
    size = len(cycle)
    count = np.zeros(size, np.int8)
    dis = np.full(size, np.inf)
    uncon = np.full(size, np.inf)
    first = np.zeros(size, np.int32)
    # An empty service set still needs a physical visit.
    legal = cycle.copy()
    legal[0] = np.min(cycle[1 << np.arange(n)])
    for mask in range(1, size):
        count[mask] = count[mask >> 1] + (mask & 1)
        if count[mask] > 2 * cap:
            continue
        a = mask
        while a:
            b = mask ^ a
            if a >= b:
                dist = legal[a] + legal[b]
                if dist < uncon[mask]:
                    uncon[mask] = dist
                if count[a] <= cap and count[b] <= cap and dist < dis[mask]:
                    dis[mask] = dist
                    first[mask] = a
            a = (a - 1) & mask
    dis[0] = uncon[0] = 2 * legal[0]
    return count, dis, uncon, first


@njit(cache=True)
def shared_bound(mask, cycle, n, cut):
    # Shortcut all redundant stops except one shared station. This covers
    # arbitrary cross-truck transfers and duplicate pickups in the original.
    best = np.inf
    for i in range(n):
        bit = 1 << i
        if 2 * cycle[bit] > cut:
            continue
        rest = mask & ~bit
        a = rest
        while True:
            b = rest ^ a
            if a >= b:
                v = cycle[a | bit] + cycle[b | bit]
                if v < best:
                    best = v
            if not a:
                break
            a = (a - 1) & rest
    return best


@njit(cache=True)
def route_flow(routes, lens, support, cap):
    """Find truck loads by sending one integral lot from each served station to a depot return."""
    n = routes.shape[1]
    sink = n
    src = n + 1
    residual = np.zeros((n + 2, n + 2), np.int16)
    sent = np.zeros((n + 2, n + 2), np.int16)
    need = 0
    for i in range(n):
        if support >> i & 1:
            residual[src, i] = 1
            need += 1
    for v in range(2):
        for k in range(lens[v]):
            a = routes[v, k]
            b = routes[v, k + 1] if k + 1 < lens[v] else sink
            residual[a, b] += cap
    queue = np.empty(n + 2, np.int32)
    parent = np.empty(n + 2, np.int32)
    for unit in range(need):
        parent.fill(-1)
        parent[src] = src
        queue[0] = src
        end = 1
        pos = 0
        while pos < end and parent[sink] < 0:
            a = queue[pos]
            pos += 1
            for b in range(n + 2):
                if residual[a, b] > 0 and parent[b] < 0:
                    parent[b] = a
                    queue[end] = b
                    end += 1
        if parent[sink] < 0:
            return False, np.zeros_like(routes)
        b = sink
        while b != src:
            a = parent[b]
            residual[a, b] -= 1
            residual[b, a] += 1
            sent[a, b] += 1
            sent[b, a] -= 1
            b = a
    delta = np.zeros_like(routes)
    for v in range(2):
        prev = 0
        for k in range(lens[v]):
            a = routes[v, k]
            b = routes[v, k + 1] if k + 1 < lens[v] else sink
            load = min(cap, max(0, sent[a, b]))
            sent[a, b] -= load
            delta[v, k] = load - prev
            prev = load
    return True, delta


@njit
def order_search(
    v,
    mask,
    pos,
    prev,
    length,
    other,
    support,
    cap,
    dist,
    dp,
    cycle,
    routes,
    lens,
    best,
    answer,
    changes,
    sizes,
):
    n = len(dist) - 1
    if not mask:
        length += dist[prev, n]
        if length + (cycle[other] if v == 0 else 0) >= best[0] - 1e-11:
            return
        lens[v] = pos
        if v == 0:
            order_search(
                1,
                other,
                0,
                n,
                length,
                0,
                support,
                cap,
                dist,
                dp,
                cycle,
                routes,
                lens,
                best,
                answer,
                changes,
                sizes,
            )
        else:
            ok, delta = route_flow(routes, lens, support, cap)
            if ok:
                best[0] = length
                answer[:] = routes
                changes[:] = delta
                sizes[:] = lens
        return
    extra = cycle[other] if v == 0 else 0.0
    for i in range(n):
        if (
            mask >> i & 1
            and length + dist[prev, i] + dp[mask, i] + extra < best[0] - 1e-11
        ):
            routes[v, pos] = i
            order_search(
                v,
                mask ^ (1 << i),
                pos + 1,
                i,
                length + dist[prev, i],
                other,
                support,
                cap,
                dist,
                dp,
                cycle,
                routes,
                lens,
                best,
                answer,
                changes,
                sizes,
            )


@njit
def duplicate_search(
    a,
    b,
    start,
    support,
    cap,
    dist,
    dp,
    cycle,
    count,
    routes,
    lens,
    best,
    answer,
    changes,
    sizes,
):
    n = len(dist) - 1
    cheap = (cycle[a] if a else 0.0) + (cycle[b] if b else 0.0)
    if cheap >= best[0] - 1e-11:
        return
    # Triangle inequality permits removing all singly visited zero-net stops
    # except a dummy stop on a truck that would otherwise have an empty tour.
    if a and b and a & b:
        order_search(
            0,
            a,
            0,
            n,
            0.0,
            b,
            support,
            cap,
            dist,
            dp,
            cycle,
            routes,
            lens,
            best,
            answer,
            changes,
            sizes,
        )
    for i in range(start, n):
        bit = 1 << i
        # Canonical partition: all doubly visited served stations originate in A.
        if b & bit:
            continue
        duplicate_search(
            a | bit,
            b | bit,
            i + 1,
            support,
            cap,
            dist,
            dp,
            cycle,
            count,
            routes,
            lens,
            best,
            answer,
            changes,
            sizes,
        )


@njit
def shared_exact(support, cap, dist, dp, cycle, count, cut):
    """Exhaust the route pairs shorter than cut that share one or more stops."""
    n = len(dist) - 1
    routes = np.zeros((2, n), np.int32)
    lens = np.zeros(2, np.int32)
    answer = routes.copy()
    changes = routes.copy()
    sizes = lens.copy()
    best = np.array([cut])
    a = support
    while True:
        duplicate_search(
            a,
            support ^ a,
            0,
            support,
            cap,
            dist,
            dp,
            cycle,
            count,
            routes,
            lens,
            best,
            answer,
            changes,
            sizes,
        )
        if not a:
            break
        a = (a - 1) & support
    return best[0], answer, changes, sizes
