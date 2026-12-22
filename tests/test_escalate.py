"""A second ignored nudge makes the next turns write-only (`escalate`); versions told apart by content
(`hashstamp`)."""

import pytest

from ple import orchestrator
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write
from tests.test_e2e_states import CAP, bash

ESCALATED = "only write_file, edit_file and commands that write files or run your generator will run"


def small(call, args):
    return chat_sse(tool_call=(call, args), usage=(1_000, 0, 0))


def tool_results(model):
    """Each tool result once, in order, from the last request that holds them all."""
    return [str(m["content"]) for m in model.requests[-1]["messages"] if m["role"] == "tool"]


async def ignoring(tmp_path, after, env=CAP):
    root = tmp_path / "work"
    root.mkdir(parents=True, exist_ok=True)
    (root / "input.txt").write_text("QX source text")
    target = root / "output" / "r.json"
    turns = [bash((84_000, 0, 0)), bash((17_000, 0, 0)), bash((17_000, 0, 0))]
    turns += after(root, target) + [chat_sse(text="done")]
    return await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env), target


def reads_then_writes(root, target):
    return [
        small("read_file", {"path": str(root / "input.txt")}),
        small("bash", {"command": f"cat {root / 'input.txt'}"}),
        small("bash", {"command": "python3 -c 'print(41 + 1)'"}),
        write(target, '{"a": 1}'),
        small("bash", {"command": "true"}),
        small("read_file", {"path": str(root / "input.txt")}),
    ]


async def test_an_ignored_reminder_makes_the_next_turns_write_only(tmp_path):
    (result, model, _), _ = await ignoring(tmp_path, reads_then_writes)
    assert any(ESCALATED in str(r["messages"][-1]["content"]) for r in model.requests)
    results = tool_results(model)
    read_first = next(r for r in results if "QX source text" in r or r.startswith("Refused: the deliverables"))
    assert read_first.startswith("Refused: the deliverables have not changed")
    assert any(r.startswith("exit code 0\n42") for r in results)  # a command that runs code is let through
    assert "QX source text" in results[-1]  # reading resumes after the new version
    assert any(line.startswith("ple: escalate: at ") for line in result.logs)
    assert "ple: escalate: refused read_file" in result.logs and "ple: escalate: refused bash" in result.logs
    assert "ple: escalate: ended (new version)" in result.logs


async def test_a_new_version_ends_write_only(tmp_path):
    (result, _, _), target = await ignoring(tmp_path, reads_then_writes)
    assert target.read_text() == '{"a": 1}'
    ended = result.logs.index("ple: escalate: ended (new version)")
    assert not [line for line in result.logs[ended:] if line.startswith("ple: escalate: refused")]


async def test_write_only_ends_after_its_share(tmp_path):
    def big_reads(root, target):
        return [chat_sse(tool_call=("bash", {"command": "true"}), usage=(17_000, 0, 0))] + [
            small("read_file", {"path": str(root / "input.txt")})
        ]

    (result, model, _), _ = await ignoring(tmp_path, big_reads)
    assert "ple: escalate: ended (share)" in result.logs
    assert "QX source text" in tool_results(model)[-1]


async def test_escalate_off_keeps_the_reminders(tmp_path):
    (result, model, _), _ = await ignoring(tmp_path, reads_then_writes, env={**CAP, "PLE_OFF": "escalate"})
    assert not any(ESCALATED in str(r["messages"][-1]["content"]) for r in model.requests)
    assert not [line for line in result.logs if line.startswith("ple: escalate")]
    assert "QX source text" in next(r for r in tool_results(model) if "QX" in r)


@pytest.mark.parametrize(
    ("command", "reads"),
    [
        ("cat spec.txt", True),
        ("grep -n QX spec.txt | head", True),
        ("ls -la 2>&1", True),
        ("sed -n '1,40p' notes.md > /dev/null", True),
        ("cat a.txt > b.txt", False),
        ("echo x >> log.txt", False),
        ("python3 build.py", False),
        ("cp draft.md /w/out/report.md", False),
        ("mkdir -p out && touch out/x", False),
        ("sed -i 's/a/b/' report.md", False),
        ("pandoc r.md -o r.docx", False),
        ("curl -T r.pdf https://store.invalid/r.pdf", False),
        ("curl https://store.invalid/list", False),  # not a known reader: let through
        ("wc -c /w/out/report.md", False),  # names a deliverable
        ("pdflatex report.tex", False),
        ("perl -ne print notes.txt", False),
        ("wget https://store.invalid/x", False),
        ("find . -name '*.md'", True),
        ("find . -name '*.tmp' -delete", False),
        ("awk '{print $2}' loads.csv | sort | uniq -c", True),
    ],
)
def test_reads_only_classifies_commands(command, reads):
    assert orchestrator.reads_only(command, ["/w/out/report.md"]) is reads


async def versions(tmp_path, first, second, env=CAP):
    target = tmp_path / "work" / "output" / "r.txt"
    turns = [
        write(target, first),
        chat_sse(tool_call=("bash", {"command": "sleep 1.2"}), usage=(1_000, 0, 0)),
        write(target, second),
        chat_sse(tool_call=("bash", {"command": "true"}), usage=(1_000, 0, 0)),
        chat_sse(text="done"),
    ]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    return [line for line in result.logs if line.startswith("ple: version: ")]


async def test_an_identical_rewrite_is_not_a_new_version(tmp_path):
    assert len(await versions(tmp_path, "QX one", "QX one")) == 1
    (tmp_path / "off").mkdir()
    assert len(await versions(tmp_path / "off", "QX one", "QX one", {**CAP, "PLE_OFF": "hashstamp"})) == 2


async def test_a_same_size_change_is_a_new_version(tmp_path):
    target = tmp_path / "work" / "output" / "r.txt"
    turns = [
        write(target, "QX one"),
        chat_sse(tool_call=("bash", {"command": "true"}), usage=(1_000, 0, 0)),
        write(target, "QX two"),
        chat_sse(tool_call=("bash", {"command": "true"}), usage=(1_000, 0, 0)),
        chat_sse(text="done"),
    ]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert len([line for line in result.logs if line.startswith("ple: version: ")]) == 2
