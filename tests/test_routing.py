import numpy as np
import pytest

from src.routing import hijack, propagate, reference_bgp
from src.topology import generate
from src.vantage import greedy_cover, ilp_cover, detected


@pytest.fixture(scope="module")
def topo():
    return generate(seed=3, n_tier1=4, n_transit=40, n_stub=160, transit_peer_rate=2.0, stub_peer_rate=0.2)


def test_c2p_graph_is_acyclic_and_tiers_respected(topo):
    for a in range(topo.n):
        for p in topo.providers[a]:
            assert p < a  # providers are older: no cycles
            assert topo.tier[p] <= 1
    assert all(not topo.providers[a] for a in range(4))


@pytest.mark.parametrize("seed", range(6))
def test_propagate_matches_path_vector_simulation(topo, seed):
    rng = np.random.default_rng(seed)
    v, a = (int(x) for x in rng.choice(topo.n, 2, replace=False))
    for kind_len, scope in ((0, "all"), (1, "all"), (0, "customers")):
        ann = [(v, 0, 0, "all"), (a, 1, kind_len, scope)]
        fast = propagate(topo, ann)
        slow = reference_bgp(topo, ann)
        for x, y in zip(fast, slow):
            assert np.array_equal(x, y)


def test_valley_free_reachability(topo):
    label, length, cls = propagate(topo, [(topo.n - 1, 0, 0, "all")])
    assert (label == 0).all()  # tier-1 clique + c2p links reach everyone


def test_forged_origin_infects_no_more_than_type0(topo):
    rng = np.random.default_rng(0)
    for _ in range(30):
        v, a = (int(x) for x in rng.choice(topo.n, 2, replace=False))
        assert hijack(topo, v, a, "type1").sum() <= hijack(topo, v, a, "type0").sum()
        assert hijack(topo, v, a, "type0", "customers").sum() <= hijack(topo, v, a, "type0").sum()


def test_greedy_and_ilp_cover():
    rng = np.random.default_rng(0)
    sets = [set(rng.choice(30, rng.integers(1, 5), replace=False).tolist()) for _ in range(60)]
    covers = [np.isin(np.arange(30), list(s)) for s in sets]
    M = np.array(covers)
    g = greedy_cover(M, 4)
    opt, val = ilp_cover(M, 4)
    assert detected(M, opt).sum() == val >= detected(M, g).sum() >= (1 - 1 / np.e) * val
    # brute force check of the optimum
    import itertools
    best = max(detected(M, list(c)).sum() for c in itertools.combinations(range(30), 4))
    assert val == best
