"""Graded files a shell command rewrites go through the issue desk like any other write."""

from ple import domain, guard
from tests.test_orchestrator import run

GOOD, WORSE, BETTER = "feeder,drop\nF1,2.1\n", "feeder,drop\nF1,4.8\n", "feeder,drop\nF1,1.6\n"


async def rewrite(tmp_path, new, *, bound=True):
    target, seen = tmp_path / "output" / "drops.csv", {}

    async def solve(session):
        target.parent.mkdir(parents=True, exist_ok=True)
        if bound:
            where = f"{target}#drop"
            await domain.call(
                session, "requirement", {"id": "R1", "text": "QX drop", "limit": "<= 3 %", "where": where}
            )
        await guard.desk_for(session).offer(str(target), GOOD.encode())

        async def bash(command, timeout_sec=120):
            result = await session.exec(command, timeout_sec)
            return f"exit code {result['exit_code']}\n{result['output'] or '(no output)'}"

        command = f"rm {target}" if new is None else f"printf '{new.replace(chr(10), chr(92) + 'n')}' > {target}"
        seen["result"] = await guard.ranked_bash(session, bash, command=command)

    await run(tmp_path, solve, f"Size the QX feeders and write `{target}`.")
    seen["text"] = target.read_text()
    seen["left"] = sorted(p.name for p in target.parent.iterdir())
    return seen


async def test_a_bash_rewrite_that_ranks_lower_is_put_back(tmp_path):
    seen = await rewrite(tmp_path, WORSE)
    assert seen["text"] == GOOD and seen["left"] == ["drops.csv"]
    assert "the earlier version of" in seen["result"] and "was put back" in seen["result"]


async def test_a_bash_rewrite_that_ranks_higher_stands(tmp_path):
    seen = await rewrite(tmp_path, BETTER)
    assert seen["text"] == BETTER and "put back" not in seen["result"] and seen["left"] == ["drops.csv"]


async def test_bashdesk_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "bashdesk")
    seen = await rewrite(tmp_path, WORSE)
    assert seen["text"] == WORSE and seen["result"].startswith("exit code 0")


async def test_a_graded_file_a_command_deletes_is_put_back(tmp_path):
    seen = await rewrite(tmp_path, None)
    assert seen["text"] == GOOD and "was deleted by the command" in seen["result"] and seen["left"] == ["drops.csv"]


async def test_a_failing_version_closer_to_its_limit_ranks_higher(tmp_path):
    target, seen = tmp_path / "output" / "drops.csv", {}

    async def solve(session):
        target.parent.mkdir(parents=True, exist_ok=True)
        where = f"{target}#drop"
        await domain.call(session, "requirement", {"id": "R1", "text": "QX drop", "limit": "<= 3 %", "where": where})
        desk = guard.desk_for(session)
        for drop in ("5.0", "6.5", "3.4"):
            seen.setdefault("issued", []).append(
                (await desk.offer(str(target), f"feeder,drop\nF1,{drop}\n".encode())).issued
            )

    await run(tmp_path, solve, f"Size the QX feeders and write `{target}`.")
    assert seen["issued"] == [True, False, True]  # all fail R1; the smaller miss ranks higher


async def test_the_command_never_sees_the_kept_copies(tmp_path):
    listing = tmp_path / "listing.txt"
    target = tmp_path / "output" / "drops.csv"

    async def solve(session):
        target.parent.mkdir(parents=True, exist_ok=True)
        await guard.desk_for(session).offer(str(target), GOOD.encode())

        async def bash(command, timeout_sec=120):
            result = await session.exec(command, timeout_sec)
            return f"exit code {result['exit_code']}"

        await guard.ranked_bash(session, bash, command=f"ls -a {target.parent} > {listing}")

    await run(tmp_path, solve, f"Size the QX feeders and write `{target}`.")
    assert sorted(listing.read_text().split()) == [".", "..", "drops.csv"]


async def test_a_ranking_cut_short_leaves_the_commands_version(tmp_path, monkeypatch):
    import asyncio

    real = guard.IssueDesk.offer

    async def stalls(self, path, data):
        if data == GOOD.encode():  # the setup's first version
            return await real(self, path, data)
        await asyncio.sleep(3600)

    async def fails(self, path, data):
        if data == GOOD.encode():
            return await real(self, path, data)
        raise RuntimeError("QX parse")

    monkeypatch.setattr(guard, "BASH_RANK_SEC", 1)
    for offer in (stalls, fails):
        monkeypatch.setattr(guard.IssueDesk, "offer", offer)
        (tmp_path / offer.__name__).mkdir()
        seen = await rewrite(tmp_path / offer.__name__, WORSE)
        assert seen["text"] == WORSE and seen["left"] == ["drops.csv"], offer.__name__
        assert "not ranked" in seen["result"], offer.__name__
