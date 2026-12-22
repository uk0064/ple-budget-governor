"""Figures for a whole run: the plain and hidden-mix means, the zero-score rate, and the paired difference
between two runs with a bootstrap interval."""

import random
import statistics
from dataclasses import dataclass

# Tasks per discipline in the hidden set the leaderboard scores.
HIDDEN_MIX = {"Structural": 6, "Civil": 9, "Electrical": 18, "Mechanical": 23}
BOOTSTRAP_SAMPLES = 10_000


def plain_mean(scores: dict[str, float]) -> float | None:
    """The mean score over tasks; None without tasks."""
    return statistics.fmean(scores.values()) if scores else None


def weighted_mean(
    scores: dict[str, float], disciplines: dict[str, str], mix: dict[str, int] = HIDDEN_MIX
) -> float | None:
    """The mean score of each discipline that has a task, weighted by the mix and divided by the weights of
    those disciplines. A task with no discipline raises KeyError."""
    by: dict[str, list[float]] = {}
    for task, score in scores.items():
        by.setdefault(disciplines[task], []).append(score)
    if not by:
        return None
    return sum(mix[d] * statistics.fmean(found) for d, found in by.items()) / sum(mix[d] for d in by)


def zero_rate(scores: dict[str, float]) -> float | None:
    """The share of tasks that scored nothing; None without tasks."""
    return sum(1 for s in scores.values() if s == 0) / len(scores) if scores else None


@dataclass(frozen=True)
class Paired:
    tasks: int
    mean: float
    median: float
    improved: int
    regressed: int
    low: float  # the 95% bootstrap interval of the mean difference
    high: float


def paired(before: dict[str, float], after: dict[str, float], seed: int = 0) -> Paired | None:
    """The per-task difference `after - before` over the tasks both runs scored; None when they share none."""
    diffs = [after[task] - before[task] for task in sorted(set(before) & set(after))]
    if not diffs:
        return None
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(diffs, k=len(diffs))) for _ in range(BOOTSTRAP_SAMPLES))
    return Paired(
        tasks=len(diffs),
        mean=statistics.fmean(diffs),
        median=statistics.median(diffs),
        improved=sum(1 for d in diffs if d > 1e-9),
        regressed=sum(1 for d in diffs if d < -1e-9),
        low=means[round(0.025 * (len(means) - 1))],
        high=means[round(0.975 * (len(means) - 1))],
    )
