import asyncio

import pytest

from ple.issue import IssueDesk, Score, compare
from ple.manifest import extract
from ple.workers import Workers
from tests.container import SandboxContainer


@pytest.fixture
def setup(tmp_path):
    manifest = extract("Write your result to `out/a.json`.", str(tmp_path))
    desk = IssueDesk(SandboxContainer(tmp_path), manifest, Workers())
    path = tmp_path / "out" / "a.json"
    return desk, path, str(path)


def test_compare_order_and_unknowns_are_neutral():
    assert compare((True, Score()), (False, Score()))[0] == 1
    assert compare((True, Score(hard_passed=3)), (True, Score(hard_passed=5)))[0] == -1
    assert compare((True, Score(hard_passed=5, violation=1.0)), (True, Score(hard_passed=5, violation=2.0)))[0] == 1
    assert compare((True, Score(objective=9.0)), (True, Score(hard_passed=5, objective=1.0)))[0] == 1
    assert compare((True, Score(grade=5.0)), (True, Score(grade=9.0))) == (-1, "grade")
    assert compare((True, Score(grade=7.0)), (True, Score(grade=8.0))) == (0, "tie")  # within the grader's noise
    assert compare((True, Score()), (True, Score()))[0] == 0


async def test_first_candidate_is_issued_even_if_it_does_not_parse(setup):
    desk, path, p = setup
    offer = await desk.offer(p, b"{broken")
    assert offer.issued
    assert "does not parse" in offer.reason
    assert path.read_bytes() == b"{broken"


async def test_parsing_candidate_replaces_broken_and_broken_never_replaces_parsing(setup):
    desk, path, p = setup
    await desk.offer(p, b"{broken")
    assert (await desk.offer(p, b'{"a": 1}')).issued
    offer = await desk.offer(p, b"{again broken")
    assert not offer.issued
    assert "ranks higher" in offer.reason
    assert path.read_bytes() == b'{"a": 1}'


async def test_tie_goes_to_newer_candidate(setup):
    desk, path, p = setup
    await desk.offer(p, b'{"a": 1}')
    assert (await desk.offer(p, b'{"a": 2}')).issued
    assert path.read_bytes() == b'{"a": 2}'


async def test_checked_better_score_is_not_replaced_by_unchecked_worse(setup):
    desk, path, p = setup
    await desk.offer(p, b'{"v": 1}', Score(hard_passed=5))
    assert not (await desk.offer(p, b'{"v": 2}', Score(hard_passed=4))).issued
    assert path.read_bytes() == b'{"v": 1}'


async def test_desk_reranks_file_changed_outside_it(setup):
    desk, path, p = setup
    await desk.offer(p, b"{broken")
    path.write_bytes(b'{"from": "bash"}')
    offer = await desk.offer(p, b"{still broken")
    assert not offer.issued
    assert path.read_bytes() == b'{"from": "bash"}'


async def test_directory_at_the_path_is_refused_not_raised(setup):
    desk, path, p = setup
    path.mkdir(parents=True)
    offer = await desk.offer(p, b'{"a": 1}')
    assert not offer.issued
    assert "directory" in offer.reason


async def test_concurrent_offers_to_one_path_are_serialized(setup):
    desk, path, p = setup
    offers = await asyncio.gather(*(desk.offer(p, f'{{"n": {i}}}'.encode()) for i in range(4)))
    assert all(o.issued for o in offers)
    assert desk.issued[p].size == path.stat().st_size


async def test_uncovered_path_is_refused(setup, tmp_path):
    desk, _, _ = setup
    with pytest.raises(ValueError):
        await desk.offer(str(tmp_path / "elsewhere.md"), b"x")


async def test_appends_extend_a_refused_rewrite_until_it_is_issued(setup):
    desk, path, p = setup
    assert (await desk.offer(p, b'{"v": 1}')).issued
    first = await desk.offer(p, b'{"v": [1, 2,')
    assert not first.issued
    assert "Appends to this path build on the refused version" in first.reason
    assert path.read_bytes() == b'{"v": 1}'
    assert (await desk.append(p, b" 3]}")).issued
    assert path.read_bytes() == b'{"v": [1, 2, 3]}'


async def test_append_to_an_issued_file_extends_it(setup):
    desk, path, p = setup
    await desk.offer(p, b"[1,")
    offer = await desk.append(p, b" 2]")
    assert offer.issued
    assert path.read_bytes() == b"[1, 2]"


class BrokenExec(SandboxContainer):
    async def exec(self, command, timeout_sec=None):
        raise OSError("exec failed")


async def test_unexpected_desk_failure_falls_back_to_a_plain_write(tmp_path):
    manifest = extract("Write your result to `out/a.json`.", str(tmp_path))
    desk = IssueDesk(BrokenExec(tmp_path), manifest, Workers())
    (tmp_path / "out").mkdir()
    offer = await desk.offer(str(tmp_path / "out" / "a.json"), b'{"a": 1}')
    assert offer.issued
    assert "without the usual checks (OSError: exec failed)" in offer.reason
    assert (tmp_path / "out" / "a.json").read_bytes() == b'{"a": 1}'


async def test_more_hard_checks_passing_wins(tmp_path):
    import json

    manifest = extract("Write your result to `out/a.json`.", str(tmp_path))

    async def scorer(path, new, read_old):  # one hard requirement bound here: drop <= 3
        return tuple(Score(hard_passed=int(json.loads(d)["drop"] <= 3)) for d in (new, await read_old()))

    desk = IssueDesk(SandboxContainer(tmp_path), manifest, Workers(), scorer=scorer)
    p = str(tmp_path / "out" / "a.json")
    assert (await desk.offer(p, b'{"drop": 4.0}')).issued
    assert (await desk.offer(p, b'{"drop": 2.5}')).issued
    refused = await desk.offer(p, b'{"drop": 4.2}')
    assert not refused.issued and "(hard_passed)" in refused.reason
    (tmp_path / "out" / "a.json").write_bytes(b'{"drop": 5.0}')  # changed outside the desk: scored from disk
    assert (await desk.offer(p, b'{"drop": 2.0}')).issued


async def test_a_failing_scorer_ranks_by_parsing_alone(setup, tmp_path):
    manifest = extract("Write your result to `out/a.json`.", str(tmp_path))

    async def scorer(path, new, read_old):
        raise RuntimeError("records unreadable")

    desk = IssueDesk(SandboxContainer(tmp_path), manifest, Workers(), scorer=scorer)
    p = str(tmp_path / "out" / "a.json")
    assert (await desk.offer(p, b'{"a": 1}')).issued and (await desk.offer(p, b'{"a": 2}')).issued
