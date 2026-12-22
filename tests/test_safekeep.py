"""The copies taken before the independent check, and what is put back when it leaves a deliverable worse."""

import asyncio
import os
import shutil
from types import SimpleNamespace

import pytest

import taskbridge
from ple import guard, roundtrip, safekeep, trace
from ple.container import TEMP_MARK
from ple.safekeep import Put
from ple.workers import WorkerResult, Workers
from tests.container import SandboxContainer
from tests.files import make_zip

MEMO = "# QX memo\n\n" + "\n".join(f"Pump {i} passes at its duty point." for i in range(100))


@pytest.fixture
def work(tmp_path, monkeypatch):
    monkeypatch.setattr(safekeep, "KEEP_DIR", str(tmp_path / "keep"))
    folder = tmp_path / "out"
    (folder / "annex").mkdir(parents=True)
    (folder / "r.json").write_text('{"a": 1}')
    (folder / "memo.md").write_text(MEMO)
    (folder / "annex" / "calc one.csv").write_text("item,kW\npump,4\n")
    return folder


def stub(folder, monkeypatch, name, script):
    """Puts a command called `name` ahead of the real one."""
    tools = folder.parent / "tools"
    tools.mkdir(exist_ok=True)
    (tools / name).write_text(f"#!/bin/sh\n{script}\n")
    (tools / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")


async def puts(box, kept, finished=True, workers=None):
    looking = safekeep.put_back(box, kept, workers or Workers(), finished=finished, limit_sec=60)
    return [put async for put in looking]


async def after(folder, paths, change, finished=True):
    """What is put back when `change` is what the check did between the copy and the end: {name: why}."""
    box = SandboxContainer(folder.parent)
    kept = await safekeep.keep(box, [str(p) for p in paths])
    change()
    back = await puts(box, kept, finished)
    assert all(put.done for put in back) and len({put.path for put in back}) == len(back)
    await safekeep.drop(box, kept)
    assert not list((folder.parent / "keep").iterdir())
    return {os.path.relpath(put.path, folder): put.why for put in back}


async def test_a_file_that_is_gone_or_empty_comes_back(work):
    def change():
        (work / "r.json").unlink()
        (work / "memo.md").write_text("")

    back = await after(work, [work / "r.json", work / "memo.md"], change)
    assert back == {"r.json": "missing", "memo.md": "empty"}
    assert (work / "r.json").read_text() == '{"a": 1}' and (work / "memo.md").read_text() == MEMO


async def test_a_file_that_no_longer_reads_comes_back(work):
    back = await after(work, [work / "r.json"], lambda: (work / "r.json").write_text("{broken"))
    assert back == {"r.json": "unreadable"} and (work / "r.json").read_text() == '{"a": 1}'


async def test_files_that_come_back_for_different_reasons_are_told_once_each(work):
    def change():
        (work / "r.json").write_text("{broken")
        (work / "annex" / "calc one.csv").write_text("")
        (work / "memo.md").unlink()

    back = await after(work, [work / "r.json", work / "memo.md", work / "annex"], change)
    assert back == {"memo.md": "missing", "annex/calc one.csv": "empty", "r.json": "unreadable"}


async def test_a_file_that_never_read_is_left_as_the_check_left_it(work):
    (work / "r.json").write_text("{never read")
    back = await after(work, [work / "r.json"], lambda: (work / "r.json").write_text("{still broken"))
    assert back == {} and (work / "r.json").read_text() == "{still broken"


async def test_a_correction_stands(work):
    back = await after(work, [work / "r.json", work / "memo.md"], lambda: (work / "r.json").write_text('{"a": 2}'))
    assert back == {} and (work / "r.json").read_text() == '{"a": 2}'


async def test_a_corrected_file_in_another_text_encoding_stands(work):
    table = "item,area\npump,4 m²\n".encode("cp1252")
    assert await after(work, [work], lambda: (work / "annex" / "calc one.csv").write_bytes(table)) == {}
    assert (work / "annex" / "calc one.csv").read_bytes() == table


OLD = {"solver/core.py": b"FLOW = 12.4\n", "r.json": b'{"flow": 12.4}', "memo.md": b"The pump runs at 12.4 L/s.\n"}
NEW = {"solver/core.py": b"FLOW = 12.9\n", "r.json": b'{"flow": 12.9}', "memo.md": b"The pump runs at 12.9 L/s.\n"}


@pytest.mark.parametrize("finished", [True, False])
@pytest.mark.parametrize(
    ("members", "why"),
    [
        ({"notes.txt": b"", **NEW}, None),  # a new member with nothing in it takes nothing away
        ({**NEW, "r.json": b'{"flow": 12.'}, "unreadable"),
        ({**NEW, "memo.md": b""}, "unreadable"),
        ({name: data for name, data in NEW.items() if name != "memo.md"}, None),  # left out, as it may mean to
    ],
)
async def test_a_package_comes_back_only_when_a_member_it_had_no_longer_opens(work, members, why, finished):
    package, old, new = work / "package.zip", make_zip(OLD), make_zip(members)
    package.write_bytes(old)
    back = await after(work, [package], lambda: package.write_bytes(new), finished)
    assert back == ({"package.zip": why} if why else {})
    assert package.read_bytes() == (old if why else new)


async def test_a_package_that_had_a_broken_member_comes_back_when_it_no_longer_opens(work):
    package, before = work / "package.zip", make_zip({**OLD, "draft.json": b"{never read"})
    package.write_bytes(before)
    assert await after(work, [package], lambda: package.write_bytes(before[:-30])) == {"package.zip": "unreadable"}
    assert package.read_bytes() == before


async def test_a_package_whose_broken_member_is_still_broken_stands(work):
    package, draft = work / "package.zip", {"draft.json": b"{never read"}
    package.write_bytes(make_zip({**OLD, **draft}))
    new = make_zip({**NEW, **draft})
    assert await after(work, [package], lambda: package.write_bytes(new)) == {}
    assert package.read_bytes() == new


async def test_half_a_rewrite_is_undone_only_when_the_check_was_cut_short(work):
    def change():
        (work / "memo.md").write_text("# QX memo (revised)\n\nPart 1 of 3.\n")

    assert await after(work, [work / "memo.md"], change) == {}
    (work / "memo.md").write_text(MEMO)
    assert await after(work, [work / "memo.md"], change, finished=False) == {"memo.md": "cut short"}
    assert (work / "memo.md").read_text() == MEMO


async def test_a_file_too_large_to_read_back_comes_back_when_a_check_cut_short_left_it_smaller(work, monkeypatch):
    monkeypatch.setattr(roundtrip, "MAX_READ_BYTES", 1000)

    def change():
        (work / "memo.md").write_text(MEMO[:-500])

    assert await after(work, [work / "memo.md"], change) == {}
    (work / "memo.md").write_text(MEMO)
    assert await after(work, [work / "memo.md"], change, finished=False) == {"memo.md": "cut short"}


@pytest.mark.parametrize("finished", [True, False])
async def test_a_deleted_folder_comes_back_whole(work, finished):
    (work / "cells").mkdir()
    for i in range(600):
        (work / "cells" / f"{i}.csv").write_text(f"{i}\n")
    (work / "logs").mkdir()
    (work / "two\nlines.txt").write_text("kept")
    (work / "latest.json").symlink_to("r.json")
    assert await after(work, [work], lambda: shutil.rmtree(work), finished) == {".": "missing"}
    assert len(list((work / "cells").iterdir())) == 600 and (work / "logs").is_dir()
    assert (work / "two\nlines.txt").read_text() == "kept" and (work / "latest.json").is_symlink()
    assert (work / "annex" / "calc one.csv").read_text() == "item,kW\npump,4\n"


async def test_a_folder_with_nothing_but_half_a_write_in_it_counts_as_emptied(work):
    def change():
        shutil.rmtree(work)
        work.mkdir()
        (work / f".memo.md{TEMP_MARK}1234").write_text("# QX me")

    assert await after(work, [work], change) == {".": "missing"}
    assert (work / "memo.md").read_text() == MEMO


async def test_a_temp_file_left_from_a_write_is_not_put_back(work):
    half = work / f".memo.md{TEMP_MARK}1234"
    half.write_text("# QX me")
    assert await after(work, [work], half.unlink, finished=False) == {}
    assert not half.exists()


async def test_a_folder_that_came_back_in_part_is_finished_on_the_next_try(work, monkeypatch):
    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work)])
    shutil.rmtree(work)
    with monkeypatch.context() as m:
        stub(work, m, "cp", 'for to; do :; done; /bin/cp "${2%/.}/r.json" "$to"; exit 1')
        assert await puts(box, kept) == [(str(work), "missing", False, 1)]
    assert [p.name for p in work.iterdir()] == ["r.json"]
    assert await puts(box, kept) == [(str(work), "missing", True, 1)]
    assert (work / "memo.md").read_text() == MEMO and await puts(box, kept) == [(str(work), "missing", True, 1)]


@pytest.mark.parametrize("finished", [True, False])
async def test_a_file_where_a_folder_was_makes_way_for_it(work, finished):
    def change():
        shutil.rmtree(work)
        work.write_text("the folder is now this file")

    assert await after(work, [work], change, finished) == {".": "missing"}
    assert (work / "memo.md").read_text() == MEMO


async def test_a_file_the_check_removed_from_a_folder_stays_out_unless_it_was_cut_short(work):
    assert await after(work, [work], lambda: (work / "r.json").unlink()) == {}
    (work / "r.json").write_text('{"a": 1}')
    assert await after(work, [work], lambda: (work / "r.json").unlink(), finished=False) == {"r.json": "missing"}


async def test_all_of_many_files_a_check_cut_short_had_removed_come_back(work):
    for i in range(700):
        (work / f"{i}.csv").write_text(f"{i}\n")

    def change():
        for i in range(700):
            (work / f"{i}.csv").unlink()

    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work)])
    change()
    back = await puts(box, kept, finished=False)
    assert len(list(work.glob("*.csv"))) == 700
    assert back[-1] == (str(work), "missing", True, 700 - safekeep.MAX_NAMED)
    assert sum(put.count for put in back) == 700 and {put.why for put in back} == {"missing"}


async def test_a_file_in_a_folder_that_is_a_deliverable_too_is_put_back_once(work):
    def change():
        (work / "r.json").unlink()
        (work / "memo.md").write_text("")

    for finished in (True, False):
        back = await after(work, [work / "r.json", work, work / "memo.md"], change, finished)
        assert back == {"r.json": "missing", "memo.md": "empty"}, finished
    assert await after(work, [work / "r.json", work], lambda: shutil.rmtree(work)) == {".": "missing"}


async def test_a_folder_inside_another_does_not_hide_that_both_are_gone(work):
    assert await after(work, [work / "annex", work], lambda: shutil.rmtree(work)) == {".": "missing"}
    assert (work / "memo.md").read_text() == MEMO and (work / "annex" / "calc one.csv").exists()


async def test_a_broken_file_comes_back_before_the_next_one_is_read(work, monkeypatch):
    (work / "big.json").write_text('{"b": 1}')
    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work / "r.json"), str(work / "big.json")])
    for name in ("r.json", "big.json"):
        (work / name).write_text("{broken")
    look, seen = safekeep.check_issued, []

    async def slow(c, path, workers, **kwargs):
        seen.append(path)
        if path.endswith("big.json"):
            raise TimeoutError("no time left")
        return await look(c, path, workers, **kwargs)

    monkeypatch.setattr(safekeep, "check_issued", slow)
    with pytest.raises(TimeoutError):
        await puts(box, kept)
    assert seen[-1].endswith("big.json") and (work / "r.json").read_text() == '{"a": 1}'


async def test_the_files_the_task_names_are_read_back_first(work):
    def tables(flow):
        for i in range(200):
            (work / f"{i:03}.csv").write_text(f"pump,{flow}\n")

    def change():
        tables(12.9)
        (work / "r.json").write_text('{"a": 1')

    tables(12.4)
    assert await after(work, [work, work / "r.json"], change) == {"r.json": "unreadable"}


async def test_a_folder_in_a_files_place_is_moved_aside(work):
    def change():
        (work / "r.json").unlink()
        (work / "r.json").mkdir()

    assert await after(work, [work / "r.json"], change) == {"r.json": "missing"}
    assert (work / "r.json").read_text() == '{"a": 1}'


async def test_what_exists_is_copied_whole_or_nothing_is(work, monkeypatch):
    box, memo = SandboxContainer(work.parent), str(work / "memo.md")
    assert list(await safekeep.keep(box, [str(work / "none.md"), memo])) == [memo]
    assert await safekeep.keep(box, [str(work / "none.md")]) == {}
    shutil.rmtree(work.parent / "keep")
    (work / "mesh.bin").write_bytes(b"0" * 3_000_000)
    monkeypatch.setattr(safekeep, "MAX_KB", 1000)
    assert await safekeep.keep(box, [memo, str(work / "mesh.bin")]) == {}
    assert not list((work.parent / "keep").iterdir())


async def test_copying_that_ran_out_of_time_made_no_copies(work, monkeypatch):
    box = SandboxContainer(work.parent)
    run = box.exec

    async def cut(command, timeout_sec=120):  # the first file is copied when the time is up
        result = await run(command, timeout_sec)
        if not command.startswith("rm "):
            result = {"exit_code": 124, "output": result["output"].split("\n")[0] + "\n", "timed_out": True}
        return result

    monkeypatch.setattr(box, "exec", cut)
    assert await safekeep.keep(box, [str(work / "r.json"), str(work / "memo.md")]) == {}
    assert not list((work.parent / "keep").iterdir())


@pytest.mark.parametrize("what", ["memo.md", "."])
async def test_a_copy_that_failed_part_way_is_no_copy(work, monkeypatch, what):
    stub(work, monkeypatch, "cp", '/bin/cp "$@"; for to; do :; done; [ -d "$to" ] || echo part > "$to"; exit 1')
    assert await safekeep.keep(SandboxContainer(work.parent), [os.path.normpath(work / what)]) == {}
    assert not list((work.parent / "keep").iterdir())


async def test_a_disk_that_keeps_no_owners_or_times_still_keeps_the_files(work, monkeypatch):
    refused = '/bin/cp "$@"; echo "cp: failed to preserve ownership: Operation not permitted" >&2; exit 1'
    stub(work, monkeypatch, "cp", f'case "$1" in -*p) {refused};; *) exec /bin/cp "$@";; esac')

    def change():
        (work / "memo.md").unlink()
        shutil.rmtree(work / "annex")

    back = await after(work, [work / "memo.md", work / "annex"], change)
    assert back == {"memo.md": "missing", "annex": "missing"}
    assert (work / "memo.md").read_text() == MEMO and (work / "annex" / "calc one.csv").exists()


@pytest.mark.parametrize("remove", [lambda out: (out / "memo.md").unlink(), shutil.rmtree])
async def test_a_copy_that_cannot_be_put_back_is_named_and_nothing_half_written_is_left(work, monkeypatch, remove):
    box = SandboxContainer(work.parent)
    path = str(work if remove is shutil.rmtree else work / "memo.md")
    kept = await safekeep.keep(box, [path])
    remove(work)
    with monkeypatch.context() as m:
        stub(work, m, "cp", 'for to; do :; done; [ -d "$to" ] || echo part > "$to"; exit 1')
        assert await puts(box, kept) == [(path, "missing", False, 1)]
    assert not list(work.rglob(f"*{TEMP_MARK}*")) and not list(work.rglob(".*"))
    assert await puts(box, kept) == [(path, "missing", True, 1)]  # the copy was still whole
    assert (work / "memo.md").read_text() == MEMO


async def test_a_broken_file_whose_copy_cannot_be_put_back_stays_where_it_is(work, monkeypatch):
    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work / "r.json")])
    (work / "r.json").write_text("{broken")
    stub(work, monkeypatch, "cp", "exit 1")
    assert await puts(box, kept) == [(str(work / "r.json"), "unreadable", False, 1)]
    assert (work / "r.json").read_text() == "{broken"


async def test_what_stands_in_the_way_is_never_moved_elsewhere(work, monkeypatch):
    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work / "annex"), str(work / "r.json")])
    shutil.rmtree(work / "annex")
    (work / "annex").write_text("a file now")
    (work / "r.json").unlink()
    (work / "r.json").mkdir()
    stub(work, monkeypatch, "mktemp", "exit 1")  # no room beside the copies to move them to
    stub(work, monkeypatch, "mv", f'echo "$@" >> {work.parent}/moved; exit 1')
    assert {put.done for put in await puts(box, kept)} == {False}
    assert not (work.parent / "moved").exists()
    assert (work / "annex").read_text() == "a file now" and (work / "r.json").is_dir()


class Failing(SandboxContainer):
    """Runs each command, and for the first `fail` of them says that it failed."""

    fail = 0

    async def exec(self, command, timeout_sec=120):
        result = await super().exec(command, timeout_sec)
        if self.fail:
            self.fail -= 1
            raise taskbridge.TaskError("the connection was lost")
        return result


async def test_what_came_back_under_a_lost_answer_is_still_told(work):
    box = Failing(work.parent)
    kept = await safekeep.keep(box, [str(work / "memo.md"), str(work / "annex")])
    (work / "memo.md").unlink()
    shutil.rmtree(work / "annex")
    box.fail = 1
    with pytest.raises(taskbridge.TaskError):
        await puts(box, kept)
    assert (work / "memo.md").read_text() == MEMO
    assert {(put.path, put.why) for put in await puts(box, kept)} == {
        (str(work / "memo.md"), "missing"),
        (str(work / "annex"), "missing"),
    }


async def test_a_look_that_did_not_get_to_its_end_is_an_error(work, monkeypatch):
    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work / "memo.md")])

    async def cut(command, timeout_sec=120):
        return {"exit_code": 124, "output": "", "timed_out": True}

    monkeypatch.setattr(box, "exec", cut)
    with pytest.raises(RuntimeError):
        await puts(box, kept)


async def test_a_file_the_container_cannot_read_now_is_not_replaced(work, monkeypatch):
    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work / "r.json")])
    (work / "r.json").write_text('{"a": 2}')

    read = box.read_file

    async def unreadable(path):
        if path == str(work / "r.json"):
            raise RuntimeError("the container is busy")
        return await read(path)

    monkeypatch.setattr(box, "read_file", unreadable)
    assert not await puts(box, kept)
    assert (work / "r.json").read_text() == '{"a": 2}'


async def test_a_file_whose_parser_did_not_get_through_is_not_replaced(work):
    class Busy:
        async def call(self, *args, **kwargs):
            return WorkerResult(False, error="timed out")

    box = SandboxContainer(work.parent)
    kept = await safekeep.keep(box, [str(work / "r.json")])
    (work / "r.json").write_text('{"a": 2}')
    assert not await puts(box, kept, workers=Busy())
    assert (work / "r.json").read_text() == '{"a": 2}'


@pytest.mark.parametrize("finished", [True, False])
async def test_a_folder_of_links_to_the_corrected_files_stands(work, finished):
    built = work.parent / "built"

    def change():
        shutil.copytree(work, built)
        (built / "r.json").write_text('{"a": 2}')
        shutil.rmtree(work)
        work.mkdir()
        for name in ("r.json", "memo.md", "annex"):
            (work / name).symlink_to(built / name)

    assert await after(work, [work], change, finished) == {}
    assert (work / "r.json").read_text() == '{"a": 2}' and (work / "r.json").is_symlink()


async def test_what_an_emptied_folder_still_holds_does_not_block_its_copy(work):
    elsewhere = work.parent / "not there"

    def change():
        shutil.rmtree(work)
        (work / "r.json").mkdir(parents=True)  # a folder where a file was, and a link that leads nowhere
        (work / "memo.md").symlink_to(elsewhere)

    assert await after(work, [work], change) == {".": "missing"}
    assert (work / "r.json").read_text() == '{"a": 1}' and (work / "memo.md").read_text() == MEMO
    assert not (work / "memo.md").is_symlink() and not elsewhere.exists()


async def test_a_file_further_up_makes_way_for_the_folders_below_it(work):
    deep = work / "annex" / "a" / "b" / "n.csv"
    deep.parent.mkdir(parents=True)
    deep.write_text("item,kW\n")

    def change():
        shutil.rmtree(work / "annex")
        (work / "annex").write_text("a file now")

    assert await after(work, [deep], change) == {"annex/a/b/n.csv": "missing"}
    assert deep.read_text() == "item,kW\n"


async def test_a_link_to_the_corrected_file_stands(work):
    def change():
        (work / "r.json").unlink()
        (work / "new.json").write_text('{"a": 2}')
        (work / "r.json").symlink_to(work / "new.json")

    assert await after(work, [work / "r.json"], change) == {}
    assert (work / "r.json").read_text() == '{"a": 2}'


class Trial(Failing):
    """The container as a trial's session: with a clock, and with what the guard knows of the task."""

    def __init__(self, folder, *paths, optional=()):
        super().__init__(folder.parent)
        self.cancelled, self.left = asyncio.Event(), 900.0
        manifest = SimpleNamespace(
            deliverables=[SimpleNamespace(path=str(p)) for p in paths],
            optional=[SimpleNamespace(path=str(p)) for p in optional],
        )
        guard._states[self] = SimpleNamespace(manifest=manifest, workers=Workers())

    def time_left(self):
        return self.left

    def said(self):
        return trace._for(self).pending


async def test_the_guard_keeps_the_optional_files_too_and_removes_the_copies_once_asked(work):
    trial = Trial(work, work / "memo.md", optional=[work / "r.json"])
    kept = await guard.keep_copies(trial)
    assert set(kept) == {str(work / "memo.md"), str(work / "r.json")}
    (work / "r.json").unlink()
    assert await guard.put_back(trial, kept, True) == ([Put(str(work / "r.json"), "missing")], True)
    assert await guard.put_back(trial, kept, True) == ([Put(str(work / "r.json"), "missing")], True)  # still told
    await guard.drop_copies(trial, kept)
    assert not list((work.parent / "keep").iterdir())


async def test_one_failed_command_does_not_end_the_put_back(work):
    trial = Trial(work, work / "memo.md")
    kept = await guard.keep_copies(trial)
    (work / "memo.md").unlink()
    trial.fail = 1
    assert await guard.put_back(trial, kept, False) == ([Put(str(work / "memo.md"), "missing")], True)
    assert (work / "memo.md").read_text() == MEMO
    assert [line for line in trial.said() if "put back" in line] == [
        f"ple: independent: put back {work / 'memo.md'}: missing"
    ]


async def test_a_put_back_that_keeps_failing_is_told_and_leaves_the_copies(work):
    trial = Trial(work, work / "memo.md")
    kept = await guard.keep_copies(trial)
    (work / "memo.md").write_text("")
    trial.fail = 9
    assert (await guard.put_back(trial, kept, False))[1] is False
    trial.fail = 0
    assert os.path.exists(kept[str(work / "memo.md")])
    assert [line for line in trial.said() if line.startswith("ple: skipped: deliverables not compared")]


async def test_a_file_that_cannot_be_put_back_is_logged_once(work, monkeypatch):
    trial = Trial(work, work / "memo.md")
    kept = await guard.keep_copies(trial)
    (work / "memo.md").unlink()
    stub(work, monkeypatch, "cp", "exit 1")
    assert await guard.put_back(trial, kept, False) == ([Put(str(work / "memo.md"), "missing", False)], False)
    assert [line for line in trial.said() if "put back" in line] == [
        f"ple: independent: could not put back {work / 'memo.md'}: missing"
    ]


async def test_nothing_is_put_back_in_a_container_that_no_longer_answers(work):
    trial = Trial(work, work / "memo.md")
    kept = await guard.keep_copies(trial)
    (work / "memo.md").unlink()
    trial.cancelled.set()
    assert await guard.put_back(trial, kept, False) == ([], False)
    assert await guard.put_back(trial, {}, False) == ([], True)


async def test_a_slow_first_look_leaves_time_for_a_second(work, monkeypatch):
    monkeypatch.setattr(guard, "PUT_BACK_SEC", 2.0)
    trial = Trial(work, work / "memo.md")
    kept = await guard.keep_copies(trial)
    (work / "memo.md").unlink()
    run, calls = trial.exec, []

    async def stuck_once(command, timeout_sec=120):
        calls.append(timeout_sec)
        if len(calls) == 1:
            await asyncio.sleep(60)
        return await run(command, timeout_sec)

    monkeypatch.setattr(trial, "exec", stuck_once)
    assert await guard.put_back(trial, kept, False) == ([Put(str(work / "memo.md"), "missing")], True)
    assert len(calls) == 2
