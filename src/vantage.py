"""Choosing vantage points (route-collector peers) to see hijacks.

A hijack is visible to a vantage point if that AS's best route for the
prefix leads to the attacker (it then shows a new origin, or for a
forged-origin hijack a new adjacency, in the collector's feed). The
attacker's own AS does not count as a witness.

`M` is a boolean matrix, hijacks x ASes: M[h, v] = v sees hijack h.
- greedy_cover: the standard greedy for maximum coverage, which is
  within (1 - 1/e) of optimal (Nemhauser, Wolsey & Fisher, 1978);
- ilp_cover: the exact optimum, as a mixed-integer program solved by
  HiGHS through scipy.optimize.milp.
"""
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix, hstack, identity


def detected(M, vps):
    return M[:, list(vps)].any(axis=1) if len(vps) else np.zeros(M.shape[0], bool)


def greedy_cover(M, k, candidates=None):
    M = M.astype(bool)
    cand = np.arange(M.shape[1]) if candidates is None else np.asarray(candidates)
    covered = np.zeros(M.shape[0], bool)
    chosen = []
    for _ in range(k):
        gain = M[~covered][:, cand].sum(0)
        if chosen:
            gain[np.isin(cand, chosen)] = -1
        j = int(cand[int(np.argmax(gain))])
        chosen.append(j)
        covered |= M[:, j]
    return chosen


def ilp_cover(M, k, time_limit=600):
    """max sum_h y_h  s.t.  y_h <= sum_v M[h, v] x_v,  sum_v x_v = k,
    x binary, 0 <= y <= 1. Returns (chosen ASes, hijacks covered)."""
    H, V = M.shape
    useful = np.flatnonzero(M.any(0))
    A = csr_matrix(M[:, useful].astype(float))
    nv = len(useful)
    c = np.r_[np.zeros(nv), -np.ones(H)]
    cover = LinearConstraint(hstack([-A, identity(H)]).tocsr(), -np.inf, 0)
    budget = LinearConstraint(csr_matrix(np.r_[np.ones(nv), np.zeros(H)][None, :]), k, k)
    res = milp(c, constraints=[cover, budget], integrality=np.r_[np.ones(nv), np.zeros(H)],
               bounds=Bounds(0, 1), options={"time_limit": time_limit, "mip_rel_gap": 0})
    x = res.x[:nv] > 0.5
    chosen = useful[x].tolist()
    return chosen, int(detected(M, chosen).sum())
