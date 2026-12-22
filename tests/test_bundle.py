"""The library bundle: pins, the install line, the license list, and a serve process that loads none of it."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import yaml

HEAVY = (
    "pdfplumber",
    "pypdfium2",
    "ezdxf",
    "ifcopenshell",
    "openpyxl",
    "docx",
    "rapidocr_onnxruntime",
    "cv2",
    "PIL",
    "numpy",
    "workstation",
)


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _pins(lines) -> dict[str, str]:
    pins = {}
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if "==" in line:
            name, _, version = line.partition("==")
            pins[_norm(name.split("[", 1)[0])] = version.split(";", 1)[0].strip()
    return pins


def _requirements() -> dict[str, str]:
    return _pins(Path("requirements.txt").read_text().splitlines())


def test_direct_dependencies_pinned_alike():
    direct = _pins(tomllib.loads(Path("pyproject.toml").read_text())["project"]["dependencies"])
    bundled = _requirements()
    assert "pdfplumber" in direct
    for name, version in direct.items():
        assert bundled.get(name) == version, name


def test_no_gui_opencv():
    bundled = _requirements()
    assert "opencv-python" not in bundled
    assert "opencv-python-headless" in bundled


def test_lock_never_installs_gui_opencv():
    names = [p["name"] for p in tomllib.loads(Path("uv.lock").read_text())["package"]]
    assert "opencv-python" not in names
    assert "opencv-python-headless" in names


def test_install_skips_resolution():
    install = yaml.safe_load(Path("submission.yaml").read_text())["install"]
    assert "--no-deps -r {src}/requirements.txt" in install


def test_every_bundled_package_has_a_license_row():
    rows = {}
    for line in Path("THIRD_PARTY_LICENSES.md").read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0] not in ("Package", "---"):
            rows[_norm(cells[0].strip("`"))] = cells[2]
    for name in _requirements():
        assert name in rows, name
        license_ = rows[name]
        assert license_ and license_.lower() != "unknown", name
        if "GPL" in license_.replace("LGPL", ""):
            raise AssertionError(f"{name}: {license_}")
        if "LGPL" in license_:
            assert name == "ifcopenshell" and "unmodified" in license_, name


def test_serve_import_loads_no_heavy_module():
    code = f"import serve, sys; print([m for m in {HEAVY!r} if m in sys.modules])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"
