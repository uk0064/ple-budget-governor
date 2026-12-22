"""Pure-Python packages of the harness's bundle, copied into a container that lacks them."""

from devtools.fake_eval.sandbox import LocalSandbox
from ple import packages


async def test_missing_pure_packages_are_uploaded(tmp_path):
    site = tmp_path / "site"
    names = await packages.upload(LocalSandbox(tmp_path), ["openpyxl", "docx", "no_such_module"], "3.11.4", str(site))
    assert names == ["openpyxl"]  # python-docx needs lxml, which is compiled
    assert (site / "openpyxl" / "__init__.py").exists() and (site / "et_xmlfile").is_dir()
    assert not (site / "docx").exists()
    packed = packages.files(packages.plan(["openpyxl"], "3.11.4")[1])
    assert not any(rel.endswith(".pyc") for rel in packed) and "openpyxl/__init__.py" in packed
    assert "PYTHONPATH" in packages.note(names, str(site)) and "openpyxl" in packages.note(names, str(site))


async def test_a_package_the_python_cannot_run_is_left_out(tmp_path):
    assert await packages.upload(LocalSandbox(tmp_path), ["openpyxl"], "3.7.2", str(tmp_path / "site")) == []


def test_requires_python():
    assert packages.admits(">=3.8", "3.11.4") and not packages.admits(">=3.8", "3.7.9")
    assert packages.admits("<3.16,>=3.10", "3.12.1") and not packages.admits("<3.16,>=3.10", "3.16.0")
    assert packages.admits("~=3.9", "3.13.0") and not packages.admits("~=3.9", "4.0")
    assert packages.admits(None, "3.9.0") and packages.admits("!=3.10.*", "3.11.0")


def _python_with_pip():
    import shutil
    import subprocess

    for name in ("/usr/bin/python3", "python3.12", "python3.11", "python3.10", "python3.9"):
        path = shutil.which(name)
        if path and subprocess.run([path, "-m", "pip", "--version"], capture_output=True, check=False).returncode == 0:
            code = "import platform; print(platform.python_version())"
            version = subprocess.run([path, "-c", code], capture_output=True, check=False)
            return path, version.stdout.decode().strip()
    return None, None


async def test_wheels_are_installed_offline_when_the_container_has_pip(tmp_path):
    import pytest

    path, version = _python_with_pip()
    if path is None:
        pytest.skip("no local Python with pip")

    written = []

    class WithPip(LocalSandbox):
        async def exec(self, command, timeout_sec=120):
            return await super().exec(command.replace("python3 -m pip", f"{path} -m pip"), timeout_sec)

        async def write_file(self, target, content, append):
            written.append(target)
            return await super().write_file(target, content, append)

    site = tmp_path / "site"
    assert await packages.upload(WithPip(tmp_path), ["openpyxl"], version, str(site)) == ["openpyxl"]
    assert any(w.endswith(".whl") and "openpyxl" in w for w in written)
    installer = next(site.glob("openpyxl-*.dist-info")) / "INSTALLER"
    assert installer.read_text().strip() == "pip" and (site / "et_xmlfile").is_dir()
    assert not any(tmp_path.glob("**/*.whl"))  # the uploaded wheels are removed


def test_the_note_keeps_graded_scripts_off_the_copied_packages():
    note = packages.note(["openpyxl"], "/tmp/ple-site")
    assert "sys.path.insert(0, '/tmp/ple-site')" in note
    assert "a deliverable that a grader runs must not import them" in note and "export PYTHONPATH" not in note
