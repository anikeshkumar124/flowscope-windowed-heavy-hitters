"""Reproducible synthetic workloads for integer flow IDs."""
from random import Random

SCENARIOS = ("stationary", "abrupt", "recurrent")


def stream(scenario: str, seed: int, n: int, universe: int = 2048):
    if scenario not in SCENARIOS or n < 1 or universe < 64:
        raise ValueError("invalid scenario, length or universe")
    rng = Random(seed)
    weights = [1 / (rank + 1) ** 1.05 for rank in range(universe)]
    ranks = rng.choices(range(universe), weights=weights, k=n)
    # Permutations of ranked flow identities; shifts change the most active IDs
    # but leave the marginal rank-frequency distribution stationary.
    order = list(range(universe))
    rng.shuffle(order)
    for i, rank in enumerate(ranks):
        phase = (0 if scenario == "stationary" else int(i >= n // 2)
                 if scenario == "abrupt" else (i // max(1, n // 4)) % 2)
        yield order[(rank + phase * (universe // 2)) % universe]
