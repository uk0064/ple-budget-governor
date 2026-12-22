"""Word documents (python-docx) and Excel workbooks (openpyxl)."""

import os

from workstation.digest import chunks

MAX_EMPTY_ROWS = 200  # a sheet is read until this many empty rows in a row
FORMULA_CHECK_BYTES = 5_000_000  # workbooks up to this size are read twice to find formulas with no saved value


def digest_docx(path: str, d: dict, limits: dict) -> None:
    import docx
    from docx.table import Table

    document = docx.Document(path)
    lines: list[str] = []
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            rows = [[cell.text.strip() for cell in row.cells] for row in block.rows][: limits["max_rows"]]
            tid = f"t{len(d['tables']) + 1}"
            d["tables"].append({"id": tid, "part": "", "rows": rows})
            lines += [" | ".join(row) for row in rows]
        elif block.text.strip():
            lines.append(block.text)
    d["parts"] = chunks("\n".join(lines) + "\n", "s", os.path.basename(path))
    # each table belongs to the first section that holds its first row
    for table in d["tables"]:
        first = " | ".join(table["rows"][0]) if table["rows"] else ""
        table["part"] = next((p["id"] for p in d["parts"] if first and first in p["text"]), d["parts"][0]["id"])


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _rows(ws, limits: dict) -> list[list[str]]:
    rows, empty = [], 0
    for values in ws.iter_rows(values_only=True):
        row = [_cell(v) for v in values]
        while row and not row[-1]:
            row.pop()
        if not row:
            empty += 1
            if empty >= MAX_EMPTY_ROWS:
                break
            continue
        rows += [[] for _ in range(empty)]
        empty = 0
        rows.append(row)
        if len(rows) >= limits["max_rows"]:
            break
    return rows


def digest_xlsx(path: str, d: dict, limits: dict) -> None:
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheets = {ws.title: _rows(ws, limits) for ws in wb.worksheets}
    finally:
        wb.close()
    missing = 0
    if os.path.getsize(path) <= FORMULA_CHECK_BYTES:
        wf = openpyxl.load_workbook(path, read_only=True, data_only=False)
        try:
            for ws in wf.worksheets:
                rows = sheets.get(ws.title, [])
                for r, values in enumerate(ws.iter_rows(values_only=True)):
                    if r >= len(rows):
                        break
                    for c, value in enumerate(values):
                        if isinstance(value, str) and value.startswith("=") and (c >= len(rows[r]) or not rows[r][c]):
                            rows[r] += [""] * (c + 1 - len(rows[r]))
                            rows[r][c] = value
                            missing += 1
        finally:
            wf.close()
    if missing:
        d["quality"]["notes"].append(f"{missing} formula cells have no saved value; shown as formulas")
    for title, rows in sheets.items():
        table = {"id": title, "part": title, "rows": rows}
        if len(rows) >= limits["max_rows"]:
            table["cut"] = True
            d["quality"]["notes"].append(f"sheet {title} cut at {limits['max_rows']} rows")
        text = "\n".join("\t".join(row) for row in rows)
        d["parts"].append({"id": title, "title": f"sheet {title}", "text": text, "source": "text"})
        d["tables"].append(table)
