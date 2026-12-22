"""Run-level figures: means, the zero-score rate and the paired comparison between two runs."""

import json
from pathlib import Path

import pytest

from eval.stats import HIDDEN_MIX, paired, plain_mean, weighted_mean, zero_rate

SPLITS = json.loads((Path(__file__).parent.parent / "eval" / "splits.json").read_text())


def test_plain_mean():
    assert plain_mean({"a": 1.0, "b": 0.0, "c": 0.5}) == pytest.approx(0.5)
    assert plain_mean({}) is None


def test_weighted_mean_uses_the_hidden_mix():
    scores = {"a": 1.0, "b": 0.0, "c": 0.5}
    disciplines = {"a": "Structural", "b": "Mechanical", "c": "Mechanical"}
    assert weighted_mean(scores, disciplines) == pytest.approx((6 * 1.0 + 23 * 0.25) / 29)


def test_a_discipline_without_tasks_is_left_out_of_the_weights():
    scores = {"a": 0.4, "b": 0.8}
    disciplines = {"a": "Civil", "b": "Electrical", "unused": "Mechanical"}
    assert weighted_mean(scores, disciplines) == pytest.approx((9 * 0.4 + 18 * 0.8) / 27)
    assert weighted_mean({}, disciplines) is None


def test_a_task_without_a_discipline_is_an_error():
    with pytest.raises(KeyError):
        weighted_mean({"a": 1.0}, {})


def test_zero_rate():
    assert zero_rate({"a": 0.0, "b": 0.3, "c": 0.0, "d": 1.0}) == 0.5
    assert zero_rate({}) is None


def test_paired_counts_and_interval():
    p = paired({"a": 0.0, "b": 0.2, "c": 0.5}, {"a": 0.3, "b": 0.2, "c": 0.4})
    assert (p.tasks, p.improved, p.regressed) == (3, 1, 1)
    assert p.mean == pytest.approx(0.2 / 3)
    assert p.median == 0.0
    assert p.low <= p.mean <= p.high
    assert -0.1 <= p.low < p.high <= 0.3


def test_paired_uses_only_tasks_scored_in_both_runs():
    p = paired({"a": 0.1, "b": 0.2}, {"b": 0.5, "c": 0.9})
    assert (p.tasks, p.mean, p.low, p.high) == (1, pytest.approx(0.3), pytest.approx(0.3), pytest.approx(0.3))


def test_paired_is_repeatable():
    a = {str(n): n / 20 for n in range(12)}
    b = {str(n): (n * 7 % 12) / 20 for n in range(12)}
    assert paired(a, b) == paired(a, b)
    assert paired(a, b) == paired(a, b, seed=0)


def test_no_shared_task_no_comparison():
    assert paired({"a": 1.0}, {"b": 1.0}) is None


def test_every_dev_task_has_a_discipline():
    disciplines = SPLITS["disciplines"]
    assert len(disciplines) == 29
    counts = {name: list(disciplines.values()).count(name) for name in HIDDEN_MIX}
    assert counts == {"Structural": 4, "Civil": 9, "Electrical": 9, "Mechanical": 7}
    assert set(SPLITS["mini_suite"]) | set(SPLITS["held_out"]) <= set(disciplines)
