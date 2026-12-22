"""The task states, their budget shares and the caps on returns."""

import pytest

from ple.governor import SHARES, STATES, STOP_AT, Governor, due, effort_for, ends, percent, plateau, used


def test_shares_and_the_reserve_add_up_to_one():
    assert abs(sum(SHARES.values()) + (1 - STOP_AT) - 1.0) < 1e-9
    assert tuple(SHARES) == STATES


def test_ends_are_cumulative():
    assert ends() == pytest.approx(
        {"intake": 0.05, "documents": 0.10, "basis": 0.20, "compute": 0.70, "check": 0.80, "qa": 0.85, "issue": 0.95}
    )


@pytest.mark.parametrize(
    ("share", "state"),
    [
        (0.0, "documents"),
        (0.07, "documents"),
        (0.10, "basis"),
        (0.20, "compute"),
        (0.69, "compute"),
        (0.70, "check"),
        (0.80, "qa"),
        (0.85, "issue"),
        (1.4, "issue"),
    ],
)
def test_due(share, state):
    assert due(share) == state


def test_used_takes_the_larger_share():
    assert used(1.0, 4.0, 300, 600) == 0.5
    assert used(None, None, 150, 600) == 0.25
    assert used(1.0, 4.0, None, None) == 0.25
    assert used(None, None, None, None) is None
    assert used(1.0, 0, None, None) is None


def test_used_is_never_negative():
    assert used(None, None, -5, 600) == 0.0


def test_catch_up_skips_to_the_state_now_due():
    g = Governor()
    assert g.catch_up(0.75) == "check"
    assert g.state == "check"
    assert g.catch_up(0.76) is None


def test_catch_up_never_goes_back():
    g = Governor(state="qa")
    assert g.catch_up(0.30) is None
    assert g.state == "qa"


def test_advance_moves_forward_only():
    g = Governor(state="compute")
    assert g.advance("check")
    assert not g.advance("basis")
    assert not g.advance("check")
    assert g.state == "check"


def test_returns_stop_at_three_per_state():
    g = Governor(state="check")
    for _ in range(3):
        assert g.back("compute", 0.5)
        assert g.state == "compute"
        g.advance("check")
    assert not g.back("compute", 0.5)
    assert g.state == "check"


def test_returns_stop_at_eight_per_task():
    g = Governor(state="check")
    for to in ("compute",) * 3 + ("basis",) * 3 + ("documents",) * 2:
        assert g.back(to, 0.5)
    assert not g.back("documents", 0.5)


def test_an_answer_before_a_first_version_is_due_is_sent_back_without_counting():
    g = Governor(state="documents")
    for _ in range(5):
        assert g.back_early(0.04)
        assert g.state == "compute"
    assert g.returns == {}
    for _ in range(3):
        assert g.back("compute", 0.04)
    assert not g.back("compute", 0.04)


def test_no_uncounted_return_once_a_first_version_is_due():
    assert Governor(state="compute").back_early(0.24)
    assert not Governor(state="compute").back_early(0.25)


def test_uncounted_returns_stop_at_twelve():
    g = Governor(state="documents")
    assert [g.back_early(0.0) for _ in range(13)] == [True] * 12 + [False]


def test_an_uncounted_return_holds_the_task_in_compute_until_a_later_state_is_due():
    g = Governor(state="documents")
    assert g.back_early(0.04)
    assert g.compute_at == 0.04
    assert g.catch_up(0.08) is None
    assert g.catch_up(0.75) == "check"


def test_no_return_without_budget_before_issue():
    assert not Governor(state="check").back("compute", 0.81)
    assert Governor(state="check").back("compute", 0.80)


def test_reminders_come_every_five_percent_and_stop_after_four():
    g = Governor(state="compute")
    shares = (0.24, 0.25, 0.27, 0.30, 0.35, 0.40, 0.45)
    assert [g.reminder_due(u) for u in shares] == [False, True, False, True, True, True, False]


@pytest.mark.parametrize(
    ("share", "shown"), [(0.36, 36), (0.29, 29), (0.999, 99), (0.12 + 0.12 + 0.12, 36), (2.0, 200)]
)
def test_percent_rounds_down_but_forgives_float_error(share, shown):
    assert percent(share) == shown


def test_a_return_is_not_undone_by_the_share_it_was_granted_in():
    g = Governor(state="qa")
    assert g.back("compute", 0.72)
    assert g.catch_up(0.76) is None
    assert g.state == "compute"
    assert g.catch_up(0.81) == "qa"


def test_an_early_return_still_meets_the_check_at_its_share():
    g = Governor()
    assert g.back("compute", 0.10)
    assert g.catch_up(0.40) is None
    assert g.catch_up(0.71) == "check"


def test_an_answer_after_a_return_frees_the_budget_to_move_the_task_again():
    g = Governor(state="qa")
    assert g.back("compute", 0.72)
    assert g.advance("check")
    assert g.catch_up(0.76) is None  # already in check
    assert g.catch_up(0.80) == "qa"


def test_a_standstill_note_is_due_after_the_deliverables_stand_still():
    g = Governor(state="compute")
    assert not g.standstill_due(0.50)  # no first version yet
    g.seen_change(0.25)
    assert not g.standstill_due(0.39)
    assert g.standstill_due(0.40)
    assert not g.standstill_due(0.49)  # the next note waits NOTE_EVERY
    assert g.standstill_due(0.50)


def test_a_change_resets_the_wait_and_notes_are_capped():
    g = Governor(state="compute")
    g.seen_change(0.25)
    assert g.standstill_due(0.40)
    g.seen_change(0.45)
    assert not g.standstill_due(0.55)
    assert g.standstill_due(0.60)
    g.seen_change(0.61)
    assert g.standstill_due(0.76)
    g.seen_change(0.77)
    assert not g.standstill_due(0.95)  # MAX_STANDSTILL_NOTES sent


def test_notes_belong_to_compute_and_a_standstill_to_any_state():
    g = Governor(state="check")
    g.seen_change(0.25)
    assert not g.standstill_due(0.70)
    assert g.stood_still(0.40) and not g.stood_still(0.39)
    assert not Governor().stood_still(0.90)


def test_a_standstill_is_counted_from_entry_to_compute_when_that_is_later():
    g = Governor()
    g.seen_change(0.05)  # an early first version, while the schedule still says to read
    assert g.catch_up(0.21) == "compute"
    assert not g.standstill_due(0.22)
    assert not g.standstill_due(0.35)
    assert g.standstill_due(0.36)


def test_a_return_to_compute_puts_the_standstill_note_off():
    g = Governor()
    assert g.catch_up(0.25) == "compute"
    g.seen_change(0.25)
    assert g.advance("check")
    assert g.back("compute", 0.46)
    assert not g.standstill_due(0.47)
    assert not g.standstill_due(0.60)
    assert g.standstill_due(0.61)


OK = {"low": "ok", "medium": "ok", "high": "ok", "max": "unknown: 500"}


def test_effort_follows_the_state():
    assert {state: effort_for(state, OK, "high") for state in STATES} == {
        "intake": "medium",
        "documents": "medium",
        "basis": "high",
        "compute": "high",
        "check": "high",
        "qa": "medium",
        "issue": "low",
    }
    assert effort_for("compute", OK, "medium") is None  # never above the level the model is set to


def test_unmeasured_levels_are_not_sent():
    assert effort_for("issue", {**OK, "low": "unknown: 429"}, "high") is None
    assert effort_for("issue", {**OK, "low": "rejected: 400"}, "high") is None
    assert effort_for("compute", {}, "high") is None


def test_plateau_needs_three_flat_passes():
    assert not plateau("min", [100.0, 99.9, 99.8])  # three values are not three passes after a start
    assert plateau("min", [100.0, 99.9, 99.8, 99.5])
    assert plateau("min", [100.0, 99.9, 99.8, 98.9])  # no pass gains 1% on the best before it
    assert plateau("min", [100.0, 99.1, 98.2, 97.3])
    assert not plateau("min", [100.0, 99.5, 98.0, 97.9])  # the second pass gains 1.5%
    assert plateau("min", [1000.0, 1200.0, 1100.0, 1050.0])  # three passes, none better
    assert plateau("min", [100.0, 90.0, 99.9, 99.8, 99.5])  # none of the passes beats the best so far
    assert plateau("min", [100.0, 90.0, 95.0, 92.0, 90.5])
    assert plateau("max", [50.0, 50.2, 50.1, 50.3])
    assert not plateau("max", [50.0, 50.2, 50.1, 51.0])
    assert plateau("min", [0.0, 0.0, 0.0, 0.0])


DOCUMENTED = {"low": "documented", "medium": "documented", "high": "documented", "max": "unknown: 429"}


def test_documented_levels_are_sent_when_none_is_measured():
    assert effort_for("issue", DOCUMENTED, "high") == "low" and effort_for("basis", DOCUMENTED, "high") == "high"
    assert effort_for("issue", {**DOCUMENTED, "medium": "ok"}, "high") is None  # a measured profile wins


def test_doclevels_off_sends_only_measured_levels(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "doclevels")
    assert effort_for("issue", DOCUMENTED, "high") is None


def test_only_listing_and_reading_commands_are_routine():
    from ple.orchestrator import _read_only

    for command in ("ls -la 2>/dev/null", "grep -n QX notes.txt | wc -l", "find . -name '*.pdf'", "cat a; head b"):
        assert _read_only(command), command
    for command in ("cat a > b", "find . -exec rm {} +", "python3 size.py", "ls $(rm x)", "sort a | tee b", ""):
        assert not _read_only(command), command
