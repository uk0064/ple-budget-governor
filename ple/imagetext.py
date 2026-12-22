"""read_file on an image file answers with the text OCR reads from it, marked inferred, instead of a binary notice.

A drawing or scanned sheet shipped as a picture is otherwise closed to a model that reads files as text. The
OCR runs in a worker (the same digest the project index uses); when it fails, read_file answers as before.
"""

import contextlib
import os
import posixpath
import sys
import tempfile

import taskbridge
from ple import guard, trace
from ple.switches import enabled

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp")
TIMEOUT_SEC = 180
HEAD = (
    "{path}: text read from the image by OCR ({lines} lines). It is inferred: check a value against another"
    " source where one exists, and say it was read from the drawing where none does.\n"
)

READ_FILE_NOTE = (
    " An image file (PNG, JPEG, TIFF, BMP, GIF or WebP) answers with the text OCR reads from it, marked inferred."
)


def tool_specs(tools: list[dict]) -> list[dict]:
    """A copy of `tools` in which read_file says that an image answers with its OCR text, when `imagetext` is on;
    a plain copy when it is off. A model that is never told reads drawings as pixels instead. Never raises."""
    try:
        if not (enabled("imagetext") and enabled("guard")):  # the OCR runs in the guard's workers
            return list(tools)
        out = []
        for spec in tools:
            fn = spec.get("function") or {}
            if fn.get("name") == "read_file":
                spec = {**spec, "function": {**fn, "description": str(fn.get("description") or "") + READ_FILE_NOTE}}
            out.append(spec)
        return out
    except Exception as exc:  # noqa: BLE001 - the sample's tool list is better than a trial that ends
        print(f"ple: image text description skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return list(tools)


async def read_image(session, path: str, data: bytes) -> str | None:
    """The OCR text of the image at `path` (its bytes in `data`), or None to keep the sample's binary notice:
    the switch is off, the file is not an image, or OCR failed. Never raises except on cancellation."""
    if not enabled("imagetext") or not path.lower().endswith(IMAGE_EXTENSIONS):
        return None
    try:
        return await _read(session, path, data)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the sample's answer is better than a trial that ends
        print(f"ple: image text skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        trace.note(session, "imagetext", f"{path}: failed: {type(exc).__name__}: {exc}"[:300])
        return None


async def _read(session, path: str, data: bytes) -> str | None:
    state = guard.state_for(session)
    if state is None or state.workers is None:
        return None
    fd, local = tempfile.mkstemp(prefix="ple-image-", suffix=posixpath.splitext(path.lower())[1])
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        result = await state.workers.call(
            "workstation.digest:digest", {"path": local, "name": local}, timeout_sec=TIMEOUT_SEC
        )
    finally:
        with contextlib.suppress(OSError):
            os.unlink(local)
    found = result.value if result.ok and isinstance(result.value, dict) else {}
    text = "\n".join(str(part.get("text") or "") for part in found.get("parts") or []).strip()
    error = result.error if not result.ok else found.get("error")
    if error or not text:
        trace.note(session, "imagetext", f"{path}: failed: {error or 'no text read'}"[:300])
        return None
    lines = text.count("\n") + 1
    trace.note(session, "imagetext", f"{path}: {lines} lines")
    return HEAD.format(path=path, lines=lines) + text
