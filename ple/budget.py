"""A per-task spend cap in US$, counted from usage reports at the competition's fixed prices."""

import os
import sys
from collections.abc import Mapping

from ple.pricing import PRICES, call_cost, model_key
from ple.switches import enabled

DEFAULT_CAPS_USD = {"gemini-4-neon": 10.0, "gemini-3.8-flash": 2.75, "gpt-oss-120b": 0.20}
WRAP_UP_SHARE = 0.9  # the rest pays for the closing summary
MOST_USD = 100.0  # a larger TOKEN_BUDGET is a token count set by mistake, not dollars


def _say(message: str) -> None:
    print(f"ple: {message}", file=sys.stderr, flush=True)


def limit_for(model: str, environ: Mapping[str, str] | None = None) -> float | None:
    """The task's cap in US$: TOKEN_BUDGET if set (0 means no cap), else the model's default; None means no cap."""
    env = os.environ if environ is None else environ
    if not enabled("budget", env):
        return None
    default = DEFAULT_CAPS_USD.get(model_key(model))
    setting = env.get("TOKEN_BUDGET", "").strip()
    if not setting:
        return default
    try:
        limit = float(setting.removeprefix("$"))
    except ValueError:
        _say(f"TOKEN_BUDGET={setting!r} is not a dollar amount; using the default cap {default}")
        return default
    if limit > MOST_USD:
        _say(f"TOKEN_BUDGET={setting!r} is over ${MOST_USD:.0f}; it counts US$, so using the default cap {default}")
        return default
    return limit if limit > 0 else None


class Spend:
    """What a task has spent on model calls so far, against its cap."""

    def __init__(self, model: str, limit_usd: float | None):
        self.model = model
        self.limit_usd = limit_usd
        self.spent_usd = 0.0
        self.priced = model_key(model) in PRICES
        if limit_usd is not None and not self.priced:
            _say(f"no price for {model}; its spend is not capped")

    def add(self, prompt_tokens: int, completion_tokens: int, cached_tokens: int) -> None:
        """Counts one call; prompt_tokens include the cached ones, as usage reports count them."""
        if self.priced:
            self.spent_usd += call_cost(self.model, prompt_tokens, completion_tokens, cached_tokens)

    def add_estimate(self, prompt_tokens: int) -> None:
        """Counts a call that reported no usage, from the estimated prompt size at the input price."""
        self.add(prompt_tokens, 0, 0)

    def exhausted(self) -> bool:
        """Whether the task should wrap up now; never for a model without a price or a task without a cap."""
        return self.priced and self.limit_usd is not None and self.spent_usd >= WRAP_UP_SHARE * self.limit_usd
