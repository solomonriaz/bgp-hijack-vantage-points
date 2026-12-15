"""How many route-collector vantage points, and where, to see BGP hijacks.

    python experiment.py     # writes metrics.json; ~30 min on an M4

For each hijack kind, 1,000 training and 1,000 test hijacks are drawn
(random victim and attacker; only hijacks that pull at least one AS other
than the attacker count). Placements are scored on the test hijacks. The
greedy and ILP placements are learnt on the training hijacks only. The
held-out topology is generated with a different seed and a flatter shape
(more peering); everything is re-run there. A further held-out test uses
attackers drawn only from the 100 largest transit networks. Every number
in the README comes from metrics.json.
"""
import json
import pathlib
import time

import numpy as np

from src.routing import hijack
from src.topology import generate
from src.vantage import detected, greedy_cover, ilp_cover

ROOT = pathlib.Path(__file__).resolve().parent
KINDS = {"type0 (origin)": ("type0", "all"), "type1 (forged origin)": ("type1", "all"),
         "type0, customers only": ("type0", "customers")}
KS = (10, 25, 50, 100, 200, 400)
ILP_KS = (10, 50)
N_TRAIN = N_TEST = 1000
TOPOLOGIES = {"main": dict(seed=0), "held_out_flatter": dict(seed=1, transit_peer_rate=4.0, stub_peer_rate=0.2)}


def sample(topo, n, kind, scope, rng, attackers=None):
    rows, impact = [], []
    while len(rows) < n:
        v = int(rng.integers(topo.n))
        a = int(rng.choice(attackers)) if attackers is not None else int(rng.integers(topo.n))
        if a == v:
            continue
        inf = hijack(topo, v, a, kind, scope)
        inf[a] = False
        if inf.any():
            rows.append(inf)
            impact.append(inf.mean())
    return np.array(rows), np.array(impact)


def placements(topo, train, k, rng):
    deg = topo.degree()
    stubs = np.flatnonzero(topo.tier == 2)
    return {
        "random": [rng.choice(topo.n, k, replace=False) for _ in range(5)],
        "random stubs": [rng.choice(stubs, k, replace=False) for _ in range(5)],
        "highest degree (collector-like)": [np.argsort(-deg)[:k]],
        "greedy on training hijacks": [greedy_cover(train, k)],
    }


def evaluate(topo, name, rng):
    out = {"ases": topo.n, "kinds": {}}
    deg = topo.degree()
    big_transit = np.argsort(-np.where(topo.tier == 1, deg, -1))[:100]
    for label, (kind, scope) in KINDS.items():
        t0 = time.time()
        train, _ = sample(topo, N_TRAIN, kind, scope, rng)
        test, impact = sample(topo, N_TEST, kind, scope, rng)
        test_big, _ = sample(topo, N_TEST, kind, scope, rng, attackers=big_transit)
        res = {"median_infected_share": float(np.median(impact)), "by_k": {}}
        for k in KS:
            row = {}
            for strat, sets in placements(topo, train, k, rng).items():
                row[strat] = {"test": float(np.mean([detected(test, s).mean() for s in sets])),
                              "test_big_transit_attackers": float(np.mean([detected(test_big, s).mean() for s in sets])),
                              "train": float(np.mean([detected(train, s).mean() for s in sets]))}
                if strat == "greedy on training hijacks":
                    g = sets[0]
                    row[strat]["stub_share"] = float(np.mean(topo.tier[g] == 2))
                    miss = ~detected(test, g)
                    row[strat]["missed_median_infected_share"] = float(np.median(impact[miss])) if miss.any() else None
            if k in ILP_KS:
                t1 = time.time()
                opt, val = ilp_cover(train, k, time_limit=300)
                row["ILP optimum on training hijacks"] = {"train": val / len(train),
                                                          "test": float(detected(test, opt).mean()),
                                                          "test_big_transit_attackers": float(detected(test_big, opt).mean()),
                                                          "seconds": round(time.time() - t1)}
            res["by_k"][k] = row
            print(name, label, k, {s: round(v["test"], 3) for s, v in row.items()}, flush=True)
        res["seconds"] = round(time.time() - t0)
        out["kinds"][label] = res
    return out


def main():
    metrics = {"setup": {"train": N_TRAIN, "test": N_TEST, "ks": KS, "topologies": TOPOLOGIES}}
    for name, kw in TOPOLOGIES.items():
        topo = generate(**kw)
        metrics[name] = evaluate(topo, name, np.random.default_rng(kw["seed"] + 10))
    (ROOT / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n")


if __name__ == "__main__":
    main()
