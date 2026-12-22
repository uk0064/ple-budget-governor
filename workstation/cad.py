"""CAD drawings (DXF, with ezdxf) and building models (IFC, with ifcopenshell): counts, text, units and geometry."""

import math
from collections import Counter
from itertools import pairwise

from workstation.digest import chunks

INSUNITS = {1: "in", 2: "ft", 3: "mi", 4: "mm", 5: "cm", 6: "m", 7: "km", 9: "mil", 10: "yd", 14: "dm"}
IFC_UNITS = {"millimetre": "mm", "centimetre": "cm", "metre": "m", "foot": "ft", "inch": "in"}
MAX_PSET_PRODUCTS = 500
MAX_PSET_CHARS = 300


def _point(e) -> tuple[float, float]:
    for name in ("insert", "defpoint"):  # a point at the origin is falsy, so test for presence, not truth
        if e.dxf.is_supported(name):
            p = e.dxf.get(name)
            if p is not None:
                return round(float(p[0]), 1), round(float(p[1]), 1)
    return 0.0, 0.0


MAX_GEOMETRY_LAYERS = 30  # layers named in the summary line; the geometry table holds them all
OUTLINE_HEADER = ["layer", "handle", "vertices", "area", "xmin", "ymin", "xmax", "ymax"]


def _num(x: float) -> str:
    return f"{round(x, 2):g}"


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


class _Geometry:
    """Lengths and closed areas of model-space entities by layer (block contents are not counted)."""

    def __init__(self) -> None:
        self.layers: dict[str, list[float]] = {}  # layer -> [entities, length, closed, area]
        self.outlines: list[list[str]] = []
        self.closed = 0
        self.arcs = 0  # polylines with arc segments, measured along their chords
        self.odd = 0  # entities that could not be measured

    def add(self, e, layer: str, max_rows: int) -> None:
        try:
            self._add(e, layer, max_rows)
        except Exception:  # noqa: BLE001 - an odd entity is counted and left out of the totals
            self.odd += 1

    def _add(self, e, layer: str, max_rows: int) -> None:
        kind = e.dxftype()
        if kind == "LINE":
            s, t = e.dxf.start, e.dxf.end
            self._count(layer, math.dist((s[0], s[1]), (t[0], t[1])))
        elif kind == "ARC":
            span = (e.dxf.end_angle - e.dxf.start_angle) % 360 or 360
            self._count(layer, math.radians(span) * e.dxf.radius)
        elif kind == "CIRCLE":
            self._count(layer, 2 * math.pi * e.dxf.radius)
        elif kind == "LWPOLYLINE":
            raw = list(e.get_points("xyb"))
            if any(p[2] for p in raw):
                self.arcs += 1
            self._polyline(e, layer, [(p[0], p[1]) for p in raw], bool(e.closed), max_rows)
        elif kind == "POLYLINE" and (e.is_2d_polyline or e.is_3d_polyline):
            vertices = list(e.vertices)
            if any(v.dxf.get("bulge", 0) for v in vertices):
                self.arcs += 1
            points = [(v.dxf.location[0], v.dxf.location[1]) for v in vertices]
            self._polyline(e, layer, points, bool(e.is_closed), max_rows)

    def _count(self, layer: str, length: float, area: float | None = None) -> None:
        row = self.layers.setdefault(layer, [0, 0.0, 0, 0.0])
        row[0] += 1
        row[1] += length
        if area is not None:
            row[2] += 1
            row[3] += area

    def _polyline(self, e, layer: str, points: list[tuple[float, float]], closed: bool, max_rows: int) -> None:
        if len(points) < 2:
            return
        ring = [*points, points[0]] if closed else points
        length = sum(math.dist(a, b) for a, b in pairwise(ring))
        if not closed or len(points) < 3:
            self._count(layer, length)
            return
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in pairwise(ring))) / 2
        self._count(layer, length, area)
        self.closed += 1
        if len(self.outlines) < max_rows:
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            box = [_num(v) for v in (min(xs), min(ys), max(xs), max(ys))]
            self.outlines.append([layer, str(e.dxf.handle), str(len(points)), _num(area), *box])

    def _ranked(self) -> list[tuple[str, list[float]]]:
        return sorted(self.layers.items(), key=lambda kv: -kv[1][1])

    def summary(self, units: str | None) -> str | None:
        if not self.layers:
            return None
        u = units or "units"
        shown = []
        for layer, (n, length, closed, area) in self._ranked()[:MAX_GEOMETRY_LAYERS]:
            item = f"{layer} {_plural(int(n), 'entity', 'entities')} {_num(length)} {u}"
            if closed:
                item += f", {_plural(int(closed), 'closed outline', 'closed outlines')} {_num(area)} sq {u}"
            shown.append(item)
        rest = len(self.layers) - MAX_GEOMETRY_LAYERS
        return (
            f"Geometry by layer (model space, {units or 'units not set'}): "
            + "; ".join(shown)
            + (f"; and {rest} more layers" if rest > 0 else "")
        )

    def tables(self, notes: list[str]) -> list[dict]:
        if self.odd:
            notes.append(f"{self.odd} entities could not be measured")
        if self.arcs:
            notes.append(f"{self.arcs} polylines have arc segments, measured along their chords")
        if not self.layers:
            return []
        rows = [["layer", "entities", "length", "closed", "area"]]
        rows += [[k, str(int(n)), _num(ln), str(int(c)), _num(a)] for k, (n, ln, c, a) in self._ranked()]
        found = [{"id": "geometry", "part": "summary1", "rows": rows}]
        if self.closed:
            outlines = {"id": "outlines", "part": "summary1", "rows": [OUTLINE_HEADER, *self.outlines]}
            if self.closed > len(self.outlines):
                outlines.update(cut=True, rows_total=self.closed + 1)
                notes.append(f"outlines table cut at {len(self.outlines)} of {self.closed} closed outlines")
            found.append(outlines)
        return found


def digest_dxf(path: str, d: dict, limits: dict) -> None:
    import ezdxf
    from ezdxf import recover

    try:
        doc = ezdxf.readfile(path)
    except ezdxf.DXFStructureError:
        doc, auditor = recover.readfile(path)
        d["quality"]["notes"].append(f"drawing recovered with {len(auditor.errors)} errors")
    code = doc.header.get("$INSUNITS", 0)
    d["quality"]["units"] = INSUNITS.get(code)
    layers: Counter = Counter()
    blocks: Counter = Counter()  # top-level inserts in model space
    paper: Counter = Counter()  # inserts in paper space (title blocks, sheet views)
    rows = [["block", "layer", "layout", "x", "y"]]
    inserts = 0
    lines: list[str] = []
    odd_dimensions = 0
    geometry = _Geometry()
    for layout in doc.layouts:
        for e in layout:
            layer = e.dxf.get("layer", "0")
            if layout.name == "Model":
                layers[layer] += 1
                geometry.add(e, layer, limits["max_rows"])
            kind = e.dxftype()
            if kind == "INSERT":
                name = e.dxf.name
                (blocks if layout.name == "Model" else paper)[name] += 1
                inserts += 1
                x, y = _point(e)
                if len(rows) <= limits["max_rows"]:
                    rows.append([name, layer, layout.name, f"{x:g}", f"{y:g}"])
                tags = ", ".join(f"{a.dxf.tag}={a.dxf.text}" for a in e.attribs if a.dxf.text)
                if tags:
                    lines.append(f"block {name} {tags} [{layer} @ {x:g},{y:g}]")
            elif kind in ("TEXT", "ATTRIB"):
                x, y = _point(e)
                lines.append(f"{e.dxf.text} [{layer} @ {x:g},{y:g}]")
            elif kind == "MTEXT":
                x, y = _point(e)
                lines.append(f"{e.plain_text()} [{layer} @ {x:g},{y:g}]")
            elif kind == "DIMENSION":
                try:
                    value = e.get_measurement()
                except Exception:  # noqa: BLE001 - an odd dimension is counted and left out
                    odd_dimensions += 1
                else:
                    shown = f"{value:g}" if isinstance(value, float | int) else str(value)
                    text = e.dxf.get("text", "")
                    lines.append(
                        f"dimension {shown}" + (f" (shown as {text})" if text and text != "<>" else "") + f" [{layer}]"
                    )
    if odd_dimensions:
        d["quality"]["notes"].append(f"{odd_dimensions} dimensions could not be measured")
    units = d["quality"]["units"] or "not set"
    summary = [
        f"DXF drawing, units {units}",
        "Layers (model space entities): " + ", ".join(f"{k} {v}" for k, v in layers.most_common()),
        "Blocks in model space (top-level inserts): "
        + (", ".join(f"{k} {v}" for k, v in blocks.most_common()) or "none"),
    ]
    if paper:
        summary.append("Blocks in paper space: " + ", ".join(f"{k} {v}" for k, v in paper.most_common()))
    if line := geometry.summary(d["quality"]["units"]):
        summary.append(line)
    table = {"id": "inserts", "part": "summary1", "rows": rows}
    if inserts > len(rows) - 1:
        table.update(cut=True, rows_total=inserts + 1)
        d["quality"]["notes"].append(f"inserts table cut at {len(rows) - 1} of {inserts} inserts")
    d["parts"] = chunks("\n".join(summary) + "\n", "summary", "drawing summary") + chunks(
        "\n".join(lines) + "\n", "text", "drawing text"
    )
    d["tables"] = [table, *geometry.tables(d["quality"]["notes"])]


def _unit(model) -> str | None:
    import ifcopenshell.util.unit as uu

    unit = uu.get_project_unit(model, "LENGTHUNIT")
    if unit is None:
        return None
    name = uu.get_full_unit_name(unit).lower()
    return IFC_UNITS.get(name, name)


def digest_ifc(path: str, d: dict, limits: dict) -> None:
    import ifcopenshell
    import ifcopenshell.util.element as ue

    model = ifcopenshell.open(path)
    d["quality"]["units"] = _unit(model)
    products = model.by_type("IfcProduct")
    counts = Counter(p.is_a() for p in products)
    storeys = [
        f"{s.Name or s.GlobalId}"
        + (f" (elevation {s.Elevation:g})" if getattr(s, "Elevation", None) is not None else "")
        for s in model.by_type("IfcBuildingStorey")
    ]
    summary = [
        f"IFC model, schema {model.schema}, length unit {d['quality']['units'] or 'not set'}",
        "Products: " + ", ".join(f"{k} {v}" for k, v in counts.most_common()),
        "Storeys: " + (", ".join(storeys) or "none"),
    ]
    rows = [["type", "global_id", "name", "storey"]]
    lines = []
    for n, p in enumerate(products):
        container = ue.get_container(p)
        storey = (container.Name or container.GlobalId) if container is not None else ""
        line = f"{p.is_a()} {p.GlobalId} {p.Name or ''} storey={storey}".rstrip()
        if n < MAX_PSET_PRODUCTS:
            psets = ue.get_psets(p)
            if psets:
                line += " psets: " + str(psets)[:MAX_PSET_CHARS]
        lines.append(line)
        if len(rows) <= limits["max_rows"]:
            rows.append([p.is_a(), p.GlobalId, p.Name or "", storey])
    if len(products) > MAX_PSET_PRODUCTS:
        d["quality"]["notes"].append(f"property sets read for the first {MAX_PSET_PRODUCTS} products")
    d["parts"] = chunks("\n".join(summary) + "\n", "summary", "model summary") + chunks(
        "\n".join(lines) + "\n", "elements", "model elements"
    )
    table = {"id": "elements", "part": "elements1", "rows": rows}
    if len(products) > len(rows) - 1:
        table.update(cut=True, rows_total=len(products) + 1)
        d["quality"]["notes"].append(f"elements table cut at {len(rows) - 1} of {len(products)} products")
    d["tables"] = [table]
