"""BGP route selection under Gao-Rexford policies, with competing origins.

Each AS keeps one best route per prefix, chosen by
  1. relationship of the neighbour it came from: customer > peer > provider
     (local preference: customers pay, providers cost);
  2. shortest AS path;
  3. lowest neighbour AS number (a deterministic stand-in for router-ID).
Export is valley-free: routes learnt from customers go to everyone; routes
learnt from peers or providers go only to customers.

`propagate` computes every AS's best route for one prefix announced by
one or more origins, in three phases (customer routes up the hierarchy,
then one peer hop, then provider routes down), the standard way to compute
the stable Gao-Rexford outcome (as in Gill, Schapira & Goldberg, 2011).

Announcements are (origin AS, label, initial path length, scope):
- a legitimate origin announces with length 0, scope "all";
- a type-0 hijack: the attacker announces the victim's prefix as its own;
- a type-1 (forged-origin) hijack: the attacker announces a path
  "attacker, victim", length 1, which passes origin validation (RPKI);
- scope "customers": the attacker announces only to its own customers,
  a way to keep the hijack away from public route collectors.
"""
import heapq

import numpy as np

CUSTOMER, PEER, PROVIDER, ORIGIN = 0, 1, 2, -1


def propagate(topo, announcements):
    """Returns (label int array, path length array, relationship class array);
    label -1 = no route."""
    n = topo.n
    label = np.full(n, -1)
    length = np.full(n, 10**9)
    cls = np.full(n, 9)
    nexthop = np.full(n, 10**9)
    only_customers = set()
    frontier = []
    for origin, lab, plen, scope in announcements:
        label[origin], length[origin], cls[origin], nexthop[origin] = lab, plen, ORIGIN, -1
        if scope == "customers":
            only_customers.add(origin)
        frontier.append(origin)

    def better(a, c, l, nh):
        return (c, l, nh) < (cls[a], length[a], nexthop[a])

    # Phase 1: customer routes, climbing provider links in order of path length.
    level = sorted(set(frontier), key=lambda a: length[a])
    while level:
        nxt = {}
        for a in sorted(level, key=lambda x: (length[x], x)):
            if a in only_customers:
                continue
            for p in topo.providers[a]:
                if cls[p] == ORIGIN:
                    continue
                if better(p, CUSTOMER, length[a] + 1, a):
                    label[p], length[p], cls[p], nexthop[p] = label[a], length[a] + 1, CUSTOMER, a
                    nxt[p] = True
        level = list(nxt)
    # Phase 2: one peer hop, from ASes holding an origin or customer route.
    holders = [a for a in range(n) if cls[a] in (ORIGIN, CUSTOMER) and a not in only_customers]
    updates = []
    for a in holders:
        for q in topo.peers[a]:
            if cls[q] in (ORIGIN, CUSTOMER):
                continue
            updates.append((q, a))
    for q, a in sorted(updates, key=lambda x: (length[x[1]], x[1])):
        if better(q, PEER, length[a] + 1, a):
            label[q], length[q], cls[q], nexthop[q] = label[a], length[a] + 1, PEER, a
    # Phase 3: provider routes, down customer links, in order of path length
    # (any route may be sent to customers).
    heap = [(length[a], a) for a in range(n) if label[a] >= 0]
    heapq.heapify(heap)
    while heap:
        l, a = heapq.heappop(heap)
        if l != length[a]:
            continue
        for c in topo.customers[a]:
            if better(c, PROVIDER, l + 1, a):
                label[c], length[c], cls[c], nexthop[c] = label[a], l + 1, PROVIDER, a
                heapq.heappush(heap, (l + 1, c))
    return label, length, cls


def hijack(topo, victim, attacker, kind="type0", scope="all"):
    """Boolean array: ASes whose best route leads to the attacker."""
    plen = 0 if kind == "type0" else 1
    label, _, _ = propagate(topo, [(victim, 0, 0, "all"), (attacker, 1, plen, scope)])
    return label == 1


def reference_bgp(topo, announcements, rounds=200):
    """Slow path-vector simulation for testing: every round, each AS picks its
    best route among what its neighbours export to it (valley-free), until
    nothing changes. Returns the same arrays as `propagate`."""
    n = topo.n
    best = {}
    scope = {}
    for origin, lab, plen, sc in announcements:
        best[origin] = (ORIGIN, plen, -1, lab)
        scope[origin] = sc
    origins = set(best)
    for _ in range(rounds):
        new = {o: best[o] for o in origins}
        for a in range(n):
            if a in origins:
                continue
            cands = []
            for rel, nbrs in ((CUSTOMER, topo.customers[a]), (PEER, topo.peers[a]), (PROVIDER, topo.providers[a])):
                for b in nbrs:
                    if b not in best:
                        continue
                    bc, bl, _, lab = best[b]
                    # b exports to a if b's route is its own / from a customer, or a is b's customer.
                    exports = bc in (ORIGIN, CUSTOMER) or rel == PROVIDER
                    if b in origins and scope[b] == "customers":
                        exports = rel == PROVIDER
                    if exports:
                        cands.append((rel, bl + 1, b, lab))
            if cands:
                new[a] = min(cands)
        if new == best:
            break
        best = new
    label = np.full(n, -1)
    length = np.full(n, 10**9)
    cls = np.full(n, 9)
    for a, (c, l, _, lab) in best.items():
        label[a], length[a], cls[a] = lab, l, c
    return label, length, cls
