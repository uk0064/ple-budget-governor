"""What the task container offers, asked once at intake: its Python, the libraries and command-line tools a
deliverable is likely to need, and the files the task shipped.

The model gets the answer in its first message, so it does not spend its first calls finding out.
"""

import dataclasses
import json
import shlex
from dataclasses import dataclass

import taskbridge
from ple.container import TEMP_MARK, Container
from ple.switches import enabled

MODULES = (
    "openpyxl",
    "docx",
    "pptx",
    "reportlab",
    "fitz",
    "pdfplumber",
    "pypdf",
    "ezdxf",
    "ifcopenshell",
    "numpy",
    "scipy",
    "pandas",
    "matplotlib",
    "shapely",
    "networkx",
    "pint",
)
TOOLS = ("libreoffice", "soffice", "pdftotext", "pdftoppm", "tesseract", "zip", "unzip", "git")
MAX_FILES = 120
MAX_NOTE_CHARS = 5_000
TIMEOUT_SEC = 20
DEPTH = 6  # folders below the workdir that are entered
SCAN_MAX = 20_000  # files counted before the walk stops
OS_RELEASE = "/etc/os-release"  # the distribution's own name for itself, read before the kernel's

# Runs in the task container, on whatever Python 3 it has.
_SCRIPT = """
import importlib.util, json, os, platform, shutil, sys
root, mods, tools, mark = sys.argv[1], sys.argv[2].split(","), sys.argv[3].split(","), sys.argv[4]
limit, depth, scan = int(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7])
def system():
    try:
        with open(sys.argv[8]) as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    name = line.split("=", 1)[1].strip().strip(chr(34) + chr(39))
                    if name:
                        return name
    except Exception:
        pass
    return (platform.system() + " " + platform.release()).strip()
def has(name):
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False
files, seen = [], 0
for folder, dirs, names in os.walk(root):
    rel = os.path.relpath(folder, root)
    level = 0 if rel == "." else rel.count(os.sep) + 1
    dirs[:] = [d for d in dirs if d[:1] != "." and d not in ("__pycache__", "node_modules")] if level < depth else []
    for name in names:
        path = os.path.join(folder, name)
        if name[:1] == "." or mark in name or os.path.islink(path) or not os.path.isfile(path):
            continue
        try:
            files.append((os.path.relpath(path, root), os.path.getsize(path)))
        except OSError:
            continue
        seen += 1
    if seen >= scan:
        break
files.sort()
print(json.dumps({
    "os": system(),
    "python": "%d.%d.%d" % sys.version_info[:3],
    "modules": [m for m in mods if has(m)],
    "tools": [t for t in tools if shutil.which(t)],
    "files": files[:limit],
    "more": max(0, len(files) - limit),
}))
"""


@dataclass(frozen=True)
class Probe:
    python: str
    modules: tuple[str, ...]
    tools: tuple[str, ...]
    files: tuple[tuple[str, int], ...]  # path below the workdir, size in bytes
    more_files: int  # files beyond the ones listed
    os: str = ""  # the distribution's own name, such as "Debian GNU/Linux 12", else the kernel's, such as "Darwin 25.0"


# Without Python 3: the OS, the tools, and the files with sizes from find and stat (GNU stat -c, else BSD stat -f),
# to the same depth, leaving out what the Python walk leaves out, sorted by path in the shell and cut at the limit,
# then the count. Arguments: root, tools, mark, depth, scan, limit, os-release.
_SHELL = r"""
root=$1; tools=$2; mark=$3; depth=$4; scan=$5; limit=$6; release=$7
os=$(sed -n 's/^PRETTY_NAME=//p' "$release" 2>/dev/null | head -n 1 | tr -d "\"'")
[ -n "$os" ] || os=$(uname -sr 2>/dev/null)
printf 'os\t%s\n' "$os"
for t in $(echo "$tools" | tr ',' ' '); do command -v "$t" >/dev/null 2>&1 && printf 'tool\t%s\n' "$t"; done
list() {
  find "$root" -mindepth 1 -maxdepth $((depth + 1)) \( -name '.*' -o -name __pycache__ -o -name node_modules \) -prune \
    -o -type f ! -name "*$mark*" -exec stat "$@" {} + 2>/dev/null
}
tab=$(printf '\t')
{ list -c 'file	%s	%n' || list -f 'file	%z	%N'; } | head -n "$scan" | sort -t "$tab" -k3 \
  | awk -v n="$limit" 'NR <= n { print } END { printf "count\t%d\n", NR }'
"""


def _read(output: str) -> Probe | None:
    lines = [line for line in output.splitlines() if line.strip()]
    try:
        found = json.loads(lines[-1]) if lines else None
    except ValueError:
        return None
    if not isinstance(found, dict) or not isinstance(found.get("python"), str):
        return None
    files, more = found.get("files"), found.get("more")
    if not isinstance(files, list) or not isinstance(more, int) or isinstance(more, bool):
        return None
    listed = []
    for item in files:
        if not (isinstance(item, list) and len(item) == 2 and isinstance(item[0], str) and isinstance(item[1], int)):
            return None
        # a name the container's Python could not decode arrives as lone surrogates, which no request can carry
        listed.append((item[0].encode("utf-8", "replace").decode("utf-8"), item[1]))
    modules, tools = found.get("modules"), found.get("tools")
    return Probe(
        found["python"],
        tuple(m for m in MODULES if isinstance(modules, list) and m in modules),
        tuple(t for t in TOOLS if isinstance(tools, list) and t in tools),
        tuple(listed[:MAX_FILES]),
        max(0, more) + max(0, len(listed) - MAX_FILES),
        found["os"] if isinstance(found.get("os"), str) else "",
    )


def _read_shell(output: str, root: str) -> Probe | None:
    """The shell fallback's lines (`os`, `tool`, `file size path`) as a probe without Python; None when there is
    no `os` line."""
    system, tools, files, count = None, [], [], 0
    prefix = root.rstrip("/") + "/"
    for line in output.splitlines():
        kind, _, rest = line.partition("\t")
        if kind == "os":
            system = rest.strip()
        elif kind == "count" and rest.strip().isdigit():
            count = int(rest.strip())
        elif kind == "tool" and rest in TOOLS:
            tools.append(rest)
        elif kind == "file":
            count, _, path = rest.partition("\t")
            if count.isdigit() and path.startswith(prefix):
                files.append((path[len(prefix) :], int(count)))
    if system is None:
        return None
    files.sort()
    more = max(0, count - min(len(files), MAX_FILES), len(files) - MAX_FILES)
    return Probe("", (), tuple(t for t in TOOLS if t in tools), tuple(files[:MAX_FILES]), more, system)


async def run(container: Container, workdir: str) -> Probe | None:
    """Asks the container, in one command, what it has: with Python 3 if it has one, else with shell tools;
    None when the `probe` switch is off or its answer cannot be read. The root folder is never walked."""
    if not enabled("probe") or workdir.rstrip("/") == "":
        return None
    arguments = [workdir, ",".join(MODULES), ",".join(TOOLS), TEMP_MARK, MAX_FILES, DEPTH, SCAN_MAX, OS_RELEASE]
    python = f"python3 -c {shlex.quote(_SCRIPT)} " + " ".join(shlex.quote(str(a)) for a in arguments) + " 2>/dev/null"
    shell = [workdir, ",".join(TOOLS), TEMP_MARK, DEPTH, SCAN_MAX, MAX_FILES, OS_RELEASE]
    command = (
        f"if command -v python3 >/dev/null 2>&1; then {python}; else sh -c {shlex.quote(_SHELL)} probe "
        + " ".join(shlex.quote(str(a)) for a in shell)
        + "; fi"
        if enabled("probeos")
        else python
    )
    try:
        result = await container.exec(command, TIMEOUT_SEC)
    except taskbridge.Cancelled:
        raise
    except Exception:  # noqa: BLE001 - the trial runs without the probe
        return None
    output = result.get("output") or ""
    if not enabled("probeos"):
        found = _read(output)
        return dataclasses.replace(found, os="") if found is not None else None
    return _read(output) or _read_shell(output, workdir)


def size(count: int) -> str:
    """A file size for a person to read: `812 B`, `34 kB`, `2.1 MB`."""
    if count < 1_000:
        return f"{count} B"
    if count < 1_000_000:
        return f"{round(count / 1_000)} kB"
    if count < 1_000_000_000:
        return f"{count / 1_000_000:.1f} MB"
    return f"{count / 1_000_000_000:.1f} GB"


def _listed(names) -> str:
    return ", ".join(names) or "none"


def note(p: Probe | None) -> str:
    """The probe's findings, to follow the instruction in the first message; empty without a probe."""
    if p is None:
        return ""
    system = f"OS: {p.os}. " if p.os else ""
    python = (
        f"Python {p.python}. Importable: {_listed(p.modules)}."
        f" Not installed: {_listed(m for m in MODULES if m not in p.modules)}."
        if p.python
        else "No Python 3, so no Python packages."
    )
    head = f"\n\nThe container\n{system}{python} Command-line tools: {_listed(p.tools)}.\n"
    total = len(p.files) + p.more_files
    if not total:
        return head + "Files (0): none"
    head += f"Files ({total}):"
    lines = [f"\n- {path} ({size(count)})" for path, count in p.files]
    while True:
        more = total - len(lines)
        text = head + "".join(lines) + (f"\n- and {more} more" if more else "")
        if len(text) <= MAX_NOTE_CHARS or not lines:
            return text
        lines.pop()
