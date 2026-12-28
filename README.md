# FlowScope · Windowed Heavy Hitters

**Research software for streaming network telemetry** — estimating the most active flows under strict retained-state budgets and changing traffic popularity.

[![Python](https://img.shields.io/badge/Python-3.10%2B-183153?logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/runtime_dependencies-none-187e63)](pyproject.toml)
[![Evaluation](https://img.shields.io/badge/evaluation-reproducible-2668a5)](results/summary.json)

## Research question

Can epoch-aligned frequency summaries recover the most frequent **recent** flow identifiers after popularity shifts, without holding the full stream or an exact per-flow counter table?

The experiment contrasts bounded-memory Space-Saving summaries over cumulative, tumbling, and rolling scopes; a reservoir sampling baseline; and exact rolling-window counts as ground truth. The windowed lower-bound ranking is an experimental design, not a claim of a novel algorithm. No network access, live capture, personal data, or packet payloads are needed.

## Findings

![Recall across budget and traffic scenario](results/recall.svg)

Default experiment: 8 paired seeds × 3 scenarios × 3 budgets × 8,000 events, for **576,000 event replays** and 9,000 method-window evaluations.

Mean top-10 recall at 256 retained slots (higher is better):

| Method | Stationary | Abrupt shift | Recurrent shift |
|---|---:|---:|---:|
| Cumulative Space-Saving | **93.85%** | 68.00% | 78.10% |
| Tumbling Space-Saving | 90.65% | 79.65% | 58.35% |
| Rolling Space-Saving, lower bounds | 90.55% | **90.55%** | **90.35%** |
| Rolling Space-Saving, upper bounds | 87.70% | 87.70% | 87.05% |
| Rolling reservoir sample | 79.75% | 79.15% | 78.70% |

- Abrupt shift: rolling lower-bound ranking improves recall by **22.55 percentage points** over cumulative Space-Saving; paired seed bootstrap 95% descriptive interval: +21.65 to +23.40 pp.
- Recurrent shift: +12.25 pp (interval +11.20 to +13.45 pp).
- Stationary trade-off: −3.30 pp at 256 slots and −16.60 pp at 128 slots. Dividing a tight budget among epochs can discard useful frequency evidence.
- At 256 slots, the exact oracle retained an average of 600.8 distinct flow IDs per abrupt-shift window. All approximate methods retained at most 256 slots; this is a count of items/counters, **not** equal byte consumption.
- No checked rolling candidate interval or slot-budget assertions failed.

Raw seed-level scores: [per_seed.csv](results/per_seed.csv). Per-scenario aggregate metrics and paired effects: [summary.json](results/summary.json).

## Design

```mermaid
flowchart LR
    S[Seeded flow events] --> C[Cumulative summary]
    S --> T[Tumbling summary]
    S --> W[Epoch-aligned rolling summaries]
    S --> R[Epoch-aligned reservoirs]
    S --> E[Exact rolling oracle]
    W --> L[Lower / upper bound ranking]
    C --> M[Aligned evaluation]
    T --> M
    L --> M
    R --> M
    E --> M
    M --> P[Seed-level metrics and paired effects]
```

The window contains eight 250-event epochs; only aligned boundaries are queried. Each rolling method divides its slot budget among eight summaries. Before opening a new epoch, the oldest epoch expires, including while ingestion is in progress. For each retained Space-Saving key, the interval is `[estimate - error, estimate]`; absent keys contribute lower bound zero and upper bound the minimum counter in a full epoch (zero otherwise). Summing epoch bounds gives a valid interval for every candidate in the union. Ranking by lower versus upper endpoints tests sensitivity to collision/replacement uncertainty.

| Policy | Stored state | Scope |
|---|---|---|
| Cumulative SS | Up to B counters | Entire stream so far |
| Tumbling SS | Up to B counters | Current non-overlapping 2,000-event block |
| Rolling SS | 8 × floor(B/8) counters | Most recent eight sealed epochs |
| Rolling reservoir | 8 × floor(B/8) sampled events | Most recent eight sealed epochs |
| Exact oracle | Exact per-epoch frequency dictionaries | Most recent eight epochs |

Cumulative and tumbling baselines use lower-bound ranking. Rolling SS reports both lower and upper variants from the same summary; they are separate evaluation methods, not separately allocated states. The reservoir is a uniform sample per equal-sized epoch, with sample frequencies expanded to epoch size. Counter replacement uses a linear minimum scan (intentionally inspectable, not optimized for packet-line-rate throughput).

## Reproduce

Python 3.10+; no runtime dependencies. From the repository root:

```bash
python -m unittest discover -s tests -v
python -m flowscope.benchmark
python scripts/plot.py
```

Faster smoke test:

```bash
python -m flowscope.benchmark --seeds 2 --budgets 128 --events 3000 --out /tmp/flowscope-smoke
```

The checked-in plot renderer targets the default experiment configuration. The benchmark can also evaluate arbitrary distinct budgets of at least 80 slots and positive seed counts, with event counts divisible by 250 and at least 2,000. Generated artifacts are deterministic for a given interpreter and configuration; CI runs tests and a smaller benchmark on Python 3.10 and 3.12.

## Experimental protocol

- **Data:** original seeded synthetic integer flow IDs, universe 2,048; Zipf-like rank weights proportional to 1/(rank+1)^1.05. No external dataset or proprietary source material.
- **Stationary:** fixed mapping of rank to flow ID.
- **Abrupt:** mapping rotates halfway through the stream.
- **Recurrent:** mapping toggles every quarter of the stream.
- **Pairing:** all policies and budgets use identical event streams for each scenario and seed. There are 25 evaluated windows after warm-up per trial.
- **Metrics:** exact top-10 set recall (ties broken by ascending integer ID), fraction of true top-10 mass recovered, mean absolute count error over each method's predicted keys, actual retained slots, oracle distinct IDs. Recall is averaged over windows, then over the eight independent seeds. Count MAE on different predicted sets is conditional and not a direct ranking-quality comparison.
- **Uncertainty:** descriptive paired bootstrap of seed-level recall differences (2,000 resamples, fixed RNG), not a confidence interval based on treating overlapping windows as independent.

## Repository map

```
flowscope/sketches.py    Counter, reservoir and aligned-window abstractions
flowscope/workloads.py   Deterministic synthetic traffic generator
flowscope/benchmark.py   Experimental harness and measured statistics
tests/                   Unit, property-style and integration checks
results/                 Measured seed rows, aggregate report and chart
scripts/plot.py          Rebuild the vector chart
.github/workflows/       Reproducibility checks
```

## Limitations and next experiments

This is a controlled, CPU-runnable research prototype, not a production monitoring system. Synthetic shifts preserve the same marginal rank distribution and may be easier or harder than operational traffic. All keys have equal update weight and event-count time; wall-clock windows, arbitrary query times, continuous expiration and byte-level memory fairness are not evaluated. The exact oracle is not constrained by the approximate slot budget. Query evaluation also has temporary merge state of order B. Unseen keys may still be frequent; interval checks cover the stored candidate union, not a proof of complete candidate discovery. A low predicted-count error need not imply high recall, as the recurrent tumbling result illustrates.

Future work: indexed heaps for throughput, byte-profiled implementations, asynchronous time windows, real licensed trace data, alternative skew and shift severity, and distributed merges. No production performance, publication, or global ranking is asserted.

## Literature

- A. Metwally, D. Agrawal and A. El Abbadi, *Efficient Computation of Frequent and Top-k Elements in Data Streams*, UCSB Technical Report 2005-23 (2005). [Report and abstract](https://www.cs.ucsb.edu/research/tech-reports/2005-23).
- Related sketching approach: G. Cormode, *Count-Min Sketch*, encyclopedia entry summarizing the original Cormode–Muthukrishnan work. [Technical overview](https://dimacs.rutgers.edu/~graham/pubs/papers/encalgs-cm.pdf). Count-Min Sketch is background, not implemented here.

## Attribution

Published as a research software portfolio experiment for Anikesh Kumar with AI-assisted implementation and documentation. Algorithms are implemented independently from their published descriptions. Synthetic data and reported benchmark artifacts are generated by this repository. No redistribution license has been selected by the repository owner.
