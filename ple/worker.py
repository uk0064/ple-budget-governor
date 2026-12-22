"""Worker child: caps its own memory, runs one function, and prints the result as JSON.

Usage: python -m ple.worker <memory_mb>, with {"target": "pkg.mod:func", "args": {...}} on stdin.
"""

import resource
import sys


def _cap_memory(memory_mb: int) -> None:
    cap = memory_mb * 1024 * 1024
    try:
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    except (ValueError, OSError):
        pass  # macOS refuses RLIMIT_AS; Linux enforces it


def main() -> None:
    _cap_memory(int(sys.argv[1]))

    # Imported only after the memory cap is in place.
    import importlib
    import json
    import os

    # The result goes to the original stdout; anything the target (or its children) prints goes to stderr.
    result_fd = os.dup(1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    try:
        request = json.loads(sys.stdin.read())
        module_name, _, function_name = request["target"].partition(":")
        function = getattr(importlib.import_module(module_name), function_name)
        reply = {"ok": True, "value": function(**request.get("args", {}))}
    except MemoryError:
        reply = {"ok": False, "error": "memory"}
    except Exception as exc:  # noqa: BLE001 - every failure is reported to the parent
        reply = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]}
    try:
        text = json.dumps(reply)
    except (TypeError, ValueError) as exc:
        text = json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]})
    with os.fdopen(result_fd, "w") as out:
        out.write(text)


if __name__ == "__main__":
    main()
