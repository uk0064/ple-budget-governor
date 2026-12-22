"""Builders for small deliverable files used by the round-trip, issue and audit tests."""

import io
import zipfile

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def make_zip(files: dict[str, bytes], compression: int = zipfile.ZIP_STORED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def zeros_zip(name: str, size: int) -> bytes:
    """A deflated zip with one member of `size` zero bytes, written in chunks so the test never holds it whole."""
    buf = io.BytesIO()
    chunk = b"0" * (1 << 20)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf, zf.open(name, "w", force_zip64=True) as member:
        left = size
        while left > 0:
            member.write(chunk[: min(left, len(chunk))])
            left -= len(chunk)
    return buf.getvalue()


def make_xlsx(sheets: list[str], error_cell: bool = False, shared: list[str] | None = None) -> bytes:
    entries = "".join(f'<sheet name="{n}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(sheets))
    files = {
        "[Content_Types].xml": b'<?xml version="1.0"?><Types/>',
        "xl/workbook.xml": f'<workbook xmlns="{_MAIN}" xmlns:r="{_REL}"><sheets>{entries}</sheets></workbook>'.encode(),
    }
    for i, _ in enumerate(sheets):
        cell = '<c r="A1" t="e"><v>#DIV/0!</v></c>' if error_cell and i == 0 else '<c r="A1"><v>1</v></c>'
        files[f"xl/worksheets/sheet{i + 1}.xml"] = (
            f'<worksheet xmlns="{_MAIN}"><sheetData><row r="1">{cell}</row></sheetData></worksheet>'.encode()
        )
    if shared is not None:
        items = "".join(f"<si><t>{s}</t></si>" for s in shared)
        files["xl/sharedStrings.xml"] = f'<sst xmlns="{_MAIN}">{items}</sst>'.encode()
    return make_zip(files)


def make_docx(paragraphs: list[str]) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    document = f'<w:document xmlns:w="{_WORD}"><w:body>{body}</w:body></w:document>'
    return make_zip({"[Content_Types].xml": b'<?xml version="1.0"?><Types/>', "word/document.xml": document.encode()})
