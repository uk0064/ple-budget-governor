"""The Python packages uploaded to the task container for the model's own scripts.

`ple_checks` runs engineering checks and logs each result, which the harness reads back; `ple_solvers` routes
services and sizes conductors. Both are stdlib only and run on the container's own Python 3.9 or later.
"""

import base64
import io
import json
import os
import shlex
import tarfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ple.container import Container
from ple.switches import enabled

SOURCE = Path(__file__).resolve().parent.parent / "toolbelt"
HARNESS = Path(__file__).resolve().parent
DEST = "/tmp/ple-tools"
# harness modules uploaded inside a package, so its checks read units and limits as the harness does
PORTABLE = {"ple_checks": ("units.py", "limits.py")}
TIMEOUT_SEC = 60
MAX_DETAIL = 300
PACKAGES = (("checks", "ple_checks"), ("solvers", "ple_solvers"))

# Runs in the task container: unpacks the packages (a gzipped tar in base64 on stdin) into the folder argv[1].
_UNPACK = """
import base64, io, sys, tarfile
data = io.BytesIO(base64.b64decode(sys.stdin.read()))
with tarfile.open(fileobj=data, mode="r:gz") as tar:
    kw = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    tar.extractall(sys.argv[1], **kw)
"""

# Runs in the task container: imports each package and runs its self-test; prints one JSON line.
_SELFTEST = """
import importlib, json, sys
sys.path.insert(0, sys.argv[1])
wrong = []
if sys.version_info < (3, 9):
    wrong.append("Python %d.%d is older than 3.9" % sys.version_info[:2])
else:
    for name in sys.argv[2].split(","):
        try:
            wrong += ["%s: %s" % (name, w) for w in importlib.import_module(name).selftest()]
        except Exception as exc:
            wrong.append("%s: %s: %s" % (name, type(exc).__name__, exc))
print(json.dumps({"wrong": wrong}))
"""


@dataclass(frozen=True)
class Ready:
    ok: bool
    detail: str
    names: tuple[str, ...] = ()  # the packages whose self-test passed


def dest() -> str:
    """Where the packages go in the container: PLE_TOOLS_DIR, or /tmp/ple-tools."""
    return os.environ.get("PLE_TOOLS_DIR") or DEST


def packages(environ: Mapping[str, str] | None = None) -> list[str]:
    """The packages whose switch is on."""
    return [name for switch, name in PACKAGES if enabled(switch, environ)]


def _portable(source: str) -> str:
    """A harness module as it runs inside a package on Python 3.9: relative imports, no `zip(strict=)`, and
    annotations left unevaluated."""
    source = source.replace("from ple.units import", "from .units import").replace(", strict=True", "")
    if "from __future__ import annotations" not in source:
        source = "from __future__ import annotations\n" + source
    return source


def files(names: list[str]) -> dict[str, bytes]:
    """Each package's source files, by their path below the upload folder."""
    found = {}
    for name in names:
        found.update({f"{name}/{path.name}": path.read_bytes() for path in sorted((SOURCE / name).glob("*.py"))})
        for module in PORTABLE.get(name, ()):
            found[f"{name}/{module}"] = _portable((HARNESS / module).read_text()).encode()
    return found


def _pack(found: dict[str, bytes]) -> str:
    """The files as a gzipped tar in base64, in lines of 76 characters."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for rel, data in sorted(found.items()):
            info = tarfile.TarInfo(rel)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            tar.addfile(info, io.BytesIO(data))
    return base64.encodebytes(buffer.getvalue()).decode("ascii").strip()


def _clip(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_DETAIL else text[: MAX_DETAIL - 3] + "..."


async def upload(c: Container, names: list[str], to: str | None = None) -> Ready:
    """Writes the packages to `to` (by default `dest()`) in the container and runs their self-tests there; a
    package whose self-test fails is left out of the ones ready."""
    if not names:
        return Ready(False, "no packages")
    to = to or dest()
    unpack = f"python3 -c {shlex.quote(_UNPACK)} {shlex.quote(to)} <<'PLE_TOOLS'\n{_pack(files(names))}\nPLE_TOOLS"
    result = await c.exec(unpack, TIMEOUT_SEC)
    if result.get("exit_code") != 0:
        return Ready(False, _clip(f"upload failed (exit {result.get('exit_code')}): {result.get('output') or ''}"))
    command = f"python3 -c {shlex.quote(_SELFTEST)} {shlex.quote(to)} {shlex.quote(','.join(names))}"
    result = await c.exec(command, TIMEOUT_SEC)
    output = str(result.get("output") or "")
    if result.get("exit_code") != 0:
        return Ready(False, _clip(f"self-test failed (exit {result.get('exit_code')}): {output}"))
    try:
        wrong = json.loads(output.strip().splitlines()[-1])["wrong"]
    except (ValueError, KeyError, IndexError, TypeError):
        return Ready(False, _clip(f"self-test gave no result: {output}"))
    wrong = [str(w) for w in wrong]
    if any(not w.startswith(tuple(f"{n}: " for n in names)) for w in wrong):
        ready = []  # a failure no package owns, such as an old Python
    else:
        ready = [n for n in names if not any(w.startswith(f"{n}: ") for w in wrong)]
    failed = "self-test failed: " + "; ".join(wrong) if wrong else ""
    detail = "; ".join(p for p in (f"{', '.join(ready)} ready" if ready else "", failed) if p)
    return Ready(bool(ready), _clip(detail), tuple(ready))


def note(names: list[str] | tuple[str, ...], to: str | None = None) -> str:
    """The lines that tell the model how to use the uploaded packages; empty when none is uploaded."""
    if not names:
        return ""
    to = to or dest()
    lines = [f"Python helpers are installed for your scripts: `import sys; sys.path.insert(0, {to!r})`, then:"]
    if "ple_checks" in names:
        lines.append(
            "- `from ple_checks import compare, clearance, clashes, separation, loads_served, voltage_drop,"
            " ampacity, reconcile_counts, schedule_matches`: each returns passed, detail and margin, and is logged"
            " so the harness sees it"
            + ('; pass rid="R3" to check a recorded requirement' if enabled("reqs") else "")
            + '. `compare("2.8 %", "<= 3 %")` reads units and limits'
            + (" as the requirement tool does." if enabled("reqs") else ".")
            + (
                ' When you refine a design, log each pass with `objective("cost", 1234.5, sense="min")`.'
                if enabled("plateau")
                else ""
            )
        )
    if "ple_solvers" in names:
        lines.append(
            "- `from ple_solvers import route, route_many, steiner, size_conductor, conduit_size, conductors, hvac,"
            " fire`: orthogonal 3D routing with clearances, separations and bend costs, one tree joining many"
            " terminals (steiner), conductor and conduit sizing from tables you cite, conductor areas and DC"
            " resistance computed from the wire gauge, cooling airflow and chilled-water flow, and sprinkler flow"
            " and Hazen-Williams friction loss."
        )
    lines.append("Run help() on any of them for its arguments.")
    return "\n".join(lines)
