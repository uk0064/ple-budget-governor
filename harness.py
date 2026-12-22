"""Alternate entry point for the harness.

The competition page lists both `serve.py` and `harness.py` at the repo root, while `submission.yaml` starts
`serve.py`. This file serves exactly the same handler, so either name runs the same harness.
"""

import taskbridge
from serve import solve

__all__ = ["solve"]

if __name__ == "__main__":
    taskbridge.run(solve)
