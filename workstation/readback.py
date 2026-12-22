"""Values read back from deliverables the harness cannot parse with the standard library: the text of a PDF
(pypdfium2) and a property on every entity of an IFC type (ifcopenshell)."""

MAX_PAGES = 300
MAX_TEXT_CHARS = 2_000_000
MAX_VALUES = 2_000


def pdf_text(path: str) -> str:
    """The text of the PDF's pages, in order, from its vector content."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(path)
    try:
        out = []
        for i in range(min(len(doc), MAX_PAGES)):
            page = doc[i]
            try:
                textpage = page.get_textpage()
                out.append(textpage.get_text_range().replace("\r\n", "\n").replace("\r", "\n"))
                textpage.close()
            finally:
                page.close()
        return "\n".join(out)[:MAX_TEXT_CHARS]
    finally:
        doc.close()


def _match(name: str, options) -> str | None:
    want = name.strip().lower()
    return next((o for o in options if str(o).lower() == want), None)


def _scalar(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def ifc_values(path: str, selector: str) -> dict:
    """`{"values": [[entity name, value], ...]}` of `IfcType.PropertySet.Property` on every entity of the type,
    or `{"error": why}` naming what the model holds instead."""
    import ifcopenshell
    import ifcopenshell.util.element as ue

    parts = [p.strip() for p in selector.split(".")]
    if len(parts) != 3 or not all(parts):
        return {"error": "names no `IfcType.PropertySet.Property` after #, such as IfcWall.Pset_WallCommon.FireRating"}
    kind, pset, prop = parts
    model = ifcopenshell.open(path)
    try:
        items = model.by_type(kind)
    except RuntimeError:
        items = []
    if not items:
        types = sorted({p.is_a() for p in model.by_type("IfcProduct")})
        return {"error": f"has no {kind}; types: {', '.join(types[:30]) or 'none'}"}
    values, sets = [], set()
    for entity in items:
        psets = ue.get_psets(entity)
        sets.update(psets)
        found = _match(pset, psets)
        props = {k: v for k, v in psets[found].items() if k != "id"} if found else {}
        key = _match(prop, props)
        if key is not None and len(values) < MAX_VALUES:
            values.append([entity.Name or entity.GlobalId, _scalar(props[key])])
    if not values:
        return {"error": f"has no {kind} with {pset}.{prop}; property sets: {', '.join(sorted(sets)[:20]) or 'none'}"}
    return {"values": values}
