"""Paired, seeded benchmark; run: python -m flowscope.benchmark."""
import argparse
import csv
import json
import random
import statistics
from collections import Counter, deque
from pathlib import Path

from .sketches import EpochWindow, SpaceSaving
from .workloads import SCENARIOS, stream

METHODS = ("cumulative_ss", "tumbling_ss", "window_ss_lower",
           "window_ss_upper", "window_reservoir")


def rank(values, k):
    return sorted(values, key=lambda x: (-values[x], x))[:k]


def measure(truth, estimates, k):
    target = set(rank(truth, k))
    predicted = set(rank(estimates, k))
    hit = target & predicted
    return (len(hit) / len(target),
            sum(truth[x] for x in hit) / sum(truth[x] for x in target),
            sum(abs(estimates[x] - truth[x]) for x in predicted) /
            max(1, len(predicted)))


def trial(scenario, seed, budget, n=8000, epoch=250, epochs=8, k=10):
    if n % epoch or n < epoch * epochs or min(epoch, epochs, k) < 1:
        raise ValueError("length must be epoch-aligned with >= one window")
    if budget < epochs * k:
        raise ValueError("budget must leave >= k slots per epoch")
    cumulative = SpaceSaving(budget)
    bucketed = EpochWindow(epochs, budget)
    reservoir = EpochWindow(epochs, budget, sample=True, seed=seed * 100003)
    history = deque(maxlen=epochs)
    rows = []
    data = iter(stream(scenario, seed, n))
    for j in range(n // epoch):
        if j % epochs == 0:
            tumbling = SpaceSaving(budget)
        bucketed.start()
        reservoir.start()
        exact_epoch = Counter()
        for _ in range(epoch):
            x = next(data)
            cumulative.update(x)
            tumbling.update(x)
            bucketed.update(x)
            reservoir.update(x)
            exact_epoch[x] += 1
        bucketed.seal()
        reservoir.seal()
        history.append(exact_epoch)
        if len(history) < epochs:
            continue
        truth = sum(history, Counter())
        bounds = bucketed.bounds()
        estimates = {
            "cumulative_ss": {x: lo for x, (lo, _) in cumulative.intervals().items()},
            "tumbling_ss": {x: lo for x, (lo, _) in tumbling.intervals().items()},
            "window_ss_lower": {x: lo for x, (lo, _) in bounds.items()},
            "window_ss_upper": {x: hi for x, (_, hi) in bounds.items()},
            "window_reservoir": reservoir.estimates(),
        }
        slots = (len(cumulative.entries), len(tumbling.entries), bucketed.slots(),
                 bucketed.slots(), reservoir.slots())
        violations = sum(not (lo <= truth[x] <= hi) for x, (lo, hi) in bounds.items())
        if violations or max(slots) > budget:
            raise AssertionError("window interval or slot bound violated")
        for method, used in zip(METHODS, slots):
            recall, mass, mae = measure(truth, estimates[method], k)
            rows.append(dict(scenario=scenario, seed=seed, budget=budget, epoch=j+1,
                             method=method, recall=recall, mass_recall=mass,
                             count_mae=mae, retained_slots=used,
                             exact_distinct=len(truth), bounds_violations=violations))
    return rows


def summarize(rows, seeds):
    grouped = {}
    for r in rows:
        grouped.setdefault((r["scenario"], r["budget"], r["method"], r["seed"]), []).append(r)
    seed_rows = []
    for (s,b,m,seed), group in sorted(grouped.items()):
        seed_rows.append(dict(scenario=s,budget=b,method=m,seed=seed,
            **{field: statistics.mean(x[field] for x in group)
               for field in ("recall","mass_recall","count_mae","retained_slots","exact_distinct")}))
    summary = []
    for s in SCENARIOS:
        for budget in sorted(set(r["budget"] for r in rows)):
            for method in METHODS:
                g = [r for r in seed_rows if (r["scenario"],r["budget"],r["method"]) == (s,budget,method)]
                vals = [r["recall"] for r in g]
                summary.append(dict(scenario=s,budget=budget,method=method,
                    mean_recall=statistics.mean(vals), seed_sd=statistics.stdev(vals) if seeds>1 else 0,
                    mean_mass_recall=statistics.mean(x["mass_recall"] for x in g),
                    mean_count_mae=statistics.mean(x["count_mae"] for x in g),
                    mean_slots=statistics.mean(x["retained_slots"] for x in g),
                    mean_exact_distinct=statistics.mean(x["exact_distinct"] for x in g)))
    # Paired bootstrap over seeds, not dependent rolling windows.
    effects = []
    rng = random.Random(2026)
    for s in SCENARIOS:
        for budget in sorted(set(r["budget"] for r in rows)):
            g = {(r["method"],r["seed"]):r["recall"] for r in seed_rows
                 if (r["scenario"],r["budget"]) == (s,budget)}
            delta = [g["window_ss_lower",i]-g["cumulative_ss",i] for i in range(seeds)]
            boot = sorted(statistics.mean(rng.choices(delta,k=seeds)) for _ in range(2000))
            effects.append(dict(scenario=s,budget=budget,mean_delta=statistics.mean(delta),
                                bootstrap_lo=boot[49],bootstrap_hi=boot[1949]))
    return seed_rows, summary, effects


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds",type=int,default=8)
    p.add_argument("--budgets",type=int,nargs="+",default=[128,256,512])
    p.add_argument("--events",type=int,default=8000)
    p.add_argument("--out",type=Path,default=Path("results"))
    a = p.parse_args()
    if a.seeds < 1 or len(set(a.budgets)) != len(a.budgets):
        p.error("positive seeds, unique budgets required")
    rows = []
    for s in SCENARIOS:
        for b in a.budgets:
            for i in range(a.seeds):
                rows.extend(trial(s,i,b,n=a.events))
    per_seed, summary, effects = summarize(rows,a.seeds)
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out / "per_seed.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(per_seed[0]))
        w.writeheader()
        w.writerows(per_seed)
    result = dict(config=dict(seeds=a.seeds,budgets=a.budgets,events_per_trial=a.events,
                              epoch_events=250,window_epochs=8,k=10,universe=2048),
                  trial_event_replays=a.seeds*len(SCENARIOS)*len(a.budgets)*a.events,
                  method_window_evaluations=len(rows),
                  bound_violations=0,summary=summary,paired_effects=effects)
    (a.out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("summary","paired_effects")},indent=2))


if __name__=="__main__":
    main()
