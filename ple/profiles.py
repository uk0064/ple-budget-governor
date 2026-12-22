"""Measured model capabilities, so the harness never sends a setting the model is known to reject."""

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from ple.pricing import model_key
from ple.switches import enabled

EFFORT_ORDER = ("low", "medium", "high", "xhigh", "max")
DEFAULT_PATH = Path(__file__).with_name("profiles.json")


@dataclass(frozen=True)
class Profile:
    effort_levels: dict[str, str]  # level -> "ok", "rejected: ..." or "unknown: ..."
    token_limit_param: str | None
    max_output_tokens: int | None
    context_window: int | None
    image_input: bool | None = None  # None: not measured
    rejects: frozenset[str] = frozenset()  # request parameters the model refuses with a 400: never sent
    unset_effort: str | None = None  # the level the endpoint runs a request at when it names none


@dataclass(frozen=True)
class Settings:
    effort: str | None  # None: send no effort at all
    token_limit: str
    output_ceiling: int
    context_window: int | None


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"not a positive whole number: {value!r}")
    return value


def _parse(entry: object) -> Profile:
    if not isinstance(entry, dict):
        raise TypeError("entry is not an object")
    levels = entry.get("effort_levels") or {}
    if not isinstance(levels, dict) or not all(isinstance(v, str) for v in levels.values()):
        raise ValueError("effort_levels is not a map of verdicts")
    param = entry.get("token_limit_param")
    if param not in (None, "max_completion_tokens", "max_tokens"):
        raise ValueError(f"unknown token_limit_param {param!r}")
    images = entry.get("image_input")
    if images not in (None, True, False):
        raise ValueError(f"image_input is not true, false or null: {images!r}")
    rejects = entry.get("rejects") or []
    if not isinstance(rejects, list) or not set(rejects) <= set(REJECTABLE):
        raise ValueError(f"rejects names a parameter other than {', '.join(REJECTABLE)}: {rejects!r}")
    unset = entry.get("unset_effort")
    if unset is not None and unset not in EFFORT_ORDER:
        raise ValueError(f"unknown unset_effort {unset!r}")
    return Profile(
        levels,
        param,
        _optional_int(entry.get("max_output_tokens")),
        _optional_int(entry.get("context_window")),
        images,
        frozenset(rejects),
        unset,
    )


def load(model: str, path: str | None = None) -> Profile | None:
    """The model's profile, or None (said once on stderr) when the file or the entry is missing or malformed."""
    path = path or os.environ.get("PLE_PROFILES") or str(DEFAULT_PATH)
    try:
        profiles = json.loads(Path(path).read_text())
        key = model_key(model)
        family = [k for k in profiles if k.endswith("*") and key.startswith(k[:-1])]
        entry = profiles.get(model, profiles.get(key, profiles[max(family, key=len)] if family else None))
        if entry is None:
            raise LookupError(f"no entry in {path}")
        return _parse(entry)
    except (OSError, ValueError, TypeError, LookupError, AttributeError) as exc:
        print(f"ple: no usable profile for {model} ({exc}); using the sample's settings", file=sys.stderr, flush=True)
        return None


REJECTABLE = ("temperature", "top_p", "thinking_budget", "forced_tool_choice", "reasoning_effort")
_BUDGET_KEYS = ("thinking_budget", "budget_tokens", "thinking")


def allowed(profile: Profile | None, params: dict) -> dict:
    """`params` without the ones the profile says the model refuses: a request it marks invalid is never sent."""
    if profile is None or not profile.rejects:
        return dict(params)
    out = {}
    for key, value in params.items():
        if key in profile.rejects:
            continue
        budget = key != "thinking" or (isinstance(value, dict) and "budget_tokens" in value)
        if "thinking_budget" in profile.rejects and key in _BUDGET_KEYS and budget:
            continue
        if "forced_tool_choice" in profile.rejects and key == "tool_choice" and value not in ("auto", "none"):
            continue
        out[key] = value
    return out


def _effort(levels: dict[str, str], wanted: str) -> str | None:
    if not levels.get(wanted, "").startswith("rejected") or wanted not in EFFORT_ORDER:
        return wanted
    below = EFFORT_ORDER[: EFFORT_ORDER.index(wanted)]
    return next((level for level in reversed(below) if levels.get(level) == "ok"), None)


def _runs_higher_unset(profile: Profile, level: str | None) -> bool:
    """Whether naming `level` would lower the model: its endpoint runs a request that names no level above it.

    A level the run names itself (`REASONING_EFFORT`) is always sent.
    """
    if os.environ.get("REASONING_EFFORT") or profile.unset_effort is None or level not in EFFORT_ORDER:
        return False
    return EFFORT_ORDER.index(profile.unset_effort) > EFFORT_ORDER.index(level)


def settings_for(
    model: str, effort: str, output_ceiling: int, path: str | None = None, *, compact_at: int | None = None
) -> Settings | None:
    """Request settings from the model's profile; None leaves the sample's own settings in place.

    The context window is passed on only when knowing it cannot raise the compaction point above `compact_at`:
    the sample compacts at no less than a quarter of a known window, which for a large window is later than
    the configured point.
    """
    if not enabled("profile"):
        return None
    profile = load(model, path)
    if profile is None:
        return None
    ceiling = min(output_ceiling, profile.max_output_tokens) if profile.max_output_tokens else output_ceiling
    window = profile.context_window
    if window and compact_at is not None and window // 4 > compact_at:
        window = None
    level = None if "reasoning_effort" in profile.rejects else _effort(profile.effort_levels, effort)
    if _runs_higher_unset(profile, level):
        level = None
    return Settings(level, profile.token_limit_param or "max_completion_tokens", ceiling, window)
