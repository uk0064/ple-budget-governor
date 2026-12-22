"""Cost of model calls at the competition's fixed list prices (US$ per million tokens)."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cached: float | None  # None: cache reads are billed at the input price


PRICES: dict[str, Price] = {
    "gemini-4-neon": Price(3.00, 15.00, 0.15),
    "gemini-4-hydrogen": Price(1.50, 7.50, 0.075),
    "gemini-3.8-flash": Price(1.50, 7.50, 0.15),
    "gemini-4-carbon": Price(4.00, 20.00, 0.20),
    "gemini-4-argon": Price(4.00, 20.00, 0.20),
    "claude-opus-5-5": Price(4.00, 20.00, 0.20),
    "gemini-3.1-pro-preview": Price(2.00, 12.00, 0.20),
    "glm-5.2": Price(1.40, 4.40, 0.14),
    "gpt-oss-120b": Price(0.09, 0.36, None),
    "gemma-4-26b": Price(0.15, 0.60, 0.015),
    "llama-4-maverick": Price(0.35, 1.15, None),
}


def model_key(name: str) -> str:
    """Returns the price-table key for a model name such as `google-cloud/gemini-4-neon`."""
    return name.rsplit("/", 1)[-1].lower()


def call_cost(model: str, input_tokens: int, output_tokens: int, cache_read_tokens: int = 0) -> float:
    """Returns the US$ cost of one model call.

    `input_tokens` includes cache reads, as usage reports count them; raises KeyError for an unknown model.
    """
    price = PRICES[model_key(model)]
    cached_price = price.input if price.cached is None else price.cached
    uncached = input_tokens - cache_read_tokens
    return (uncached * price.input + cache_read_tokens * cached_price + output_tokens * price.output) / 1_000_000


def cost_summary(usages: Iterable[dict]) -> dict:
    """Sums tokens and US$ over usage reports shaped like the protocol's `usage` message.

    A model missing from the price table never aborts the summary: its name goes in `unpriced_models`, and
    `usd` is None, because a total that leaves out some calls would read as complete.
    """
    summary = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "usd": 0.0}
    unpriced: set[str] = set()
    for usage in usages:
        tokens = {key: usage.get(key) or 0 for key in ("input_tokens", "output_tokens", "cache_read_tokens")}
        summary["calls"] += 1
        for key, value in tokens.items():
            summary[key] += value
        model = usage.get("model") or ""
        try:
            summary["usd"] += call_cost(model, **tokens)
        except KeyError:
            unpriced.add(model)
    if unpriced:
        summary["usd"] = None
    summary["unpriced_models"] = sorted(unpriced)
    return summary
