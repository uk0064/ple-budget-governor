"""The reviewer grade: a memo version graded in a clean side call breaks a tie at the issue desk."""

from ple import domain, grade, guard, orchestrator, sidecall
from tests.test_orchestrator import Spend as Used
from tests.test_orchestrator import run
from tests.test_subagent import Spend


class Reply:
    def __init__(self, text):
        self.text, self.usage, self.calls = text, None, {}


def grader(calls):
    async def stream(messages, choice, reserve, head):
        prompt = messages[-1]["content"]
        calls.append(prompt)
        if "Write the rubric" in prompt:
            return Reply("1. Conclusion first.\n2. Every load case addressed.")
        if "nearly" in prompt:
            return Reply('{"grade": 7}')
        return Reply('{"grade": 8}' if "thorough" in prompt else '{"grade": 4}')

    return stream


async def offers(tmp_path, versions, *, stage=0.72, checker=None):
    memo = tmp_path / "output" / "memo.md"
    calls, issued = [], []

    async def solve(session):
        sidecall.bind(session, grader(calls), None, Spend(), lambda: 60.0)
        if checker is not None:
            script = tmp_path / "check_memo.py"
            script.write_text(checker)
            await domain.call(session, "checker", {"script": str(script), "deliverable": str(memo)})
        await orchestrator.before_call(session, Used(spent_usd=0.30))
        await orchestrator.before_call(session, Used(spent_usd=stage))
        for text in versions:
            issued.append((await guard.desk_for(session).offer(str(memo), text.encode())).issued)

    await run(tmp_path, solve, f"Write a design memo to `{memo}`.")
    return issued, calls


async def test_a_better_graded_memo_wins_a_tie(tmp_path):
    issued, calls = await offers(
        tmp_path, ["# Memo\nA thorough review.\n", "# Memo\nShort.\n", "# Memo\nA thorough one.\n"]
    )
    assert issued == [True, False, True]
    assert sum("Write the rubric" in c for c in calls) == 1  # one rubric a trial
    graded = [c for c in calls if "Write the rubric" not in c]
    assert all("Every load case addressed" in c and "Write a design memo" in c for c in graded)


async def test_grades_are_cached_and_capped(tmp_path):
    versions = ["# Memo\nA thorough review.\n", "# Memo\nA thorough review.\n"]
    versions += [f"# Memo\nShort {n}.\n" for n in range(grade.MOST + 2)]
    issued, calls = await offers(tmp_path, versions)
    graded = [c for c in calls if "Write the rubric" not in c]
    assert len(graded) == grade.MOST  # the repeated version was graded once; past the cap nothing is graded
    assert issued[-1]  # past the cap the desk ranks by parsing alone


async def test_no_grade_before_the_check_stage(tmp_path):
    issued, calls = await offers(tmp_path, ["# Memo\nA thorough review.\n", "# Memo\nShort.\n"], stage=0.40)
    assert issued == [True, True] and calls == []


async def test_reviewgrade_off_never_grades(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "reviewgrade")
    issued, calls = await offers(tmp_path, ["# Memo\nA thorough review.\n", "# Memo\nShort.\n"])
    assert issued == [True, True] and calls == []


async def test_a_grade_a_little_lower_does_not_refuse_a_revision(tmp_path):
    issued, _ = await offers(tmp_path, ["# Memo\nA thorough review.\n", "# Memo\nA nearly done review.\n"])
    assert issued == [True, True]  # 7 against 8 is within the grader's noise, so the newer version stands


COUNTS_PASSES = (
    "import json, sys\nn = open(sys.argv[1]).read().count('PASS')\nprint(json.dumps({'passed': n, 'failed': 0}))\n"
)


async def test_no_grade_is_asked_when_the_checks_decide(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checkertest")  # a checker that counts passes cannot fail a sample
    versions = ["# Memo\nPASS PASS. A thorough review.\n", "# Memo\nPASS PASS PASS. Short.\n"]
    issued, calls = await offers(tmp_path, versions, checker=COUNTS_PASSES)
    assert issued == [True, True] and calls == []
