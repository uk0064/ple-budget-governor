"""Pure-Python packages of the harness's own bundle, put into a task container whose Python lacks them.

A task container may have Python 3 without the libraries the model's scripts need (openpyxl for a workbook).
The harness has them installed. Each one whose files are all Python or data, whose dependencies are too, and
whose `Requires-Python` admits the container's version goes into one folder in the container with those
dependencies: when the container has pip, as wheels written with `write_file` and installed offline into that
folder; otherwise, or when pip fails, unpacked there from one archive. The model's scripts put the folder on
their path; a deliverable a grader runs must not rely on it. A package with compiled parts is never copied: it
would not load on another machine.
"""

import base64
import hashlib
import importlib.metadata as md
import io
import re
import secrets
import shlex
import tarfile
import zipfile
from pathlib import PurePosixPath

DEST = "/tmp/ple-site"
TIMEOUT_SEC = 60
MAX_BYTES = 20_000_000  # the packed files, before compression
BINARY = (".so", ".pyd", ".dylib", ".dll", ".exe")
_NAME = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_CLAUSE = re.compile(r"\s*(~=|==|!=|<=|>=|<|>)\s*([0-9][0-9.]*)(\.\*)?\s*")
_UNPACK = """
import base64, io, sys, tarfile
data = io.BytesIO(base64.b64decode(sys.stdin.read()))
with tarfile.open(fileobj=data, mode="r:gz") as tar:
    kw = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    tar.extractall(sys.argv[1], **kw)
"""
_IMPORTS = """
import importlib, sys
sys.path.insert(0, sys.argv[1])
for name in sys.argv[2].split(","):
    try:
        importlib.import_module(name)
        print("ok " + name)
    except Exception as exc:
        print("no " + name + ": " + type(exc).__name__)
"""


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", text)[:3])


def admits(spec: str | None, python: str) -> bool:
    """Whether a `Requires-Python` specifier admits the Python version `python`; one it cannot read admits."""
    have = _version(python)
    for clause in (spec or "").split(","):
        if not clause.strip():
            continue
        m = _CLAUSE.fullmatch(clause)
        if m is None:
            continue
        op, want, wild = m.group(1), _version(m.group(2)), m.group(3)
        if wild:
            same = have[: len(want)] == want
            if (op == "==" and not same) or (op == "!=" and same):
                return False
            continue
        size = max(len(want), 2)
        a, b = (have + (0,) * size)[:size], (want + (0,) * size)[:size]
        ok = {
            "==": a == b,
            "!=": a != b,
            "<=": a <= b,
            ">=": a >= b,
            "<": a < b,
            ">": a > b,
            "~=": a >= b and have[: len(want) - 1] == want[: len(want) - 1],
        }[op]
        if not ok:
            return False
    return True


def _pure(dist) -> bool:
    files = dist.files
    return files is not None and not any(str(f).lower().endswith(BINARY) or ".so." in str(f) for f in files)


def _closure(name: str, python: str, seen: dict[str, object]) -> bool:
    """Adds the distribution `name` and its required dependencies to `seen`; False when one cannot be copied."""
    try:
        dist = md.distribution(name)
    except md.PackageNotFoundError:
        return False
    key = dist.metadata["Name"].lower()
    if key in seen:
        return True
    if not _pure(dist) or not admits(dist.metadata.get("Requires-Python"), python):
        return False
    seen[key] = dist
    for requirement in dist.requires or []:
        spec, _, marker = requirement.partition(";")
        if "extra" in marker:
            continue
        m = _NAME.match(spec)
        if m is None:
            continue
        if not _closure(m.group(1), python, seen) and not marker.strip():
            return False  # a dependency that applies everywhere and cannot be copied
    return True


def plan(modules: list[str], python: str) -> tuple[list[str], dict[str, object]]:
    """The modules that can be copied, and the distributions to copy for them."""
    owners = md.packages_distributions()
    chosen: list[str] = []
    dists: dict[str, object] = {}
    for module in modules:
        for name in owners.get(module, [])[:1]:
            trial = dict(dists)
            if _closure(name, python, trial):
                chosen.append(module)
                dists = trial
    return chosen, dists


def _dist_files(dist) -> dict[str, bytes]:
    """One distribution's files, as paths in site-packages; bytecode and anything outside it left out."""
    found: dict[str, bytes] = {}
    for f in dist.files or []:
        rel = PurePosixPath(str(f))
        if ".." in rel.parts or "__pycache__" in rel.parts or rel.suffix == ".pyc":
            continue
        found[str(rel)] = dist.locate_file(f).read_bytes()
    return found


def files(dists: dict[str, object]) -> dict[str, bytes]:
    """The files of the distributions, as paths in site-packages; bytecode and anything outside it left out."""
    found: dict[str, bytes] = {}
    for dist in dists.values():
        found.update(_dist_files(dist))
        if sum(len(data) for data in found.values()) > MAX_BYTES:
            raise ValueError(f"the packages exceed {MAX_BYTES} bytes")
    return found


_INSTALL_ONLY = ("RECORD", "INSTALLER", "REQUESTED", "direct_url.json", "WHEEL")


def wheel(dist) -> tuple[str, bytes]:
    """(file name, bytes) of a pure-Python wheel built from an installed distribution's files, with its WHEEL
    and RECORD written afresh."""
    name, version = re.sub(r"[-_.]+", "_", dist.metadata["Name"]), dist.version
    entries: dict[str, bytes] = {}
    info = f"{name}-{version}.dist-info"
    for rel, data in _dist_files(dist).items():
        top, _, rest = rel.partition("/")
        if top.endswith(".dist-info"):
            info = top
            if rest in _INSTALL_ONLY:
                continue
        entries[rel] = data
    entries[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: ple\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    record = ""
    for rel, data in entries.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record += f"{rel},sha256={digest},{len(data)}\n"
    entries[f"{info}/RECORD"] = (record + f"{info}/RECORD,,\n").encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, data in entries.items():
            z.writestr(rel, data)
    return f"{name}-{version}-py3-none-any.whl", buffer.getvalue()


async def _pip_install(c, dists: dict[str, object], to: str) -> bool:
    """Installs the distributions offline into `to` from wheels written into the container; False when the
    container has no pip or the install fails."""
    has = await c.exec("python3 -m pip --version >/dev/null 2>&1 && echo ple-pip", TIMEOUT_SEC)
    if "ple-pip" not in str(has.get("output") or ""):
        return False
    folder = str(PurePosixPath(to).parent / f".ple-wheels-{secrets.token_hex(4)}")  # beside `to`, removed after
    paths = []
    try:
        if sum(len(data) for data in files(dists).values()) > MAX_BYTES:
            return False
        for dist in dists.values():
            name, data = wheel(dist)
            written = await c.write_file(f"{folder}/{name}", data, False)
            if isinstance(written, dict) and not written.get("ok", True):
                return False
            paths.append(f"{folder}/{name}")
        command = (
            "python3 -m pip install --no-index --no-deps --no-compile --disable-pip-version-check --quiet"
            f" --target {shlex.quote(to)} " + " ".join(shlex.quote(p) for p in paths)
        )
        return (await c.exec(command, TIMEOUT_SEC)).get("exit_code") == 0
    finally:
        await c.exec(f"rm -rf {shlex.quote(folder)}", TIMEOUT_SEC)


def _pack(found: dict[str, bytes]) -> str:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for rel, data in sorted(found.items()):
            info = tarfile.TarInfo(rel)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            tar.addfile(info, io.BytesIO(data))
    return base64.encodebytes(buffer.getvalue()).decode("ascii").strip()


async def upload(c, missing: list[str], python: str, to: str = DEST) -> list[str]:
    """Copies the missing modules that can be copied into `to` in the container; the ones that then import."""
    chosen, dists = plan(missing, python)
    if not chosen:
        return []
    if not await _pip_install(c, dists, to):
        unpack = f"python3 -c {shlex.quote(_UNPACK)} {shlex.quote(to)} <<'PLE_SITE'\n{_pack(files(dists))}\nPLE_SITE"
        result = await c.exec(unpack, TIMEOUT_SEC)
        if result.get("exit_code") != 0:
            return []
    check = f"python3 -c {shlex.quote(_IMPORTS)} {shlex.quote(to)} {shlex.quote(','.join(chosen))}"
    result = await c.exec(check, TIMEOUT_SEC)
    return [m for m in chosen if f"ok {m}" in str(result.get("output") or "").splitlines()]


def note(names: list[str] | tuple[str, ...], to: str = DEST) -> str:
    """The line that tells the model how to import the copied packages; empty when none was copied."""
    if not names:
        return ""
    return (
        f"Python packages the container lacked were put in {to}: {', '.join(names)}. Your own scripts can import"
        f" them after `sys.path.insert(0, '{to}')`, or with `PYTHONPATH={to}` before the command; a deliverable"
        " that a grader runs must not import them, since the grader's run does not have that folder."
    )
