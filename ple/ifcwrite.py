"""The `ifc_write` tool: an IFC model the task must issue, written in a serve worker from a description."""

import contextlib
import os
import posixpath
import tempfile
from pathlib import Path

from ple.switches import enabled

TARGET = "workstation.ifcwrite:write"
TIMEOUT_SEC = 300

SPEC = {
    "type": "function",
    "function": {
        "name": "ifc_write",
        "description": (
            "Writes an IFC model from a description, or adds elements to an existing model (base), and saves it at"
            " save_to; at a graded path it is issued only if it ranks at least as high as the version there. The"
            ' description: {"schema": "IFC4", "project": name, "units": "m"|"mm"|"cm"|"ft"|"in", "storeys":'
            ' [{"name", "elevation"}], "elements": [{"type": an IFC class such as IfcWall or IfcPipeSegment,'
            ' "name", "storey", either "at": [x, y, z] with "box": [dx, dy, dz], or "from": [x, y, z] and "to":'
            ' [x, y, z] with "diameter" or "size": [w, h], and "psets": {"SetName": {"Property": value}}}]}.'
            " Lengths are in the model's unit; a base model keeps its schema and units."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "save_to": {"type": "string", "description": "Where to save the model."},
                "spec": {"type": "object", "description": "The model's storeys and elements."},
                "base": {"type": "string", "description": "An existing IFC file to add the elements to."},
            },
            "required": ["save_to", "spec"],
        },
    },
}


def tool_specs(session, deliverables: list[str]) -> list[dict]:
    """The tool, when the task asks for an IFC file and a worker pool is there."""
    wanted = any(p.lower().endswith(".ifc") for p in deliverables)
    return [SPEC] if enabled("ifcwrite") and wanted else []


async def call(session, workers, args: dict) -> str:
    """Writes the model and issues it; an error line the model can act on otherwise."""
    from ple import guard  # the guard imports the records, which offer this tool

    save_to, spec, base = args.get("save_to"), args.get("spec"), args.get("base")
    if not isinstance(save_to, str) or not save_to.strip().lower().endswith(".ifc"):
        return "error: save_to must be a path ending in .ifc"
    if not isinstance(spec, dict):
        return "error: spec must be an object with storeys and elements"
    target = posixpath.normpath(posixpath.join(session.workdir, save_to.strip()))
    local_base = None
    paths = []
    try:
        if base:
            data = await session.read_file(posixpath.normpath(posixpath.join(session.workdir, str(base))))
            fd, local_base = tempfile.mkstemp(prefix="ple-ifc-", suffix=".ifc")
            paths.append(local_base)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        fd, out = tempfile.mkstemp(prefix="ple-ifc-", suffix=".ifc")
        os.close(fd)
        paths.append(out)
        result = await workers.call(TARGET, {"path": out, "spec": spec, "base": local_base}, timeout_sec=TIMEOUT_SEC)
        if not result.ok:
            return f"error: the model could not be written: {str(result.error)[:300]}"
        if "error" in result.value:
            return f"error: {result.value['error']}"
        model = Path(out).read_bytes()
    finally:
        for path in paths:
            with contextlib.suppress(OSError):
                os.unlink(path)
    summary = result.value.get("summary", "")
    desk = guard.desk_for(session)
    if desk is not None and desk.covers(target):
        return f"{(await desk.offer(target, model)).reason} ({summary})"
    await session.write_file(target, model)
    return f"saved {target}: {summary}"
