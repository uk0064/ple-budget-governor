"""Cost of model calls at the competition's fixed list prices."""

import pytest

from ple.pricing import call_cost, cost_summary, model_key


def test_model_key_strips_provider_prefix():
    assert model_key("google-cloud/gemini-4-neon") == "gemini-4-neon"
    assert model_key("Gemini-4-Neon") == "gemini-4-neon"


def test_neon_uncached():
    assert call_cost("gemini-4-neon", 1_000_000, 1_000_000) == pytest.approx(18.0)


def test_neon_cached_share_of_input():
    # input_tokens includes cache reads: 200k uncached at $3, 800k cached at $0.15
    assert call_cost("gemini-4-neon", 1_000_000, 0, 800_000) == pytest.approx(0.72)


def test_model_without_cached_price_pays_input_price():
    assert call_cost("gpt-oss-120b", 1_000_000, 0, 500_000) == pytest.approx(0.09)


def test_unknown_model_raises():
    with pytest.raises(KeyError):
        call_cost("mystery-model", 1, 1)


def test_cost_summary_sums_usage_messages():
    rows = [
        {
            "type": "usage",
            "model": "gemini-3.8-flash",
            "input_tokens": 1_000_000,
            "output_tokens": 0,
            "cache_read_tokens": 0,
        },
    ] * 2
    assert cost_summary(rows) == {
        "calls": 2,
        "input_tokens": 2_000_000,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "usd": pytest.approx(3.0),
        "unpriced_models": [],
    }


def test_cost_summary_flags_unpriced_models_instead_of_failing():
    rows = [
        {"model": "gemini-4-neon", "input_tokens": 100, "output_tokens": 20, "cache_read_tokens": 0},
        {"model": "", "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0},
        {"model": "gemini-4-neon-001", "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0},
    ]
    summary = cost_summary(rows)
    assert summary["calls"] == 3 and summary["input_tokens"] == 120
    assert summary["usd"] is None
    assert summary["unpriced_models"] == ["", "gemini-4-neon-001"]
