"""The `route` tool: the routing solver run in a serve worker, so routing needs no code in the task container."""

import json
import posixpath
import re

from ple.switches import enabled

TARGET = "workstation.solve:route_many"
TIMEOUT_SEC = 300
MAX_SECONDS = 240.0
MAX_CORNERS = 40
ROUTING = re.compile(r"\brout(?:e|es|ed|ing)\b", re.IGNORECASE)
OPTIONS = ("step", "clearance", "separation", "bend_cost", "rise_cost", "bounds", "max_bends", "keep_away")

SPEC = {
    "type": "function",
    "function": {
        "name": "route",
        "description": (
            "Routes runs (pipes, ducts, trays, cables) on an orthogonal 3D grid with A*: clear of every obstacle by"
            " clearance, apart from routes already placed by separation (centreline to centreline), with a cost per"
            " bend and per unit of rise and an optional bend limit. Requests are routed in turn, each keeping clear"
            " of the earlier ones. Boxes are [xmin, ymin, zmin, xmax, ymax, zmax] and points [x, y, z], in one"
            " length unit. Returns each route's corner points, length and bends, or why it failed and the nearest"
            " point reached; save_to writes the whole result as JSON in the task container."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "requests": {
                    "type": "array",
                    "description": "Each {name, start, goal}, optionally with its own clearance and separation.",
                    "items": {"type": "object"},
                },
                "obstacles": {
                    "type": "object",
                    "description": "Named boxes: {name: [xmin, ymin, zmin, xmax, ymax, zmax]}.",
                },
                "step": {"type": "number", "description": "Grid step; points should lie on it (default 1)."},
                "clearance": {"type": "number"},
                "separation": {"type": "number"},
                "bend_cost": {"type": "number"},
                "rise_cost": {"type": "number"},
                "bounds": {"type": "array", "items": {"type": "number"}, "description": "A box the routes stay in."},
                "max_bends": {"type": "integer"},
                "keep_away": {"type": "array", "description": "Polylines already placed.", "items": {"type": "array"}},
                "save_to": {"type": "string", "description": "A path in the task container for the JSON result."},
            },
            "required": ["requests"],
        },
    },
}


def tool_specs(session, workers) -> list[dict]:
    """The tool, for a task whose instruction asks for routing, when a worker pool is there."""
    wanted = ROUTING.search(getattr(session, "instruction", "") or "") is not None
    return [SPEC] if enabled("serveroute") and workers is not None and wanted else []


def _point(value, what: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 3 or not all(isinstance(v, int | float) for v in value):
        raise ValueError(f"{what} must be [x, y, z]")
    return [float(v) for v in value]


def _requests(value) -> list[dict]:
    if not isinstance(value, list) or not value:
        raise ValueError("requests must be a list of {name, start, goal}")
    out = []
    for n, req in enumerate(value, 1):
        if not isinstance(req, dict):
            raise TypeError(f"request {n} must be an object")
        name = str(req.get("name") or n)
        item = {
            "name": name,
            "start": _point(req.get("start"), f"{name}: start"),
            "goal": _point(req.get("goal"), f"{name}: goal"),
        }
        out.extend([{**item, **{k: float(req[k]) for k in ("clearance", "separation") if k in req}}])
    return out


def _obstacles(value) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise TypeError("obstacles must be {name: [xmin, ymin, zmin, xmax, ymax, zmax]}")
    for name, box in value.items():
        if not isinstance(box, list) or len(box) != 6 or not all(isinstance(v, int | float) for v in box):
            raise ValueError(f"obstacle {name} must be [xmin, ymin, zmin, xmax, ymax, zmax]")
    return value


def _number(v: float):
    return int(v) if float(v).is_integer() else round(float(v), 4)


def _summary(result: dict) -> str:
    lines = []
    for name in result.get("order") or []:
        r = result["routes"][name]
        if r.get("found"):
            corners = [[_number(c) for c in p] for p in r["path"][:MAX_CORNERS]]
            more = f" and {len(r['path']) - MAX_CORNERS} more corners" if len(r["path"]) > MAX_CORNERS else ""
            lines.append(
                f"- {name}: found, length {_number(r['length'])}, {r['bends']} bends: {json.dumps(corners)}{more}"
            )
        else:
            near = f"; nearest point reached {r['nearest']}" if r.get("nearest") else ""
            lines.append(f"- {name}: not found ({r.get('reason') or 'no path'}){near}")
    failed = result.get("failed") or []
    head = f"Routed {len(lines) - len(failed)} of {len(lines)}" + (
        " (retried with the first failure first)" if result.get("retried") else ""
    )
    return "\n".join([head + ":", *lines])


async def call(session, workers, args: dict) -> str:
    """Runs the solver in a worker and answers with each route; an error line the model can act on otherwise."""
    try:
        requests, obstacles = _requests(args.get("requests")), _obstacles(args.get("obstacles"))
    except (TypeError, ValueError) as exc:
        return f"error: {exc}"
    options = {k: args[k] for k in OPTIONS if args.get(k) is not None}
    payload = {"requests": requests, "obstacles": obstacles, "max_seconds_total": MAX_SECONDS, **options}
    result = await workers.call(TARGET, payload, timeout_sec=TIMEOUT_SEC)
    if not result.ok:
        return f"error: the solver did not finish: {str(result.error)[:300]}"
    reply = _summary(result.value)
    save_to = args.get("save_to")
    if isinstance(save_to, str) and save_to.strip():
        target = posixpath.normpath(posixpath.join(session.workdir, save_to.strip()))
        await session.write_file(target, json.dumps(result.value, default=str).encode())
        reply += f"\nThe whole result is saved to {target}."
    return reply
