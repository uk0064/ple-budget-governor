"""Sub-agents: one question about the project answered in a conversation of its own.

The model hands a search across many files to `delegate` and gets back a short answer with its sources, so
what the helper read never enters the main conversation. The helper may only read (`read_file` and the index
tools); anything else is refused. It makes at most MAX_CALLS model calls, the last with tools closed.
"""

import json
import sys

import taskbridge
from ple import guard, sidecall, trace
from ple.switches import enabled

MAX_CALLS = 8
ANSWER_CHARS = 2_000
READING = ("read_file", "kb_search", "kb_read", "kb_table", "kb_refs", "kb_count")
SYSTEM = (
    "You answer one question for an engineer working on a task in {workdir}, from the project's files. Read"
    " with read_file and the kb_ tools; you cannot write files, run commands or use apps. Answer in at most"
    " 300 words: the answer first, then the file and page or section of each fact. Say plainly what you could"
    " not find."
)
LAST_CALL = "Answer now, from what you have read."
SPEC = {
    "type": "function",
    "function": {
        "name": "delegate",
        "description": (
            "Ask a helper one question about the project's documents. It searches and reads them in a"
            " conversation of its own and returns a short answer with sources, so long reading stays out of"
            " yours. It can only read; it cannot write files or run commands."
        ),
        "parameters": {
            "type": "object",
            "properties": {"question": {"type": "string", "description": "One specific question."}},
            "required": ["question"],
        },
    },
}


def tool_specs(session) -> list[dict]:
    """The `delegate` tool, with the switch on and the guard's trial state there to keep its spend."""
    return [SPEC] if enabled("subagents") and guard.state_for(session) is not None else []


def _arguments(call: dict) -> dict | str:
    try:
        args = json.loads(call.get("arguments") or "{}")
    except ValueError:
        call["arguments"] = "{}"
        return "error: the arguments are not valid JSON"
    return args if isinstance(args, dict) else "error: the arguments must be a JSON object"


async def delegate(session, args: dict, run_tool, clean=str.strip) -> str:
    """The helper's answer to `args["question"]`, clipped; a short failure line when there is none."""
    try:
        return await _delegate(session, args, run_tool, clean)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the main loop goes on without the answer
        print(f"ple: sub-agent failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return f"sub-agent: no answer ({type(exc).__name__})"


async def _delegate(session, args: dict, run_tool, clean) -> str:
    question = str(args.get("question") or "").strip()
    if not question:
        return "error: delegate needs a question"
    trace.note(session, "delegate")
    messages = [
        {"role": "system", "content": SYSTEM.format(workdir=getattr(session, "workdir", "the work folder"))},
        {"role": "user", "content": question},
    ]
    for turn in range(MAX_CALLS):
        last = turn == MAX_CALLS - 1
        if last:
            messages.append({"role": "user", "content": LAST_CALL})
        reply = await sidecall.ask(session, messages, tools=not last)
        if reply is None:
            return "sub-agent: no answer (the call failed or the budget is nearly spent)"
        if reply.text or reply.calls:
            messages.append(reply.message())
        if not reply.calls or last:
            answer = clean(reply.text or "")
            return f"sub-agent answer:\n{answer[:ANSWER_CHARS]}" if answer else "sub-agent: no answer"
        for call in reply.calls.values():
            parsed = _arguments(call)
            if isinstance(parsed, str):
                result = parsed
            elif call["name"] not in READING:
                result = (
                    f"error: {call['name']} is not available to the sub-agent; it can only read ({', '.join(READING)})"
                )
            else:
                result = await run_tool(call["name"], parsed)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
    return "sub-agent: no answer"
