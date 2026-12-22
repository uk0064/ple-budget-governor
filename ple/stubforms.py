"""Valid empty files in the binary and CAD formats a task may ask for, built with the standard library."""

import io
import posixpath
import re
import zipfile

_CT = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006"


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _zip(parts: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return buf.getvalue()


def _package(main: str, kind: str, part: str) -> dict[str, str]:
    return {
        "[Content_Types].xml": _CT + f'<Types xmlns="{_PKG}/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/{main}" ContentType="{kind}"/>' + part + "</Types>",
        "_rels/.rels": _CT + f'<Relationships xmlns="{_PKG}/relationships">'
        f'<Relationship Id="rId1" Type="{_RELS}/officeDocument" Target="{main}"/></Relationships>',
    }


def xlsx() -> bytes:
    sml = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    sheet = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
    parts = _package(
        "xl/workbook.xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{sheet}"/>',
    )
    parts["xl/workbook.xml"] = (
        _CT + f'<workbook xmlns="{sml}" xmlns:r="{_RELS}"><sheets>'
        '<sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    parts["xl/_rels/workbook.xml.rels"] = (
        _CT + f'<Relationships xmlns="{_PKG}/relationships">'
        f'<Relationship Id="rId1" Type="{_RELS}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'
    )
    parts["xl/worksheets/sheet1.xml"] = _CT + f'<worksheet xmlns="{sml}"><sheetData/></worksheet>'
    return _zip(parts)


def docx(title: str) -> bytes:
    wml = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    parts = _package(
        "word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
        "",
    )
    parts["word/document.xml"] = (
        _CT + f'<w:document xmlns:w="{wml}"><w:body><w:p><w:r><w:t>{_esc(title)}</w:t></w:r></w:p>'
        "<w:sectPr/></w:body></w:document>"
    )
    return _zip(parts)


def pdf(title: str) -> bytes:
    text = re.sub(r"[^ -~]", "", title).replace("\\", "").replace("(", "").replace(")", "")
    stream = f"BT /F1 14 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def ifc(title: str) -> bytes:
    name = title.replace("'", "")
    return (
        "ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');\n"
        f"FILE_NAME('{name}.ifc','',(''),(''),'','','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
        f"#1=IFCPROJECT('0YvctVUKr0kugbFTf53O9L',$,'{name}',$,$,$,$,$,$);\nENDSEC;\nEND-ISO-10303-21;\n"
    ).encode()


def stub(path: str) -> bytes | None:
    """A valid empty file of the binary or CAD format of `path`; None for another format."""
    stem, ext = posixpath.splitext(posixpath.basename(path))
    title = re.sub(r"[-_\s]+", " ", stem).strip().capitalize() or "Deliverable"
    ext = ext.lower()
    if ext == ".xlsx":
        return xlsx()
    if ext == ".docx":
        return docx(title)
    if ext == ".pdf":
        return pdf(title)
    if ext == ".ifc":
        return ifc(title)
    if ext == ".zip":
        return b"PK\x05\x06" + bytes(18)
    if ext == ".dxf":
        return b"0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n"
    return None
