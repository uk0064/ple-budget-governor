"""Executable deliverables in the task container: whether a Python deliverable compiles with the container's own
Python and whether the modules it imports can be found there.

One exec per check. It runs no deliverable code: the file is compiled with compile() (which writes no .pyc), and
each module is looked up with importlib.util.find_spec, which finds a top-level module without importing it. The
deliverable's own folder is searched first, so a helper module beside it counts as found.
"""

from __future__ import annotations

import ast
import posixpath
import shlex
import sys

import taskbridge

TIMEOUT_SEC = 60
MAX_MODULES = 40
_SCRIPT = r"""
import importlib.util, sys
path = sys.argv[1]
sys.path.insert(0, sys.argv[2])
try:
    with open(path, "rb") as f:
        compile(f.read(), path, "exec", dont_inherit=True)
except SyntaxError as e:
    print("syntax\t%d.%d\t%s\t%s" % (sys.version_info[0], sys.version_info[1], e.lineno, e.msg))
except Exception as e:
    print("unread\t%s" % e)
for name in sys.argv[3:]:
    try:
        found = importlib.util.find_spec(name) is not None
    except Exception:
        found = False
    if not found:
        print("missing\t" + name)
"""
_OPTIONAL = frozenset(("ImportError", "ModuleNotFoundError", "Exception", "BaseException"))


def _guarded(handlers: list[ast.ExceptHandler]) -> bool:
    """Whether a try statement's handlers catch a failed import, so the imports in its body are optional."""
    for h in handlers:
        if h.type is None:
            return True
        names = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
        if any(isinstance(n, ast.Name) and n.id in _OPTIONAL for n in names):
            return True
    return False


def needed(text: str, beside: set[str]) -> list[str]:
    """The top-level names of the modules a Python deliverable imports, in order of first use, without standard
    modules, relative imports, modules named in `beside` and imports a try statement guards. Empty when the text
    does not parse: the round trip reports that."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    optional: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and _guarded(node.handlers):
            optional.update(id(n) for stmt in node.body for n in ast.walk(stmt))
    found: list[str] = []
    for node in ast.walk(tree):
        if id(node) in optional:
            continue
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if top in sys.stdlib_module_names or top == "__future__" or top in beside or top in found:
                continue
            found.append(top)
    return sorted(found, key=lambda m: _first_line(tree, m))[:MAX_MODULES]


def _first_line(tree: ast.AST, module: str) -> int:
    lines = [
        n.lineno
        for n in ast.walk(tree)
        if (isinstance(n, ast.Import) and any(a.name.split(".")[0] == module for a in n.names))
        or (isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] == module)
    ]
    return min(lines, default=0)


async def check(session, path: str, text: str, python: str = "python3") -> list[str]:
    """Findings for the Python deliverable at `path` (its text is `text`): a compile error on the container's
    Python, and the modules the container cannot find. Empty when all is well, when the text does not parse
    here (the round trip reports that), or when the container's Python cannot be run."""
    try:
        ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    modules = needed(text, beside=set())
    folder = posixpath.dirname(path) or "."
    command = " ".join(shlex.quote(a) for a in (python, "-c", _SCRIPT, path, folder, *modules)) + " 2>/dev/null"
    try:
        result = await session.exec(command, TIMEOUT_SEC)
    except taskbridge.Cancelled:
        raise
    except Exception:  # noqa: BLE001 - without an answer there is nothing to report
        return []
    if result.get("exit_code") != 0:
        return []
    findings, missing = [], []
    for line in str(result.get("output") or "").splitlines():
        kind, _, rest = line.partition("\t")
        if kind == "syntax":
            version, lineno, msg = (rest.split("\t") + ["", ""])[:3]
            findings.append(f"{path} does not compile on the task container's Python {version}: line {lineno}: {msg}")
        elif kind == "missing" and rest in modules:
            missing.append(rest)
    if missing:
        findings.append(f"{path} imports {', '.join(missing)}, which the task container's python3 cannot find")
    return findings
