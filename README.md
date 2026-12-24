# Where to put BGP vantage points to see hijacks

[![tests](https://github.com/solomonriaz/bgp-hijack-vantage-points/actions/workflows/tests.yml/badge.svg)](https://github.com/solomonriaz/bgp-hijack-vantage-points/actions/workflows/tests.yml)

Route collectors such as RouteViews, RIPE RIS and commercial BGP monitors detect prefix hijacks only if some AS feeding them has picked the bogus route. Most of their peers are large, well-connected networks.

The question here: in a simulated AS-level Internet with realistic routing policies, how much of each kind of hijack do *k* vantage points see? How much better than "peer with the biggest networks" can a placement chosen from simulated hijacks do?

**Result.**

- **Global hijacks are easy to see from anywhere.** With 50 vantage points, every placement sees 99.3–99.7% of origin hijacks and 97.3–99.0% of forged-origin hijacks.
- **Customer-scoped hijacks are a different story.** Here the attacker announces the bogus route only to its own customers, which keeps it away from the core.
  - Highest-degree vantage points see **8.7%** at k = 50, worse than random ASes (24.1%).
  - A greedy max-coverage placement learnt on 1,000 simulated hijacks sees **56.8%** of new ones, and **60.5%** on a held-out topology.
  - Learnt placements are almost all stub networks.
- **The exact optimum adds little.** An exact ILP placement for the same training hijacks gains at most 2.6 points of test coverage over greedy.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/results-dark.svg">
  <img src="assets/results-light.svg" alt="Well-chosen monitors see far more of the hard-to-spot hijacks. Line chart: Share of customer-scoped hijacks seen, by number of monitors, in a simulated internet">
</picture>

## Method

**Topology** ([`src/topology.py`](src/topology.py)). 4,012 ASes in three tiers, with business relationships:

- 12 tier-1 ASes in a full peering clique;
- 400 transit ASes, each buying from 1–3 earlier providers by preferential attachment on customer count, and peering with transit ASes of similar size;
- 3,600 stubs, each buying from 1–3 transit or tier-1 providers, with occasional stub–stub peering.

Two topologies are used:

| | seed | transit peerings per AS | stub peering probability |
|---|---|---|---|
| main | 0 | 2.0 | 0.05 |
| held-out "flatter" | 1 | 4.0 | 0.2 |

**Routing** ([`src/routing.py`](src/routing.py)).

- **Policy:** Gao-Rexford.
  - Route preference: customer > peer > provider, then shortest AS path, then lowest neighbour ID.
  - Export is valley-free.
- **Computation:** the stable outcome is computed in three phases (up, one peer hop, down), as in [Gill, Schapira & Goldberg (2011)](https://dl.acm.org/doi/10.1145/2018436.2018440).
- **Check:** the tests compare it with a slow round-by-round path-vector simulation on random announcements; every AS's chosen route agrees.

**Hijacks.** Victim and attacker are drawn uniformly. Only hijacks that capture at least one AS besides the attacker count.

| kind | what the attacker announces | median share of ASes captured (main) |
|---|---|---|
| type-0 (origin) | the victim's prefix as its own | 48.2% |
| type-1 (forged origin) | the path "attacker, victim", which passes RPKI origin validation | 24.4% |
| type-0, customers only | the same as type-0, to its own customers only | 0.2% |

**Detection** ([`src/vantage.py`](src/vantage.py)). A vantage point sees a hijack if its own best route leads to the attacker. The attacker's AS does not count.

**Placements**, for k = 10 … 400 vantage points:

- **highest degree**: like today's collector peers;
- **random** and **random stubs**: averaged over 5 draws each;
- **greedy**: maximum coverage of 1,000 training hijacks, within 1 − 1/e of optimal on them ([Nemhauser, Wolsey & Fisher, 1978](https://link.springer.com/article/10.1007/BF01588971));
- **ILP**: the optimum on the same training hijacks, from HiGHS via `scipy.optimize.milp`, at k = 10 and 50, with a 300 s limit.

Every placement is scored on 1,000 *fresh* test hijacks. As a further shift, a second test set draws attackers only from the 100 best-connected transit ASes.

## Results

From `metrics.json`. Share of test hijacks seen by at least one vantage point.

**Customer-scoped type-0 hijacks, main topology:**

| placement | k = 10 | k = 25 | k = 50 | k = 100 | k = 200 | k = 400 |
|---|---|---|---|---|---|---|
| highest degree (collector-like) | 1.7% | 4.5% | 8.7% | 17.9% | 27.6% | 47.2% |
| random | 10.8% | 16.0% | 24.1% | 33.9% | 47.7% | 62.1% |
| random stubs | 9.3% | 17.0% | 24.8% | 34.2% | 47.8% | 62.3% |
| greedy on training hijacks | 24.0% | 40.4% | 56.8% | 77.4% | 97.8% | 97.8% |
| ILP optimum on training hijacks | 24.2% | — | 59.4% | — | — | — |

**The same, on the held-out flatter topology** (placements re-learnt there from its own training hijacks; the method is fixed):

| placement | k = 10 | k = 25 | k = 50 | k = 100 | k = 200 | k = 400 |
|---|---|---|---|---|---|---|
| highest degree (collector-like) | 0.8% | 3.8% | 9.9% | 17.2% | 29.7% | 50.3% |
| random | 9.0% | 17.7% | 25.6% | 38.4% | 47.2% | 62.9% |
| random stubs | 9.4% | 17.4% | 27.0% | 38.5% | 51.6% | 65.0% |
| greedy on training hijacks | 27.3% | 45.2% | 60.5% | 79.9% | 95.6% | 95.6% |
| ILP optimum on training hijacks | 28.4% | — | 61.9% | — | — | — |

**Global hijacks, main topology** (held-out topology within 2.6 points; all in `metrics.json`):

| placement | type-0, k = 10 | type-0, k = 50 | type-1, k = 10 | type-1, k = 50 |
|---|---|---|---|---|
| highest degree | 97.2% | 99.6% | 93.0% | 98.6% |
| random | 96.0% | 99.6% | 81.9% | 97.7% |
| greedy | 97.8% | 99.5% | 93.9% | 99.0% |
| ILP | 97.8% | 99.5% | 93.5% | 98.9% |

- **Global hijacks.** A type-0 hijack captures half the Internet in the median, so almost any vantage point sees it.
  - Forged-origin hijacks capture fewer ASes, because their path is one hop longer. Where vantage points are few (k = 10), well-connected ones matter: 93% vs 82% for random.
  - By k = 50, the choice of placement is worth at most 1.4 points.
- **Customer-scoped hijacks, and why collectors miss them.**
  - The bogus route only flows *down* the attacker's customer cone: a median of 0.2% of ASes.
  - Well-connected networks are providers or peers of the attacker, not customers, so they never receive it. Highest-degree placement is therefore worse than random at every k.
  - Greedy learns to put vantage points inside customer cones, which means stubs: 98% of its picks at k = 50.
  - It reaches 56.8% at k = 50 and 97.8% at k = 200, against 8.7% and 27.6% for highest degree.
- **Learnt placements carry over.** On the flatter held-out topology, re-learning from that topology's own simulated hijacks gives similar numbers: 60.5% at k = 50.
  - Against attackers drawn only from large transit networks, the k = 50 greedy placement sees 88.0% (main) and 89.2% (held out), vs 23.9% and 24.0% for highest degree.
  - Those attackers have big customer cones, so their hijacks are easier to see.
- **Overfitting to the training hijacks is visible.** At k = 50, greedy covers 68.0% of its training hijacks but 56.8% of test hijacks.
  - By k = 200 it covers every training hijack. Its later picks then carry no information, so test coverage stops at 97.8% (95.6% held out).
  - More training hijacks would help more than a better optimiser.
- **Greedy vs optimum.** The ILP improves *training* coverage by at most 2.3 points over greedy (70.3% vs 68.0% at k = 50) and test coverage by at most 2.6.
  - For forged-origin hijacks at k = 10 the solver hit its 300 s limit, so those ILP rows are the best placement found, not a proven optimum.
  - Every other ILP run finished inside the limit.

## Run it

Python 3.12+ (SciPy 1.18).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q                 # 10 tests, ~1 s
python experiment.py      # ~35 min on an M4; writes metrics.json
```

The tests check four things:

- the fast route computation matches the path-vector simulation;
- routes are valley-free;
- a forged-origin hijack never captures more ASes than a type-0 hijack from the same attacker;
- greedy reaches at least 1 − 1/e of the ILP, which in turn equals brute force on small instances.

## Limitations

- **The topology is synthetic.** It is shaped like CAIDA's AS-relationship graph in miniature but is not it. Real results need the real graph, plus the real set of collector peers as the "highest degree" baseline.
- **Routing is idealised.** It is pure Gao-Rexford with one best route per AS. Real policies include partial transit, prefix filtering, ROV deployment (which would drop type-0 hijacks at validating ASes), and path prepending.
- **Detection is idealised too.** "Sees" means the vantage point's best route changed. Real detection must still tell a hijack from a legitimate change, and a vantage point only exports what its session with the collector carries.
- **Placement is not free.** Stubs are cheap to ask but many. This assumes any AS can be recruited as a vantage point, which is what makes greedy's stub-heavy placements possible.

## Data

No data are downloaded. Topologies and hijacks are simulated from seeds.

## License

MIT
