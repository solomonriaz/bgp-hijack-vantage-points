"""A synthetic AS-level Internet with business relationships.

Three tiers, wired like the CAIDA AS-relationship graph in miniature:
- tier 1: a full peering clique of 12 ASes with no providers;
- transit: 400 ASes, each buying from 1-3 providers among tier 1 and
  earlier transit ASes (preferential attachment on customer count), and
  peering with other transit ASes of similar size;
- stubs: 3,600 ASes, each buying from 1-3 transit or tier-1 providers
  (multihoming), with a few stub-stub peerings (e.g. at IXPs).

AS numbers are 0..n-1; lower numbers were "created earlier". Edges are
customer->provider (c2p) or peer-peer (p2p). The c2p graph is acyclic by
construction.
"""
from dataclasses import dataclass

import numpy as np


@dataclass
class Topology:
    n: int
    tier: np.ndarray  # 0 = tier 1, 1 = transit, 2 = stub
    providers: list  # providers[a] = sorted list
    customers: list
    peers: list

    def degree(self):
        return np.array([len(self.providers[a]) + len(self.customers[a]) + len(self.peers[a]) for a in range(self.n)])

    def customer_cone_size(self):
        """Number of ASes reachable by following customer links (incl. self)."""
        cone = np.ones(self.n, dtype=np.int64)
        order = sorted(range(self.n), key=lambda a: -a)  # customers have higher numbers than providers
        sets = [None] * self.n
        for a in order:
            s = {a}
            for c in self.customers[a]:
                s |= sets[c]
            sets[a] = s
            cone[a] = len(s)
        return cone


def generate(seed=0, n_tier1=12, n_transit=400, n_stub=3600, transit_peer_rate=2.0, stub_peer_rate=0.05):
    rng = np.random.default_rng(seed)
    n = n_tier1 + n_transit + n_stub
    tier = np.array([0] * n_tier1 + [1] * n_transit + [2] * n_stub)
    prov = [set() for _ in range(n)]
    cust = [set() for _ in range(n)]
    peer = [set() for _ in range(n)]

    def link_c2p(c, p):
        prov[c].add(p)
        cust[p].add(c)

    for a in range(n_tier1):
        for b in range(a + 1, n_tier1):
            peer[a].add(b)
            peer[b].add(a)
    for a in range(n_tier1, n):
        pool = np.arange(a if tier[a] == 1 else n_tier1 + n_transit)  # only earlier / non-stub ASes
        weight = np.array([len(cust[p]) + 1.0 for p in pool])
        k = min(len(pool), int(rng.choice([1, 2, 3], p=[0.4, 0.4, 0.2])))
        for p in rng.choice(pool, k, replace=False, p=weight / weight.sum()):
            link_c2p(a, int(p))
    transit = np.arange(n_tier1, n_tier1 + n_transit)
    size = np.array([len(cust[a]) for a in transit])
    for i, a in enumerate(transit):
        for _ in range(rng.poisson(transit_peer_rate)):
            # Peer with a transit AS of similar size that is not in a c2p relation.
            j = int(np.clip(i + rng.integers(-20, 21), 0, n_transit - 1))
            b = int(transit[j])
            if b != a and b not in prov[a] and b not in cust[a] and abs(np.log1p(size[i]) - np.log1p(size[j])) < 1.5:
                peer[a].add(b)
                peer[b].add(a)
    stubs = np.arange(n_tier1 + n_transit, n)
    for a in stubs:
        if rng.random() < stub_peer_rate:
            b = int(rng.choice(stubs))
            if b != a:
                peer[a].add(b)
                peer[int(b)].add(int(a))
    return Topology(n, tier, [sorted(s) for s in prov], [sorted(s) for s in cust], [sorted(s) for s in peer])
