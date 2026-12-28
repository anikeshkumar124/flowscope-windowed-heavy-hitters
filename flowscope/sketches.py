"""Insertion-only frequency summaries with deterministic tie breaking.

All summaries store integer event identifiers; no packet capture or external data.
A slot is a retained identifier/counter pair or a sampled event, not a byte budget.
"""
from collections import Counter, deque
from dataclasses import dataclass
from random import Random


@dataclass
class Entry:
    estimate: int
    error: int


class SpaceSaving:
    """Space-Saving counter replacement; O(capacity) worst-case update.

    For a tracked key, estimate-error <= true <= estimate. An untracked key
    has count at most the smallest retained counter (zero until full).
    """
    def __init__(self, capacity: int):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self.entries: dict[int, Entry] = {}

    def update(self, key: int) -> None:
        if key in self.entries:
            self.entries[key].estimate += 1
        elif len(self.entries) < self.capacity:
            self.entries[key] = Entry(1, 0)
        else:
            victim = min(self.entries, key=lambda k: (self.entries[k].estimate, k))
            count = self.entries.pop(victim).estimate
            self.entries[key] = Entry(count + 1, count)

    def intervals(self) -> dict[int, tuple[int, int]]:
        return {k: (v.estimate - v.error, v.estimate) for k, v in self.entries.items()}

    def missing_upper(self) -> int:
        if len(self.entries) < self.capacity:
            return 0
        return min(e.estimate for e in self.entries.values())

    def bounds(self, key: int) -> tuple[int, int]:
        if key not in self.entries:
            return 0, self.missing_upper()
        e = self.entries[key]
        return e.estimate - e.error, e.estimate

    def ranked(self, k: int, *, lower: bool = True) -> list[int]:
        return sorted(self.entries, key=lambda x:
                      (-(self.entries[x].estimate - self.entries[x].error
                         if lower else self.entries[x].estimate), x))[:k]


class Reservoir:
    """Uniform sample without replacement (Algorithm R) of one epoch."""
    def __init__(self, capacity: int, seed: int):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self.rng = Random(seed)
        self.n = 0
        self.sample: list[int] = []

    def update(self, key: int) -> None:
        self.n += 1
        if len(self.sample) < self.capacity:
            self.sample.append(key)
        else:
            i = self.rng.randrange(self.n)
            if i < self.capacity:
                self.sample[i] = key

    def estimates(self) -> dict[int, float]:
        if not self.sample:
            return {}
        scale = self.n / len(self.sample)
        return {k: v * scale for k, v in Counter(self.sample).items()}


class EpochWindow:
    """Exact expiration in event-count epochs; queries only after seal().

    Equal-size epochs yield exact window membership at aligned boundaries.
    No complete event history is retained. Current epoch consumes one budget
    allocation; before starting it, the oldest sealed epoch is expired.
    """
    def __init__(self, epochs: int, total_slots: int, *, sample=False, seed=0):
        if epochs < 1 or total_slots < epochs:
            raise ValueError("need at least one slot per epoch")
        self.epochs = epochs
        self.per_epoch = total_slots // epochs
        self.sample = sample
        self.seed = seed
        self.epoch_index = 0
        self.sealed = deque()
        self.current = None

    def start(self) -> None:
        if self.current is not None:
            raise RuntimeError("seal current epoch before starting another")
        if len(self.sealed) == self.epochs:
            self.sealed.popleft()
        self.current = (Reservoir(self.per_epoch, self.seed + self.epoch_index)
                        if self.sample else SpaceSaving(self.per_epoch))
        self.epoch_index += 1

    def update(self, key: int) -> None:
        if self.current is None:
            raise RuntimeError("start an epoch before updating")
        self.current.update(key)

    def seal(self) -> None:
        if self.current is None:
            raise RuntimeError("no open epoch")
        self.sealed.append(self.current)
        self.current = None

    def _check_query(self) -> None:
        if self.current is not None:
            raise RuntimeError("query only at sealed epoch boundaries")

    def bounds(self) -> dict[int, tuple[int, int]]:
        self._check_query()
        if self.sample:
            raise RuntimeError("sampling estimates are not deterministic bounds")
        summaries = [s.intervals() for s in self.sealed]
        absent = [s.missing_upper() for s in self.sealed]
        keys = set().union(*(s.keys() for s in summaries))
        return {k: (sum(s.get(k, (0, m))[0] for s, m in zip(summaries, absent)),
                    sum(s.get(k, (0, m))[1] for s, m in zip(summaries, absent)))
                for k in keys}

    def estimates(self, *, lower=True) -> dict[int, float]:
        self._check_query()
        if self.sample:
            total = Counter()
            for s in self.sealed:
                total.update(s.estimates())
            return dict(total)
        i = 0 if lower else 1
        return {k: v[i] for k, v in self.bounds().items()}

    def slots(self) -> int:
        all_epochs = list(self.sealed) + ([self.current] if self.current else [])
        return sum(len(s.sample) if self.sample else len(s.entries) for s in all_epochs)
