"""The opening message of the independent check: what a second conversation is told about work it has not seen."""

from ple import independent
from ple.audit import AuditLine, for_model
from ple.readback import Content, Table
from ple.safekeep import Put

TASK = "Review the QX yard drainage and write `/app/out/memo.md`."
MEMO = AuditLine("/app/out/memo.md", "ok", "text: 40 lines")
PACK = AuditLine(
    "/app/out/pack.zip",
    "ok",
    "zip: 2 members",
    content={
        "/app/out/pack.zip": Content(
            text="QX pipe list",
            tables=(
                Table(
                    "register.csv",
                    (
                        ("id", "document", "clause", "requirement"),
                        ("Q1", "QX-100 Rev 2", "4.2", "Keep the pump room above the flood line"),
                        ("Q2", "QX-100 Rev 2", "4.3", "Provide two drain points"),
                        ("Q3", "Vendor sheet QV-7", "p. 3", "Do not exceed the casing pressure"),
                    ),
                ),
            ),
        )
    },
)


def opening(lines=(MEMO,), texts=None, summary="Two pumps pass.", budget="US$0.50 of model spend", **kwargs):
    texts = {MEMO.path: "The QX pump passes."} if texts is None else texts
    return independent.opening(TASK, list(lines), texts, summary, budget, **kwargs)


def in_order(text: str, *parts: str) -> bool:
    places = [text.find(p) for p in parts]
    return -1 not in places and places == sorted(places)


def test_the_parts_come_in_order():
    assert in_order(
        opening(),
        TASK,
        "Another engineer did it, and you are its independent checker",
        "- /app/out/memo.md: text: 40 lines",
        "The QX pump passes.",
        "The engineer's final summary:\nTwo pumps pass.",
        "How to check:",
        "Correct each point in the file as soon as you have settled it",
        "You have US$0.50 of model spend.",
        "answer without calling a tool",
    )


def test_work_that_was_stopped_is_not_called_done():
    stopped = opening(stopped=True)
    assert in_order(
        stopped,
        TASK,
        "Another engineer worked on this and was stopped before the end",
        "You are their independent checker, and you finish what they left undone",
        "The engineer's final summary:\nTwo pumps pass.",
        "They may not have got to what the task asks for in the project's apps",
        "You have US$0.50 of model spend.",
    )
    assert (
        "The work above is done" not in stopped and "What was already done in the project's apps stands" not in stopped
    )
    assert "The work above is done" in opening() and "stopped before the end" not in opening()


def test_the_app_actions_on_record_are_listed():
    acts = ["upload the QX memo to the project folder"], "The instruction asks you to post the reply; no tool call did."
    text = opening(done=acts[0], open_actions=acts[1])
    assert "Done in the apps so far, as far as the record shows: upload the QX memo to the project folder." in text
    assert acts[1] in text and "as far as the record shows" not in opening()


def test_a_task_without_apps_is_not_sent_looking_for_them():
    for stopped in (False, True):
        bare = opening(stopped=stopped, has_apps=False)
        assert "apps" in opening(stopped=stopped) and "apps" not in bare
        assert "keep to the length and format the task sets.\n\nYou have US$0.50 of model spend." in bare


def test_a_memo_is_shown_and_a_package_is_only_named():
    text = opening([MEMO, PACK], {MEMO.path: "The QX pump passes.", PACK.path: "QX pipe list"})
    assert "- /app/out/pack.zip: zip: 2 members" in text
    assert "The QX pump passes." in text and "QX pipe list" not in text


def test_a_word_or_pdf_memo_is_shown_as_its_text_only():
    word = AuditLine("/app/out/memo.docx", "ok", "docx: 40 paragraphs")
    text = opening([MEMO, word], {MEMO.path: "The QX pump passes.", word.path: "The QX tank passes."})
    assert "/app/out/memo.md reads:\nThe QX pump passes." in text
    assert "/app/out/memo.docx reads, as text only (open the file for its layout, headers and pictures):" in text


def test_what_else_supports_a_statement_is_said():
    text = " ".join(opening([MEMO, PACK]).split())
    assert (
        "each statement that nothing supports: no project file, no published standard it names, and no calculation shown"
        in text
    )
    assert "with the script that made it if there is one, and keep every other file in it as it is" in text


def test_a_long_memo_is_cut_and_says_so():
    text = opening(texts={MEMO.path: "x" * 200_000}, summary="y" * 50_000)
    assert text.count(independent.CUT) == 1  # no file holds the rest of the summary
    assert "y\n[cut here]\n" in text
    assert len(text) < independent.TEXT_CHARS + independent.SUMMARY_CHARS + 6_000


def test_the_summary_the_check_replaces_is_shown_whole():
    long = "The flow is 88 cfs. " * 900  # 18,000 characters, as long as the final messages of a memo task get
    assert long.strip() in opening(summary=long)


def test_the_memos_share_one_allowance():
    other = AuditLine("/app/out/reply.md", "ok", "text: 9 lines")
    text = opening([MEMO, other], {MEMO.path: "x" * independent.TEXT_CHARS, other.path: "The second memo."})
    assert "The second memo." not in text and f"{other.path}: {independent.UNSHOWN}" in text


def test_a_missing_deliverable_is_to_be_written_first():
    text = opening([AuditLine("/app/out/memo.md", "missing", "missing")], {}, summary="")
    assert "- /app/out/memo.md: not written yet. Write it first, complete." in text
    assert "The engineer gave no final summary." in text


def test_what_the_audit_found_is_passed_on_without_asking_for_the_summary():
    bad = AuditLine("/app/out/pack.zip", "ok", "zip: 1 members", ("missing from the zip: plan.dxf",))
    text = opening([bad], {})
    assert "An automatic look at the files found:\n- /app/out/pack.zip: missing from the zip: plan.dxf" in text
    assert "Before you finish" not in text
    assert "An automatic look" not in opening()


def test_the_audit_s_own_message_to_the_model_is_unchanged():
    bad = AuditLine("/app/out/a.csv", "empty", "empty file")
    assert for_model([bad]).startswith("Before you finish, these deliverables need attention:\n- /app/out/a.csv: empty")


FIRST = "The QX pump passes at 12.4 L/s against a limit of 15 L/s. " * 10


def test_a_remark_about_the_check_does_not_stand_for_the_summary():
    assert not independent.stands("I checked the memo. No corrections were needed.", FIRST)
    assert independent.stands(FIRST.replace("passes", "fails"), FIRST)
    assert independent.stands(FIRST[: len(FIRST) // 2 + 20], FIRST)  # a tighter summary is still one
    assert independent.stands("Done.", "") and not independent.stands(" \n", "")


def test_a_summary_of_some_length_stands_however_long_the_first_one_was():
    long = "The QX pump passes. " * 900
    assert independent.stands(FIRST * 6, long)  # 3,540 characters beside 18,000
    assert not independent.stands(FIRST * 4, long)


def test_the_final_message_never_says_less_than_the_summary_it_replaces():
    whole = FIRST.replace("passes", "fails")
    assert independent.final_message(FIRST, whole, ["memo.md"]) == whole.strip()
    remark = independent.final_message(FIRST, "I corrected the duty point.", ["memo.md"])
    assert remark == f"{FIRST.strip()}\n\nAfter an independent check: I corrected the duty point."
    assert independent.final_message(FIRST, "", []) == FIRST.strip()
    named = independent.final_message(FIRST, "", ["memo.md", "calc.csv"])
    assert named == f"{FIRST.strip()}\n\nCorrected after this summary was written: memo.md, calc.csv."
    assert independent.final_message("", "", ["memo.md"]) == ""  # the list of deliverables is added to it


def test_a_file_cut_to_under_half_is_asked_about():
    memo, table, loose, folder = "/app/memo.md", "/app/c.csv", "/app/loose.md", "/app/out"
    began = {memo: ("file", 14_300, "1"), table: ("file", 900, "1"), loose: ("file", 900, "1"), folder: ("dir", "1")}
    now = {memo: ("file", 1_200, "2"), table: ("file", 600, "2"), loose: ("file", 90, "2"), folder: ("dir", "2")}
    kept = {memo: "/tmp/ple-keep/ab/0-memo.md", table: "/tmp/ple-keep/ab/1-c.csv"}
    assert independent.shrunk(began, now, kept) == (  # the table kept two thirds, and the loose file has no copy
        "/app/memo.md holds 1,200 bytes; before your check it held 14,300. If you did not mean to take that much out,"
        " write it whole again, with your corrections in it: the earlier version is at /tmp/ple-keep/ab/0-memo.md."
    )
    assert independent.shrunk(began, began, kept) == ""
    assert independent.shrunk(None, now, kept) == independent.shrunk(began, None, kept) == ""


def test_files_cut_to_under_half_inside_a_folder_are_asked_about():
    def held(**sizes):
        return ("dir", frozenset(f"{size} 1765000000 /app/out/{name}" for name, size in sizes.items()))

    kept = {"/app/out": "/tmp/ple-keep/ab/0-out"}
    began = {"/app/out": held(memo=900, gone=800, **{"calc one": 700, "other": 300})}
    now = {"/app/out": held(memo=90, new=5, **{"calc one": 69, "other": 299})}
    asked = independent.shrunk(began, now, kept).split("\n")
    assert [line.split(" holds ")[0] for line in asked] == ["/app/out/calc one", "/app/out/memo"]
    assert asked[0].endswith("the earlier version is at /tmp/ple-keep/ab/0-out/calc one.")
    many = (
        {"/app/out": held(**{f"t_{i:02}": 900 for i in range(40)})},
        {"/app/out": held(**{f"t_{i:02}": 9 for i in range(40)})},
    )
    asked = independent.shrunk(*many, kept).split("\n")
    assert (
        len(asked) == 11
        and asked[-1]
        == "30 more files hold under half of what they did: compare them with the copies in /tmp/ple-keep/ab."
    )


def test_a_file_that_is_named_and_lies_in_a_named_folder_is_asked_about_once():
    kept = {"/app/out": "/tmp/ple-keep/ab/0-out", "/app/out/memo.md": "/tmp/ple-keep/ab/1-memo.md"}

    def stamps(size):
        line = f"{size} 1765000000 /app/out/memo.md"
        return {"/app/out": ("dir", frozenset([line])), "/app/out/memo.md": ("file", size, str(size))}

    asked = independent.shrunk(stamps(900), stamps(90), kept)
    assert asked.count("/app/out/memo.md holds 90 bytes") == 1


def test_what_was_put_back_is_told_where_it_matters():
    memo, lost = Put("/app/memo.md", "missing"), Put("/app/out/r.json", "unreadable", False)
    assert independent.closing([]) == independent.CLOSING
    told = independent.closing([memo, lost])
    assert "was put back as it stood before your check: memo.md (missing). Describe it as it was then." in told
    assert told.endswith("could not be put back: r.json (unreadable). Say so.")
    assert independent.after_the_check([], True) == ""
    assert "were put back: memo.md." in independent.after_the_check([memo], True)
    assert independent.after_the_check([memo], False) == ""  # the first summary describes the file as it is again
    assert "could not be put back: r.json." in independent.after_the_check([memo, lost], False)
    assert "memo.md" not in independent.after_the_check([memo, lost], False)


def test_a_register_gets_its_own_part_with_its_rows_and_sources():
    text = opening([MEMO, PACK])
    assert in_order(
        text,
        "pack.zip: register.csv is a register of requirements. It has 3 rows, from QX-100 Rev 2 (2), Vendor sheet QV-7 (1).",
        "id | document | clause | requirement",
        "Q3 | Vendor sheet QV-7 | p. 3 | Do not exceed the casing pressure\n\nA requirement the work meets",
        "For each that no row cites, open it",
        "One requirement to a row",
        "How to check:",
    )
    assert "is a register of requirements" not in opening()


def test_an_empty_register_is_named_as_empty():
    table = Table("", (("id", "document", "clause", "requirement"),))
    line = AuditLine("/app/out/r.csv", "ok", "csv: 1 rows", content={"/app/out/r.csv": Content(tables=(table,))})
    assert "r.csv is a register of requirements. It has a header and no rows." in opening([line], {})


def test_a_long_register_is_cut_and_says_so():
    rows = tuple((f"Q{n}", f"QX-{n}", "4.2", "z" * 400) for n in range(400))
    table = Table("", (("id", "document", "clause", "requirement"), *rows))
    line = AuditLine("/app/out/r.csv", "ok", "csv: 401 rows", content={"/app/out/r.csv": Content(tables=(table,))})
    text = opening([line], {})
    assert independent.CUT in text and "It has 400 rows, from QX-0 (1)" in text and "and 370 more" in text
    assert len(text) < independent.REGISTER_CHARS + 8_000
