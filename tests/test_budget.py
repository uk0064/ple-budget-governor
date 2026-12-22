import pytest

from ple.budget import Spend, limit_for


def test_spend_wraps_up_at_ninety_percent_of_the_cap():
    s = Spend("gemini-4-neon", 10.0)
    s.add(0, 599_000, 0)
    assert not s.exhausted()  # $8.985
    s.add(0, 1_000, 0)
    assert s.exhausted()  # $9.000


def test_token_budget_setting_overrides_defaults():
    assert limit_for("gemini-4-neon", {}) == 10.0
    assert limit_for("gemini-4-neon", {"TOKEN_BUDGET": "4"}) == 4.0
    assert limit_for("gemini-4-neon", {"TOKEN_BUDGET": "0"}) is None
    assert limit_for("gemini-3.8-flash", {}) == 2.75
    assert limit_for("gemini-4-hydrogen", {}) is None
    assert limit_for("gemini-4-neon", {"PLE_OFF": "budget"}) is None


def test_missing_usage_is_estimated_not_free():
    s = Spend("gemini-4-neon", 10.0)
    s.add_estimate(1_000_000)
    assert s.spent_usd == pytest.approx(3.0)


def test_unknown_model_is_never_capped():
    s = Spend("some-local-model", 0.01)
    s.add(10**9, 10**9, 0)
    assert not s.exhausted()


def test_a_token_count_in_token_budget_is_not_taken_as_dollars(capsys):
    assert limit_for("gemini-4-neon", {"TOKEN_BUDGET": "2000000"}) == 10.0
    assert "TOKEN_BUDGET" in capsys.readouterr().err
    assert limit_for("gemini-4-neon", {"TOKEN_BUDGET": "100"}) == 100.0
