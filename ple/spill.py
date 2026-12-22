"""Long tool outputs saved whole in the task container, so cutting one for the prompt loses nothing."""

import os
import posixpath
import re
import weakref

import taskbridge
from ple.container import atomic_write
from ple.switches import enabled

OUT_DIR = os.environ.get("PLE_OUTPUTS_DIR") or "/tmp/ple-outputs"  # tests keep it out of the host's /tmp
_counts: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def clip(text: str, limit: int) -> str:
    """The sample's cut: the head and tail of `text`, with the middle replaced by a count."""
    if len(text) <= limit:
        return text
    head = limit * 2 // 3
    return f"{text[:head]}\n[... {len(text) - limit} characters cut ...]\n{text[-(limit - head) :]}"


def _read_path(tool: str, args: dict | None) -> str | None:
    """The file a read_file call read, which already holds its whole output."""
    path = (args or {}).get("path")
    return path if tool == "read_file" and isinstance(path, str) and path.strip() else None


def _cut(text: str, limit: int, where: str) -> str:
    lines = text.count("\n") + (0 if text.endswith("\n") else 1)
    pointer = (
        f"\n[... {len(text)} characters, {lines} lines in all; {where}: search it with grep or read parts with"
        " sed -n 'A,Bp' in bash]\n"
    )
    head = limit * 2 // 3
    tail = limit - head - len(pointer)  # the tail takes what the head and the pointer leave
    return text[:head] + pointer + (text[-tail:] if tail > 0 else "")


async def keep_long(session, tool: str, text: str, limit: int, args: dict | None = None) -> str:
    """`text` when it fits in `limit`; otherwise its head and tail with a pointer to the whole text: the file
    itself for read_file, else a copy saved in the task container. When saving fails or `spill` is off: the
    sample's cut."""
    if len(text) <= limit or not enabled("spill"):
        return clip(text, limit)
    if (read := _read_path(tool, args)) is not None:
        return _cut(text, limit, f"the whole file is {read}")
    n = _counts[session] = _counts.get(session, 0) + 1  # taken before the write: outputs may be saved at once
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", tool)[:40] or "tool"
    path = posixpath.join(OUT_DIR, f"{n}-{name}.txt")
    try:
        await atomic_write(session, path, text.encode("utf-8", "replace"))
    except taskbridge.Cancelled:
        raise
    except Exception:  # noqa: BLE001 - without the file, the output is cut as the sample cuts it
        return clip(text, limit)
    return _cut(text, limit, f"the whole output is in {path}")
