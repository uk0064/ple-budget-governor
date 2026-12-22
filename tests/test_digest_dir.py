"""The digest_dir dev tool on a small invented folder."""

from devtools import digest_dir
from ple import kb
from tests import digest_files as files


async def test_prints_the_register_and_refs(tmp_path, capsys, monkeypatch):
    for name in ("_digest_one", "INTAKE_WAIT_SEC"):  # main patches both; put them back after
        monkeypatch.setattr(kb, name, getattr(kb, name))
    (tmp_path / "dwg" / "old").mkdir(parents=True)
    (tmp_path / "dwg" / "E-210_Lighting.pdf").write_bytes(
        files.vector_pdf(["SHEET E-210 REV D 2030-11-02\nSEE 3/E-501."])
    )
    (tmp_path / "dwg" / "old" / "E-210_Lighting.pdf").write_bytes(
        files.vector_pdf(["SHEET E-210 REV C 2030-04-01\nHALL 4."])
    )
    assert await digest_dir.main(tmp_path, None, 1024, refs=["E-210"]) == 0
    out = capsys.readouterr().out
    assert "register: 2 files, 1 not current" in out
    assert "- dwg/old/E-210_Lighting.pdf: older revision of E-210 (rev C; rev D is dwg/E-210_Lighting.pdf)" in out
    assert "E-501 is called out (dwg/E-210_Lighting.pdf p1: 3/E-501) but no project file defines it" in out
    assert (
        "refs E-210:\nE-210 is defined in dwg/E-210_Lighting.pdf p1, dwg/old/E-210_Lighting.pdf p1 [not current" in out
    )
