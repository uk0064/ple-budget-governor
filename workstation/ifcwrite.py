"""An IFC model written from a JSON description (ifcopenshell), or elements added to an existing model."""

import math

LENGTH_UNITS = {"m": "METRE", "mm": ("MILLI", "METRE"), "cm": ("CENTI", "METRE"), "ft": "FOOT", "in": "INCH"}
MAX_ELEMENTS = 5_000


class SpecError(ValueError):
    pass


def _api():
    """ifcopenshell.api with the submodules this module calls loaded (each must be imported by name)."""
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.context
    import ifcopenshell.api.geometry
    import ifcopenshell.api.project
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.api.spatial
    import ifcopenshell.api.unit

    return ifcopenshell.api


def _numbers(value, n: int, what: str) -> list[float]:
    if not isinstance(value, list | tuple) or len(value) != n:
        raise SpecError(f"{what} must be a list of {n} numbers")
    try:
        out = [float(v) for v in value]
    except (TypeError, ValueError):
        raise SpecError(f"{what} must be a list of {n} numbers") from None
    if not all(math.isfinite(v) for v in out):
        raise SpecError(f"{what} must be finite numbers")
    return out


def _matrix(origin, z_axis=(0.0, 0.0, 1.0)):
    import numpy as np

    z = np.array(z_axis, dtype=float)
    z = z / np.linalg.norm(z)
    helper = np.array([0.0, 0.0, 1.0]) if abs(z[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    x = np.cross(helper, z)
    x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, origin
    return m


def _new_model(spec: dict):
    api = _api()

    schema = str(spec.get("schema") or "IFC4").upper()
    if schema not in ("IFC4", "IFC2X3", "IFC4X3"):
        raise SpecError(f"schema must be IFC4, IFC2X3 or IFC4X3, not {schema}")
    model = api.project.create_file(version=schema)
    project = api.root.create_entity(model, ifc_class="IfcProject", name=str(spec.get("project") or "Project"))
    unit = str(spec.get("units") or "m").lower()
    if unit not in LENGTH_UNITS:
        raise SpecError(f"units must be one of {', '.join(LENGTH_UNITS)}, not {unit}")
    name = LENGTH_UNITS[unit]
    if isinstance(name, tuple):
        length = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix=name[0], Name=name[1])
        api.unit.assign_unit(model, units=[length])
    elif name == "METRE":
        api.unit.assign_unit(model, length={"is_metric": True, "raw": "METERS"})
    else:
        api.unit.assign_unit(model, length={"is_metric": False, "raw": "FEET" if unit == "ft" else "INCHES"})
    ctx = api.context.add_context(model, context_type="Model")
    api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx
    )
    site = api.root.create_entity(model, ifc_class="IfcSite", name=str(spec.get("site") or "Site"))
    api.aggregate.assign_object(model, products=[site], relating_object=project)
    building = api.root.create_entity(model, ifc_class="IfcBuilding", name=str(spec.get("building") or "Building"))
    api.aggregate.assign_object(model, products=[building], relating_object=site)
    for product in (site, building):
        api.geometry.edit_object_placement(model, product=product, matrix=_matrix((0, 0, 0)), is_si=False)
    return model


def _body(model):
    import ifcopenshell.util.representation as ur

    found = ur.get_context(model, "Model", "Body", "MODEL_VIEW")
    if found is not None:
        return found
    api = _api()

    parent = ur.get_context(model, "Model") or api.context.add_context(model, context_type="Model")
    return api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=parent
    )


def _storeys(model, spec: dict) -> dict:
    api = _api()

    found = {s.Name: s for s in model.by_type("IfcBuildingStorey")}
    buildings = model.by_type("IfcBuilding")
    for item in spec.get("storeys") or []:
        if not isinstance(item, dict) or not str(item.get("name") or "").strip():
            raise SpecError("each storey needs a name")
        name = str(item["name"]).strip()
        try:
            elevation = float(item.get("elevation") or 0.0)
        except (TypeError, ValueError):
            raise SpecError(f"storey {name}: elevation must be a number") from None
        if name in found:
            continue
        if not buildings:
            raise SpecError("the base model has no IfcBuilding to put a storey in")
        storey = api.root.create_entity(model, ifc_class="IfcBuildingStorey", name=name)
        storey.Elevation = elevation
        api.aggregate.assign_object(model, products=[storey], relating_object=buildings[0])
        api.geometry.edit_object_placement(model, product=storey, matrix=_matrix((0, 0, elevation)), is_si=False)
        found[name] = storey
    return found


def _element(model, body, storeys: dict, item: dict) -> str:
    import ifcopenshell

    api = _api()

    if not isinstance(item, dict):
        raise SpecError("each element must be an object")
    kind, name = str(item.get("type") or "").strip(), str(item.get("name") or "").strip()
    try:
        ifcopenshell.ifcopenshell_wrapper.schema_by_name(model.schema).declaration_by_name(kind)
    except Exception:  # noqa: BLE001 - an unknown class name is the model's mistake to fix
        raise SpecError(f"{kind or '(no type)'} is not an IFC class in {model.schema}") from None
    storey = storeys.get(str(item.get("storey") or "").strip())
    if storey is None:
        raise SpecError(f"{name or kind}: no storey {item.get('storey')!r}; storeys: {', '.join(storeys) or 'none'}")
    product = api.root.create_entity(model, ifc_class=kind, name=name or None)
    api.spatial.assign_container(model, products=[product], relating_structure=storey)
    if "from" in item or "to" in item:
        start, end = _numbers(item.get("from"), 3, f"{name}: from"), _numbers(item.get("to"), 3, f"{name}: to")
        axis = [b - a for a, b in zip(start, end, strict=True)]
        depth = math.sqrt(sum(a * a for a in axis))
        if depth <= 0:
            raise SpecError(f"{name}: from and to are the same point")
        if item.get("diameter") is not None:
            radius = float(item["diameter"]) / 2
            profile = model.create_entity("IfcCircleProfileDef", ProfileType="AREA", Radius=radius)
        else:
            w, h = _numbers(item.get("size"), 2, f"{name}: size (or diameter)")
            profile = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=w, YDim=h)
        placement = _matrix(start, axis)
    elif "at" in item or "box" in item:
        at, box = _numbers(item.get("at"), 3, f"{name}: at"), _numbers(item.get("box"), 3, f"{name}: box")
        if min(box) <= 0:
            raise SpecError(f"{name}: box sizes must be positive")
        profile = model.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=box[0], YDim=box[1])
        placement, depth = _matrix([at[0] + box[0] / 2, at[1] + box[1] / 2, at[2]]), box[2]
    else:
        profile, placement, depth = None, None, 0.0
    if profile is not None:
        rep = api.geometry.add_profile_representation(model, context=body, profile=profile, depth=depth)
        api.geometry.assign_representation(model, product=product, representation=rep)
        api.geometry.edit_object_placement(model, product=product, matrix=placement, is_si=False)
    psets = item.get("psets") or {}
    if not isinstance(psets, dict):
        raise SpecError(f"{name}: psets must be an object of property sets")
    for set_name, props in psets.items():
        if not isinstance(props, dict):
            raise SpecError(f"{name}: property set {set_name} must be an object")
        pset = api.pset.add_pset(model, product=product, name=str(set_name))
        api.pset.edit_pset(model, pset=pset, properties=dict(props))
    return kind


def write(path: str, spec: dict, base: str | None = None) -> dict:
    """Writes the model `spec` describes to `path`, added to the model at `base` when given.
    `{"summary": ...}`, or `{"error": why}` for a description that cannot be written."""
    import ifcopenshell

    try:
        if not isinstance(spec, dict):
            raise SpecError("spec must be an object with storeys and elements")
        model = ifcopenshell.open(base) if base else _new_model(spec)
        elements = spec.get("elements") or []
        if not isinstance(elements, list) or len(elements) > MAX_ELEMENTS:
            raise SpecError(f"elements must be a list of at most {MAX_ELEMENTS}")
        storeys, body = _storeys(model, spec), _body(model)
        counts: dict[str, int] = {}
        for item in elements:
            kind = _element(model, body, storeys, item)
            counts[kind] = counts.get(kind, 0) + 1
    except SpecError as exc:
        return {"error": str(exc)}
    model.write(path)
    made = ", ".join(f"{k} {n}" for k, n in sorted(counts.items())) or "no new elements"
    return {"summary": f"{model.schema} model; storeys {', '.join(storeys) or 'none'}; added {made}"}
