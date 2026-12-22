import pytest

from ple.switches import SWITCHES, enabled, unknown_off


def test_everything_on_by_default():
    assert all(enabled(n, {}) for n in SWITCHES)


def test_ple_off_turns_named_switches_off():
    env = {"PLE_OFF": " Issue , nudge"}
    assert not enabled("issue", env)
    assert not enabled("nudge", env)
    assert enabled("guard", env)


def test_unknown_switch_name_is_a_programming_error():
    with pytest.raises(ValueError):
        enabled("no-such-switch", {})


def test_unknown_names_in_ple_off_are_reported():
    assert unknown_off({"PLE_OFF": "audit,stubz"}) == ["stubz"]


def test_the_budget_and_measurement_switches_exist():
    assert {"states", "cache", "probe", "trace"} <= set(SWITCHES)


def test_the_standstill_switch_exists():
    assert "standstill" in SWITCHES


def test_the_switches_for_the_records_two_later_changes_exist():
    assert {"resolve", "shortnote"} <= set(SWITCHES)
