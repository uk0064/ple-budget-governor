"""PDF pages: text from the vector content (pypdfium2), scanned pages found, scale notes, drawn lengths, tables
(pdfplumber)."""

import ctypes
import math
import re
import time

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

MIN_TEXT_CHARS = 20  # a page with less text than this and a picture on it is a scanned page
MAX_SCALE_NOTES = 20
_SCALE = re.compile(
    r"\bSCALE\b[^\n]{0,4}?(?:1\s*:\s*\d+|\d+(?:\s*/\s*\d+)?\s*[\"”″]?\s*=\s*\d+\s*['’′](?:\s*-?\s*\d+\s*[\"”″])?"
    r"|N\.?T\.?S\.?|NOT TO SCALE|AS NOTED|AS SHOWN)[^\n]{0,30}",
    re.IGNORECASE,
)


PT_MM = 25.4 / 72
FT_M = 0.3048
MAX_PATHS = 200_000  # path objects measured on one page
_RATIO = re.compile(r"\b1\s*:\s*(\d+(?:\.\d+)?)")
_IMPERIAL = re.compile(r"(\d+(?:\s*/\s*\d+)?)\s*[\"”″]\s*=\s*(\d+)\s*['’′](?:\s*-?\s*(\d+(?:\.\d+)?)\s*[\"”″])?")


def _num(x: float) -> str:
    return f"{round(x, 2):g}"


def page_scale(text: str) -> tuple[float, str] | None:
    """(real length per point, unit) from the first scale the page states; None when it states none."""
    for match in _SCALE.finditer(text):
        note = match.group(0)
        if m := _IMPERIAL.search(note):
            top, _, bottom = m.group(1).partition("/")
            paper_in = float(top) / float(bottom or 1)
            real_ft = int(m.group(2)) + float(m.group(3) or 0) / 12
            if paper_in > 0:
                return real_ft / paper_in / 72, "ft"
        if m := _RATIO.search(note):
            return float(m.group(1)) * PT_MM / 1000, "m"
    return None


def _matrix(obj) -> tuple[float, ...]:
    m = pdfium_c.FS_MATRIX()
    if not pdfium_c.FPDFPageObj_GetMatrix(obj, m):
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    return (m.a, m.b, m.c, m.d, m.e, m.f)


def _then(inner: tuple[float, ...], outer: tuple[float, ...]) -> tuple[float, ...]:
    """The matrix that applies `inner`, then `outer`."""
    a, b, c, d, e, f = inner
    p, q, r, s, t, u = outer
    return (a * p + b * r, a * q + b * s, c * p + d * r, c * q + d * s, e * p + f * r + t, e * q + f * s + u)


def _path_length(obj, m: tuple[float, ...]) -> float:
    """The drawn length of a path object in page points; a curve counts as the mean of its chord and its
    control polygon."""
    a, b, c, d, e, f = m
    total, start, here, curve = 0.0, None, None, []
    x, y = ctypes.c_float(), ctypes.c_float()
    for i in range(pdfium_c.FPDFPath_CountSegments(obj)):
        seg = pdfium_c.FPDFPath_GetPathSegment(obj, i)
        if not pdfium_c.FPDFPathSegment_GetPoint(seg, x, y):
            continue
        point = (a * x.value + c * y.value + e, b * x.value + d * y.value + f)
        kind = pdfium_c.FPDFPathSegment_GetType(seg)
        if kind == pdfium_c.FPDF_SEGMENT_MOVETO or here is None:
            start = here = point
            curve = []
        elif kind == pdfium_c.FPDF_SEGMENT_BEZIERTO:
            curve.append(point)
            if len(curve) == 3:
                polygon = math.dist(here, curve[0]) + math.dist(curve[0], curve[1]) + math.dist(curve[1], curve[2])
                total += (polygon + math.dist(here, curve[2])) / 2
                here, curve = curve[2], []
        else:
            total += math.dist(here, point)
            here = point
        if pdfium_c.FPDFPathSegment_GetClose(seg) and start is not None and here is not None:
            total += math.dist(here, start)
            here = start
    return total


def page_strokes(page) -> dict[tuple[str, float], list[float]]:
    """(stroke colour, stroke width in points) -> [paths, drawn length in points] of the page's stroked paths,
    form contents included."""
    out: dict[tuple[str, float], list[float]] = {}
    seen = 0

    def visit(obj, outer: tuple[float, ...]) -> None:
        nonlocal seen
        kind = pdfium_c.FPDFPageObj_GetType(obj)
        m = _then(_matrix(obj), outer)
        if kind == pdfium_c.FPDF_PAGEOBJ_FORM:
            for i in range(pdfium_c.FPDFFormObj_CountObjects(obj)):
                visit(pdfium_c.FPDFFormObj_GetObject(obj, i), m)
            return
        if kind != pdfium_c.FPDF_PAGEOBJ_PATH or seen >= MAX_PATHS:
            return
        seen += 1
        fill, stroke = ctypes.c_int(), ctypes.c_int()
        if not pdfium_c.FPDFPath_GetDrawMode(obj, fill, stroke) or not stroke.value:
            return
        r, g, b, alpha = ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()
        pdfium_c.FPDFPageObj_GetStrokeColor(obj, r, g, b, alpha)
        width = ctypes.c_float()
        pdfium_c.FPDFPageObj_GetStrokeWidth(obj, width)
        key = (
            f"#{r.value:02x}{g.value:02x}{b.value:02x}",
            round(width.value * math.sqrt(abs(m[0] * m[3] - m[1] * m[2])), 2),
        )
        entry = out.setdefault(key, [0, 0.0])
        entry[0] += 1
        entry[1] += _path_length(obj, m)

    for i in range(pdfium_c.FPDFPage_CountObjects(page.raw)):
        visit(pdfium_c.FPDFPage_GetObject(page.raw, i), (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    return out


def length_tables(pages: list[tuple[int, str, dict]], quality: dict) -> list[dict]:
    """The drawn lengths by page, stroke colour and width: real lengths on pages that state a scale (one unit for
    the file), paper lengths in mm on the others. A file where no page states a scale is not a drawing set (its
    strokes are table rules and underlines), so it has neither."""
    scales = {number: page_scale(text) for number, text, strokes in pages if strokes}
    if not any(scales.values()):
        return []
    unscaled = [f"p{number}" for number, scale in scales.items() if scale is None]
    if unscaled:
        more = f" and {len(unscaled) - 6} more" if len(unscaled) > 6 else ""
        listed = ", ".join(unscaled[:6]) + more
        quality["notes"].append(f"{listed}: no scale stated; their drawn lengths are on paper, in mm (table paper)")
    scaled, paper, unit = [], [], None
    for number, _, strokes in pages:
        if not strokes:
            continue
        scale = scales[number]
        unit = unit or (scale[1] if scale else None)
        for (colour, width), (count, length) in sorted(strokes.items(), key=lambda kv: -kv[1][1]):
            label = f"p{number} {colour} {_num(width)}pt"
            if scale is None:
                paper.append([label, str(count), _num(length * PT_MM), "0", "0"])
                continue
            real = length * scale[0]
            if scale[1] != unit:
                real = real * FT_M if scale[1] == "ft" else real / FT_M
            scaled.append([label, str(count), _num(real), "0", "0"])
    header = ["layer", "entities", "length", "closed", "area"]
    tables = []
    if scaled:
        quality["units"] = unit
        tables.append({"id": "geometry", "part": "p1", "rows": [header, *scaled]})
    if paper:
        tables.append({"id": "paper", "part": "p1", "rows": [header, *paper]})
    return tables


def _images(page) -> int:
    return sum(1 for _ in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=2))


def digest_pdf(path: str, d: dict, limits: dict) -> None:
    doc = pdfium.PdfDocument(path)
    try:
        n = len(doc)
        q = d["quality"]
        q["pages"] = n
        drawn: list[tuple[int, str, dict]] = []
        for i in range(min(n, limits["max_pages"])):
            page = doc[i]
            try:
                textpage = page.get_textpage()
                text = textpage.get_text_range().replace("\r\n", "\n").replace("\r", "\n")
                textpage.close()
                scanned = len(re.sub(r"\s", "", text)) < MIN_TEXT_CHARS and _images(page) > 0
                if limits.get("pdf_lengths"):
                    drawn.append((i + 1, text, page_strokes(page)))
            finally:
                page.close()
            pid = f"p{i + 1}"
            d["parts"].append(
                {"id": pid, "title": f"page {i + 1}", "text": text, "source": "none" if scanned else "vector"}
            )
            if scanned:
                q["scanned"].append(pid)
            for match in _SCALE.finditer(text):
                if len(q["scale_notes"]) < MAX_SCALE_NOTES:
                    q["scale_notes"].append(f"{pid}: {match.group(0).strip()}")
            q["pages_read"] = i + 1
        if q["pages_read"] < n:
            q["notes"].append(f"text read from {q['pages_read']} of {n} pages")
        d["tables"] += length_tables(drawn, q)
    finally:
        doc.close()


def tables(path: str, pages: list[int], limits: dict) -> tuple[list[dict], list[int]]:
    """The tables pdfplumber finds on the given pages (from 1), as `p<page>t<n>` tables, and the pages it got
    through before the time limit."""
    import pdfplumber

    found: list[dict] = []
    done: list[int] = []
    deadline = time.monotonic() + limits["table_seconds"]
    with pdfplumber.open(path) as pdf:
        for number in pages:
            if not 1 <= number <= len(pdf.pages) or time.monotonic() > deadline:
                continue
            page = pdf.pages[number - 1]
            try:
                for k, rows in enumerate(page.extract_tables(), start=1):
                    clean = [[(cell or "").strip() for cell in row] for row in rows[: limits["max_rows"]]]
                    if any(any(cell for cell in row) for row in clean):
                        found.append({"id": f"p{number}t{k}", "part": f"p{number}", "rows": clean})
                done.append(number)
            finally:
                page.close()
    return found, done
