"""Actions the instruction asks for in the task's apps, tracked like deliverables."""

from ple import actions

STEPS = """Prepare the punch list for the QX annex.

1. Read the inspection notes in the Shared folder.
2. Write `out/punch.csv` with one row per item.
3. Upload the punch list to the Reports folder in Nextcloud.
4. Post a short summary in the #site-ops channel.

Then reply to the contractor's email thread with the list attached. Send nothing to the owner."""


class Task:
    def __init__(self, instruction=STEPS, servers=({"name": "apps", "url": "http://127.0.0.1:9/mcp/"},)):
        self.instruction = instruction
        self.mcp_servers = list(servers)


def test_actions_read_from_imperative_steps():
    found = actions.read(STEPS)
    assert [a.verb for a in found] == ["upload", "post", "reply"]
    assert found[0].text == "Upload the punch list to the Reports folder in Nextcloud."
    assert all(a.done_by == "" for a in found)
    assert actions.read("Size the feeders and send me the totals.") == []  # no app or place named


def test_call_marks_its_action():
    found = actions.read(STEPS)
    actions.mark(found, {"name": "files_list"}, True)
    assert [a.done_by for a in found] == ["", "", ""]
    actions.mark(found, {"name": "chat_postMessage"}, True)
    assert [a.done_by for a in found] == ["", "chat_postMessage", ""]


def test_failed_call_leaves_the_action_open():
    task = Task()
    actions.called(task, {"name": "upload_file"}, "error: forbidden")
    note = actions.note(task)
    assert note.startswith(
        "The instruction asks you to upload the punch list to the Reports folder in Nextcloud; no tool call that"
        " does this has succeeded yet."
    )
    actions.called(task, {"name": "upload_file"}, "uploaded Reports/punch.csv")
    assert "upload the punch list" not in actions.note(task) and "post a short summary" in actions.note(task)


def test_no_servers_no_actions():
    task = Task(servers=())
    actions.called(task, {"name": "upload_file"}, "ok")
    assert actions.note(task) == "" and not actions.pending(task)


def test_actions_follow_their_switch(monkeypatch):
    assert actions.pending(Task())
    monkeypatch.setenv("PLE_OFF", "actions")
    assert actions.note(Task()) == "" and not actions.pending(Task())


def test_prose_negated_and_local_steps_are_not_actions():
    for text in (
        "The contractor will review the markups and update the schedule in the Shared folder.",
        "Do not upload drafts and share nothing in the Public folder.",
        "If any test fails, then post a note in the #qa channel.",
        "Update: the owner moved last week's files to the Archive folder.",
        "Update the spillway channel lining in the memo.",
        "Update the bars to #5 bars at 12 in.",
        "Update the panel board schedule for the new feeders.",
        "Create the memo in the /output folder.",
        "Read the notes in the Shared folder and then create a report at `/output/report.md`.",
        "Send the final drawings within 10 calendar days.",
        "Post the pump drive ratings and the design teams' comments in the memo.",
        "Share nothing in the Public folder.",
    ):
        assert actions.read(text) == [], text


def test_read_tools_mark_nothing_and_each_call_marks_its_own_action():
    found = actions.read("Send the memo to the owner by email. Then reply to the thread in the #ops channel.")
    assert [a.verb for a in found] == ["send", "reply"]
    for tool in ("get_message", "read_message", "search_emails", "list_folders", "draft_email"):
        actions.mark(found, {"name": tool}, True)
    actions.mark(found, {"name": "send_digest", "annotations": {"readOnlyHint": True}}, True)
    assert [a.done_by for a in found] == ["", ""]
    actions.mark(found, {"name": "post_message"}, True)
    assert [a.done_by for a in found] == ["", "post_message"]  # the channel reply, not the email
    actions.mark(found, {"name": "send_email"}, True)
    assert [a.done_by for a in found] == ["send_email", "post_message"]


def test_action_tools_named_with_other_words_mark_their_actions():
    cases = {
        "Update the Budget sheet in Nextcloud.": "nc_tables_insert_row",
        "Move the RFI card to Done on the Jira board.": "jira_transition_issue",
        "Create a review meeting in the Project calendar.": "schedule_meeting",
        "Upload the drawings to the Issued folder in Nextcloud.": "nc_webdav_copy_resource",
        "Upload the scripts to the Tools repo on GitHub.": "push_files",
    }
    for text, tool in cases.items():
        found = actions.read(text)
        assert len(found) == 1, text
        actions.mark(found, {"name": tool}, True)
        assert found[0].done_by == tool, text


def test_actions_are_logged():
    from ple import trace

    task = Task()
    actions.pending(task)
    actions.called(task, {"name": "upload_file"}, "uploaded")
    counts = trace.counts(task)
    assert counts.get("actions") == 1 and counts.get("action") == 3 and counts.get("action-done") == 1


def test_opening_a_work_package_in_a_project_app_is_an_action():
    found = actions.read(
        "Write the memo. Also open a new work package under QX Review in OpenProject that names what is left to do."
    )
    assert [a.verb for a in found] == ["open"]
    actions.mark(found, {"name": "openproject_mcp_list_work_packages"}, True)
    assert found[0].done_by == ""
    actions.mark(found, {"name": "openproject_mcp_create_work_package"}, True)
    assert found[0].done_by == "openproject_mcp_create_work_package"
    assert actions.read("Open the drawings in Nextcloud and check the sheet sizes.") == []
    assert [a.verb for a in actions.read("Add the summary page to the Wiki.js space.")] == ["add"]


def test_a_tool_that_finds_and_replaces_writes():
    found = actions.read("Update the Budget sheet in Nextcloud.")
    actions.mark(found, {"name": "mail_list_emails"}, True)
    actions.mark(found, {"name": "excel_v2_find_and_replace"}, True)
    assert found[0].done_by == "excel_v2_find_and_replace"
    mail = actions.read("Send the memo to the owner by email.")
    actions.mark(mail, {"name": "mail_list_emails"}, True)
    assert mail[0].done_by == ""
