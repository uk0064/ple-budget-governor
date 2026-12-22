"""Builders for synthetic project files: PDFs written by hand, Office files from their own libraries."""

import io
import zipfile


def _pdf(page_streams: list[bytes], image: bytes | None = None, image_size: tuple[int, int] = (0, 0)) -> bytes:
    """A PDF whose pages draw the given content streams; `image` (JPEG bytes) is available to every page as /Im1."""
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")  # filled in below
    pages = add(b"")
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    xobjects = b""
    if image is not None:
        w, h = image_size
        img = add(
            b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
            b"/BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n"
            % (w, h, len(image))
            + image
            + b"\nendstream"
        )
        xobjects = b" /XObject << /Im1 %d 0 R >>" % img
    kids = []
    for stream in page_streams:
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        kids.append(
            add(
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] /Contents %d 0 R "
                b"/Resources << /Font << /F1 %d 0 R >>%s >> >>" % (pages, content, font, xobjects)
            )
        )
    objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages
    objects[pages - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (
        b" ".join(b"%d 0 R" % k for k in kids),
        len(kids),
    )
    out = io.BytesIO()
    out.write(b"%PDF-1.7\n")
    offsets = []
    for n, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % n + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, catalog, xref))
    return out.getvalue()


def _esc(text: str) -> bytes:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1")


def text_stream(lines: list[str], x: int = 72, top: int = 720, size: int = 12) -> bytes:
    ops = []
    for n, line in enumerate(lines):
        ops.append(b"BT /F1 %d Tf %d %d Td (%s) Tj ET" % (size, x, top - n * (size + 6), _esc(line)))
    return b"\n".join(ops)


def vector_pdf(pages: list[str]) -> bytes:
    """One page per string; each string's lines are drawn as text."""
    return _pdf([text_stream(page.splitlines()) for page in pages])


def table_pdf(rows: list[list[str]]) -> bytes:
    """One page with a ruled grid holding `rows`, so a table finder sees lines and cells."""
    left, top, w, h = 72, 700, 150, 24
    n_rows, n_cols = len(rows), len(rows[0])
    ops = [b"0.5 w"]
    for r in range(n_rows + 1):
        y = top - r * h
        ops.append(b"%d %d m %d %d l S" % (left, y, left + n_cols * w, y))
    for c in range(n_cols + 1):
        x = left + c * w
        ops.append(b"%d %d m %d %d l S" % (x, top, x, top - n_rows * h))
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            ops.append(b"BT /F1 10 Tf %d %d Td (%s) Tj ET" % (left + c * w + 6, top - r * h - 16, _esc(cell)))
    return _pdf([b"\n".join(ops)])


def text_png(text: str, size: int = 48) -> tuple[bytes, tuple[int, int]]:
    """A white PNG with `text` drawn in black, and its pixel size."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=size)
    w, h = 80 + int(font.getlength(text)), size * 3
    img = Image.new("RGB", (w, h), "white")
    ImageDraw.Draw(img).text((40, size), text, fill="black", font=font)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue(), (w, h)


def image_only_pdf(texts: list[str]) -> bytes:
    """One page per text, each holding only a picture of the text (a scanned page). Every page shows the first
    text's picture scaled into its box; tests give pages the same text or check only the first."""
    from PIL import Image

    png, (w, h) = text_png(texts[0])
    jpeg = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(jpeg, "JPEG", quality=95)
    streams = [b"q %d 0 0 %d 72 500 cm /Im1 Do Q" % (w, h) for _ in texts]
    return _pdf(streams, image=jpeg.getvalue(), image_size=(w, h))


def docx_with_table(paragraphs: list[str], rows: list[list[str]]) -> bytes:
    import docx

    d = docx.Document()
    for text in paragraphs[:1]:
        d.add_paragraph(text)
    table = d.add_table(rows=len(rows), cols=len(rows[0]))
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            table.cell(r, c).text = cell
    for text in paragraphs[1:]:
        d.add_paragraph(text)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def xlsx_sheets(sheets: dict[str, list[list[object]]]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def zip_of(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()
