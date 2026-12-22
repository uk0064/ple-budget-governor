"""One project file's digest: its text in parts, its tables, and notes on how well it was read.

Run in a worker. `digest_file` writes the digest as JSON to `out` and returns a short summary; it never raises.
A part is a page (PDF), a sheet (Excel), a section of about 3,000 characters (Word, text), or a member's part
(zip, as `m:<member>/<id>`). PDF tables and OCR are separate calls (`pdf_tables`, `ocr_pages`), so that no single
call holds a worker for long.
"""

import csv
import html.parser
import io
import json
import os
import re
import tempfile
import zipfile

LIMITS = {
    "max_pages": 600,
    "table_pages": 80,
    "table_seconds": 60,
    "max_part_chars": 20_000,
    "max_rows": 2_000,
    "ocr_pages": 20,
    "zip_members": 200,
    "zip_bytes": 200_000_000,
    "max_text_chars": 10_000_000,
}
CHUNK = 3_000
FORMATS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".docm": "docx",
    ".xlsx": "xlsx",
    ".xlsm": "xlsx",
    ".csv": "csv",
    ".tsv": "csv",
    ".txt": "text",
    ".md": "text",
    ".xml": "text",
    ".json": "text",
    ".log": "text",
    ".yaml": "text",
    ".yml": "text",
    ".html": "html",
    ".htm": "html",
    ".dxf": "dxf",
    ".ifc": "ifc",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".tif": "image",
    ".tiff": "image",
    ".zip": "zip",
}


def format_of(name: str) -> str:
    return FORMATS.get(os.path.splitext(name.lower())[1], "other")


def empty(fmt: str) -> dict:
    return {
        "format": fmt,
        "parts": [],
        "tables": [],
        "quality": {
            "pages": None,
            "pages_read": 0,
            "scanned": [],
            "ocr": [],
            "tables_from_pages": 0,
            "table_pages_done": [],
            "scale_notes": [],
            "units": None,
            "notes": [],
        },
        "error": "",
    }


def decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def chunks(text: str, prefix: str, title: str, source: str = "text") -> list[dict]:
    """Splits `text` at line ends into parts of about CHUNK characters, with ids `<prefix>1`, `<prefix>2`..."""
    parts, current, size = [], [], 0
    for line in text.splitlines(keepends=True):
        while len(line) > CHUNK:  # one very long line
            if current:
                parts.append("".join(current))
                current, size = [], 0
            parts.append(line[:CHUNK])
            line = line[CHUNK:]
        if size + len(line) > CHUNK and current:
            parts.append("".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line)
    if current and "".join(current).strip():
        parts.append("".join(current))
    return [
        {"id": f"{prefix}{n}", "title": f"{title} part {n}", "text": text, "source": source}
        for n, text in enumerate(parts, start=1)
    ]


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("p", "br", "div", "tr", "li", "h1", "h2", "h3", "h4", "table"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def _read_text(path: str, d: dict, limits: dict) -> str:
    """The file's text, at most `max_text_chars` bytes of it; a note says when the rest was not read."""
    cap = limits["max_text_chars"]
    with open(path, "rb") as f:
        data = f.read(cap + 1)
    if len(data) > cap:
        data = data[:cap]
        d["quality"]["notes"].append(f"text past the first {cap} bytes not read")
    return decode(data)


def _text_file(path: str, d: dict, fmt: str, limits: dict) -> None:
    text = _read_text(path, d, limits)
    if fmt == "html":
        parser = _Text()
        parser.feed(text)
        text = re.sub(r"\n\s*\n+", "\n\n", "".join(parser.out))
    d["parts"] = chunks(text, "t", os.path.basename(path))


def _csv_file(path: str, d: dict, limits: dict) -> None:
    text = _read_text(path, d, limits)
    delimiter = "\t" if path.lower().endswith(".tsv") else ","
    if delimiter == "," and text[:2000].count(";") > text[:2000].count(","):
        delimiter = ";"
    rows, total = [], 0
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        total += 1
        if len(rows) < limits["max_rows"]:
            rows.append([cell.strip() for cell in row])
    table = {"id": "t1", "part": "t1", "rows": rows}
    if total > len(rows):
        table.update(cut=True, rows_total=total)
        d["quality"]["notes"].append(f"table t1 cut at {limits['max_rows']} of {total} rows")
    d["tables"] = [table]
    d["parts"] = chunks(text, "t", os.path.basename(path))


def _zip_file(path: str, d: dict, limits: dict) -> None:
    with zipfile.ZipFile(path) as z:
        members = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")]
        budget = limits["zip_bytes"]
        skipped = []
        for info in members[: limits["zip_members"]]:
            fmt = format_of(info.filename)
            if fmt in ("zip", "other") or info.file_size > budget:
                skipped.append(info.filename)
                continue
            budget -= info.file_size
            fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(info.filename)[1])
            try:
                with os.fdopen(fd, "wb") as f, z.open(info) as src:
                    while block := src.read(1 << 20):
                        f.write(block)
                inner = digest(tmp, info.filename, limits)
            finally:
                os.unlink(tmp)
            tag = f"m:{info.filename}/"
            for part in inner["parts"]:
                d["parts"].append({**part, "id": tag + part["id"], "title": f"{info.filename} {part['title']}"})
            for table in inner["tables"]:
                d["tables"].append({**table, "id": tag + table["id"], "part": tag + table["part"]})
            q = inner["quality"]
            d["quality"]["scanned"] += [tag + p for p in q["scanned"]]
            d["quality"]["ocr"] += [tag + p for p in q["ocr"]]
            d["quality"]["scale_notes"] += q["scale_notes"]
            if inner["error"]:
                d["quality"]["notes"].append(f"{info.filename}: {inner['error']}")
        if len(members) > limits["zip_members"]:
            d["quality"]["notes"].append(f"{len(members) - limits['zip_members']} members past the limit not read")
        if skipped:
            d["quality"]["notes"].append(f"{len(skipped)} members not read (format or size): {', '.join(skipped[:5])}")


def digest(path: str, name: str, limits: dict | None = None) -> dict:
    """The digest of the file at `path` (`name` gives its format); a failure is recorded, never raised.
    Parts read before a failure are kept."""
    limits = {**LIMITS, **(limits or {})}
    fmt = format_of(name)
    d = empty(fmt)
    try:
        if fmt == "pdf":
            from workstation import pdf

            pdf.digest_pdf(path, d, limits)
        elif fmt in ("docx", "xlsx"):
            from workstation import office

            (office.digest_docx if fmt == "docx" else office.digest_xlsx)(path, d, limits)
        elif fmt in ("text", "html"):
            _text_file(path, d, fmt, limits)
        elif fmt == "csv":
            _csv_file(path, d, limits)
        elif fmt == "zip":
            _zip_file(path, d, limits)
        elif fmt in ("dxf", "ifc"):
            from workstation import cad

            (cad.digest_dxf if fmt == "dxf" else cad.digest_ifc)(path, d, limits)
        elif fmt == "image":
            from workstation import ocr

            ocr.digest_image(path, d)
    except MemoryError:
        d["error"] = "out of memory"
    except Exception as exc:  # noqa: BLE001 - every failure is reported in the digest
        d["error"] = f"{type(exc).__name__}: {exc}".splitlines()[0][:200]
    d["parts"] = _split_long(d["parts"], limits["max_part_chars"])
    _cap_text(d, limits["max_text_chars"])
    return d


def _split_long(parts: list[dict], cap: int) -> list[dict]:
    """Parts longer than `cap` split at line ends; the pieces after the first get ids `<id>~2`, `<id>~3`..."""
    out = []
    for part in parts:
        if len(part["text"]) <= cap:
            out.append(part)
            continue
        pieces, current, size = [], [], 0
        for line in part["text"].splitlines(keepends=True):
            while len(line) > cap:
                if current:
                    pieces.append("".join(current))
                    current, size = [], 0
                pieces.append(line[:cap])
                line = line[cap:]
            if size + len(line) > cap and current:
                pieces.append("".join(current))
                current, size = [], 0
            current.append(line)
            size += len(line)
        if current:
            pieces.append("".join(current))
        for k, text in enumerate(pieces, start=1):
            if k == 1:
                out.append({**part, "text": text})
            else:
                out.append(
                    {**part, "id": f"{part['id']}~{k}", "title": f"{part['title']} (continued {k})", "text": text}
                )
    return out


def _cap_text(d: dict, cap: int) -> None:
    """Keeps parts until their text reaches `cap` characters; a note says how many were left out."""
    used = 0
    for n, part in enumerate(d["parts"]):
        used += len(part["text"])
        if used > cap:
            left = len(d["parts"]) - n
            part["text"] = part["text"][: max(0, len(part["text"]) - (used - cap))]
            d["parts"] = d["parts"][: n + 1]
            d["quality"]["notes"].append(f"text past {cap} characters not read ({left - 1} parts left out)")
            return


def summary(d: dict, size: int) -> dict:
    q = d["quality"]
    return {
        "format": d["format"],
        "parts": len(d["parts"]),
        "tables": len(d["tables"]),
        "pages": q["pages"],
        "scanned": len(q["scanned"]),
        "ocr": len(q["ocr"]),
        "error": d["error"],
        "bytes": size,
    }


def write(d: dict, out: str) -> int:
    text = json.dumps(d, ensure_ascii=False)
    tmp = out + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, out)
    return os.path.getsize(out)


def read(out: str) -> dict:
    with open(out, encoding="utf-8") as f:
        return json.load(f)


def digest_file(path: str, name: str, out: str, limits: dict | None = None) -> dict:
    """Digests the file at `path`, writes the digest to `out`, and returns its summary."""
    d = digest(path, name, limits)
    return summary(d, write(d, out))


def pdf_tables(path: str, out: str, pages: list[int], limits: dict | None = None) -> dict:
    """Finds the tables on the given PDF pages (counted from 1) and adds them to the digest at `out`."""
    from workstation import pdf

    limits = {**LIMITS, **(limits or {})}
    d = read(out)
    try:
        found, finished = pdf.tables(path, pages, limits)
    except Exception as exc:  # noqa: BLE001 - reported to the caller
        return {"tables": 0, "error": f"{type(exc).__name__}: {exc}".splitlines()[0][:200]}
    done = set(d["quality"].get("table_pages_done", [])) | set(finished)
    ids = {t["id"] for t in found}
    d["tables"] = [t for t in d["tables"] if t["id"] not in ids] + found
    d["quality"]["table_pages_done"] = sorted(done)
    d["quality"]["tables_from_pages"] = len(done)
    write(d, out)
    return {"tables": len(found), "error": ""}


def ocr_pages(path: str, pages: list[int], out: str, dpi: int = 200) -> dict:
    """Reads the given PDF pages (from 1) by OCR and puts the text, marked inferred, in the digest at `out`."""
    import pypdfium2 as pdfium

    from workstation import ocr

    d = read(out)
    parts = {p["id"]: p for p in d["parts"]}
    done: list[str] = []
    error = ""
    doc = pdfium.PdfDocument(path)
    try:
        for number in pages:
            pid = f"p{number}"
            if pid not in parts or not 1 <= number <= len(doc):
                continue
            if pid in d["quality"]["ocr"]:  # read before this call was cut off and started again
                done.append(pid)
                continue
            page = doc[number - 1]
            try:
                image = page.render(scale=dpi / 72).to_pil()
            finally:
                page.close()
            try:
                parts[pid]["text"] = ocr.text_of(ocr.ocr_png(ocr.as_png(image)))
            except Exception as exc:  # noqa: BLE001 - one page's failure is reported, the rest go on
                error = f"{pid}: {type(exc).__name__}: {exc}".splitlines()[0][:200]
                continue
            parts[pid]["source"] = "ocr"
            done.append(pid)
            d["quality"]["ocr"] = list(dict.fromkeys(d["quality"]["ocr"] + [pid]))
            write(d, out)  # each page is kept even if a later one is cut off
    finally:
        doc.close()
    return {"ocr": done, "error": error}
