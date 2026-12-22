"""What the solvers share: the log each call appends one JSON line to, beside the uploaded packages."""

from __future__ import annotations

import json
import os
import time

LOG = os.environ.get("PLE_SOLVERS_LOG") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "solvers.jsonl"
)


quiet = False  # set while the self-test runs


def log(entry: dict) -> None:
    if quiet:
        return
    try:
        os.makedirs(os.path.dirname(LOG) or ".", exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({**entry, "time": round(time.time(), 3)}, default=str) + "\n")
    except OSError:
        pass
