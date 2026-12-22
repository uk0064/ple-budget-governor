"""Executable deliverables: they compile and find their imports with the task container's Python."""

import subprocess
from pathlib import Path

import pytest

from ple import imports
from tests.test_kb_tools import FakeSession

OLD_PYTHON = "/usr/bin/python3"


def old_python_is_3_9() -> bool:
    if not Path(OLD_PYTHON).exists():
        return False
    found = subprocess.run(
        [OLD_PYTHON, "-c", "import sys; print(sys.version_info[:2])"], capture_output=True, check=False
    )
    return found.stdout.strip() == b"(3, 9)"


def deliverable(tmp_path, text: str, name: str = "solution.py", beside: tuple[str, ...] = ()):
    out = tmp_path / "work" / "out"
    out.mkdir(parents=True)
    (out / name).write_text(text)
    for extra in beside:
        (out / extra).write_text("")
    return FakeSession(tmp_path / "work"), str(out / name)


def test_needed_leaves_out_standard_relative_and_local_modules():
    text = "import os, json\nimport helper\nfrom . import x\nfrom pkg.sub import y\nimport numpy as np\n"
    text += "from scipy.optimize import brentq\ntry:\n    import yaml\nexcept ImportError:\n    yaml = None\n"
    assert imports.needed(text, beside={"helper", "pkg"}) == ["numpy", "scipy"]
    assert imports.needed("def f(:\n", beside=set()) == []


async def test_missing_module_is_reported(tmp_path):
    session, path = deliverable(tmp_path, "import json\nimport ple_no_such_module_q\n")
    assert await imports.check(session, path, "import json\nimport ple_no_such_module_q\n") == [
        f"{path} imports ple_no_such_module_q, which the task container's python3 cannot find"
    ]


async def test_standard_and_local_modules_are_fine(tmp_path):
    text = "import json\nimport helper\n\nprint(json.dumps(helper.__name__))\n"
    session, path = deliverable(tmp_path, text, beside=("helper.py",))
    assert await imports.check(session, path, text) == []


async def test_import_check_writes_nothing(tmp_path):
    text = "import json\nraise SystemExit('the deliverable ran')\n"
    session, path = deliverable(tmp_path, text)
    before = sorted(p.name for p in (tmp_path / "work").rglob("*"))
    assert await imports.check(session, path, text) == []
    assert sorted(p.name for p in (tmp_path / "work").rglob("*")) == before


@pytest.mark.skipif(not old_python_is_3_9(), reason="needs /usr/bin/python3 3.9")
async def test_container_python_too_old_is_reported(tmp_path):
    text = "def f(x):\n    match x:\n        case 1:\n            return 1\n"
    session, path = deliverable(tmp_path, text)
    assert await imports.check(session, path, text, python=OLD_PYTHON) == [
        f"{path} does not compile on the task container's Python 3.9: line 2: invalid syntax"
    ]


async def test_no_python_means_no_finding(tmp_path):
    session, path = deliverable(tmp_path, "import ple_no_such_module_q\n")
    assert await imports.check(session, path, "import ple_no_such_module_q\n", python="/nonexistent/python3") == []
