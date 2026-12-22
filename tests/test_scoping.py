"""Stage scoping: the basis stage's exit checks, the issue stage's refusals and the app tools each brief names."""

from ple import domain, orchestrator
from tests.test_orchestrator import Spend, run


async def basis_exit(tmp_path, record):
    target, seen = tmp_path / "output" / "drop.json", {}

    async def solve(session):
        await orchestrator.before_call(session, Spend(spent_usd=0.12))
        for args in record:
            await domain.call(session, "requirement", args)
        seen["exit"] = await orchestrator.before_call(session, Spend(spent_usd=0.21))
        seen["held"] = await orchestrator.before_call(session, Spend(spent_usd=0.23))
        seen["after"] = await orchestrator.before_call(session, Spend(spent_usd=0.27))
        seen["next"] = await orchestrator.before_call(session, Spend(spent_usd=0.28))
        seen["late"] = await orchestrator.before_call(session, Spend(spent_usd=0.31))

    await run(tmp_path, solve, f"Size the QX feeders and write `{target}`.")
    return seen


async def test_basis_returns_when_a_hard_requirement_has_no_limit(tmp_path):
    seen = await basis_exit(tmp_path, [{"id": "R1", "text": "keep the QX drop small", "kind": "hard"}])
    assert seen["exit"].startswith("Back to stage 2, basis (21% of the budget used).")
    assert "R1 (keep the QX drop small) has no limit" in seen["exit"]
    assert seen["held"] is None
    assert seen["after"].startswith("Stage 3, first version (27% of the budget used).")


async def test_a_basis_return_puts_the_first_version_reminder_off_by_its_time(tmp_path):
    seen = await basis_exit(tmp_path, [{"id": "R1", "text": "keep the QX drop small", "kind": "hard"}])
    assert seen["next"] is None  # the return took 5% of the budget, so the first version is due at 30%
    assert seen["late"] and "31%" in seen["late"] and str(tmp_path / "output" / "drop.json") in seen["late"]


async def test_basis_goes_on_when_every_hard_requirement_has_a_limit(tmp_path):
    seen = await basis_exit(tmp_path, [{"id": "R1", "text": "QX drop", "kind": "hard", "limit": "<= 3 %"}])
    assert seen["exit"].startswith("Stage 3, first version (21% of the budget used).")


async def test_exitchecks_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "exitchecks")
    seen = await basis_exit(tmp_path, [{"id": "R1", "text": "keep the QX drop small", "kind": "hard"}])
    assert seen["exit"].startswith("Stage 3, first version (21% of the budget used).")


async def issue_stage_answers(tmp_path):
    seen = {}

    async def solve(session):
        seen["early"] = orchestrator.refusal(session, "kb_search")
        await orchestrator.before_call(session, Spend(spent_usd=0.86))
        seen["late"] = [orchestrator.refusal(session, name) for name in ("kb_search", "delegate", "read_file")]

    await run(tmp_path, solve, f"Write `{tmp_path / 'output' / 'a.csv'}`.")
    return seen


async def test_issue_stage_refuses_new_reading(tmp_path):
    seen = await issue_stage_answers(tmp_path)
    assert seen["early"] is None
    search, delegate, read = seen["late"]
    assert search.startswith("error: kb_search is closed in the issue stage") and "read_file" in search
    assert delegate.startswith("error: delegate is closed") and read is None


async def test_scoped_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "scoped")
    seen = await issue_stage_answers(tmp_path)
    assert seen["late"] == [None, None, None]


CATALOG = {
    "cad__export_drawing": "Export the current drawing sheet to PDF",
    "cad__list_layers": "List the layers of the open model",
    "cad__route_cable_tray": "Route a cable tray between two points avoiding clashes",
    "cad__check_clashes": "Check the model for clashes between trays and ducts",
    "cad__set_color": "Set the display colour of an element",
}


async def briefs_with_catalog(tmp_path):
    seen = {}

    async def solve(session):
        orchestrator.set_catalog(session, CATALOG)
        seen["basis"] = await orchestrator.before_call(session, Spend(spent_usd=0.12))
        seen["compute"] = await orchestrator.before_call(session, Spend(spent_usd=0.21))

    await run(tmp_path, solve, f"Route the QX cable trays clash-free and write `{tmp_path / 'output' / 'a.csv'}`.")
    return seen


async def test_briefs_name_the_top_catalog_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator, "RANKED", 3)
    seen = await briefs_with_catalog(tmp_path)
    line = seen["compute"].split("App tools for this stage: ")[1]
    named = line.split(" (")[0].split(", ")
    assert named == ["cad__route_cable_tray", "cad__check_clashes"]  # a tool sharing no word is left out
    assert "App tools for this stage: cad__route_cable_tray, " in seen["basis"]


async def test_the_ranking_keeps_to_its_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator, "RANKED", 1)
    seen = await briefs_with_catalog(tmp_path)
    assert "App tools for this stage: cad__route_cable_tray (" in seen["compute"]


async def test_mcprank_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "mcprank")
    seen = await briefs_with_catalog(tmp_path)
    assert "App tools" not in seen["compute"] and "App tools" not in seen["basis"]


async def documents_exit(tmp_path, unclear=True):
    from tests.test_documents import drawing, with_facts

    target, seen = tmp_path / "output" / "drop.json", {}

    async def solve(session):
        await orchestrator.before_call(session, Spend(spent_usd=0.06))
        rev = "B" if unclear else "C"
        domain.state_for(session).register = with_facts(
            {"dwg/QX-101_a.dxf": drawing("QX-101", "B"), "dwg/QX-101_b.dxf": drawing("QX-101", rev)}
        )
        seen["exit"] = await orchestrator.before_call(session, Spend(spent_usd=0.11))
        seen["held"] = await orchestrator.before_call(session, Spend(spent_usd=0.12))
        seen["after"] = await orchestrator.before_call(session, Spend(spent_usd=0.14))

    await run(tmp_path, solve, f"Size the QX feeders and write `{target}`.")
    return seen


async def test_leaving_documents_with_unclear_revisions_returns_once(tmp_path):
    seen = await documents_exit(tmp_path)
    assert seen["exit"].startswith("Back to document control (11% of the budget used).")
    assert "QX-101" in seen["exit"] and "decide" in seen["exit"]
    assert seen["held"] is None
    assert seen["after"].startswith("Stage 2, basis (14% of the budget used).")


async def test_documents_go_on_when_the_current_set_is_clear(tmp_path):
    seen = await documents_exit(tmp_path, unclear=False)
    assert seen["exit"].startswith("Stage 2, basis (11% of the budget used).")


async def test_docexit_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "docexit")
    seen = await documents_exit(tmp_path)
    assert seen["exit"].startswith("Stage 2, basis (11% of the budget used).")


async def check_exit(tmp_path, record):
    target, seen = tmp_path / "output" / "drop.json", {}

    async def solve(session):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('{"drop": 2.1}\n')
        await orchestrator.before_call(session, Spend(spent_usd=0.75))
        for args in record:
            await domain.call(session, "requirement", args)
        seen["exit"] = await orchestrator.before_call(session, Spend(spent_usd=0.80))
        seen["held"] = await orchestrator.before_call(session, Spend(spent_usd=0.81))
        seen["after"] = await orchestrator.before_call(session, Spend(spent_usd=0.83))
        seen["state"] = orchestrator._runs[session].governor.state

    await run(tmp_path, solve, f"Size the QX feeders and write `{target}`.")
    return seen


UNCHECKED = [{"id": "R1", "text": "QX drop", "kind": "hard", "limit": "<= 3 %"}]


async def test_leaving_check_with_unchecked_hard_requirements_returns_once(tmp_path):
    seen = await check_exit(tmp_path, UNCHECKED)
    assert seen["exit"].startswith("Back to the check (80% of the budget used).")
    assert "R1 (QX drop)" in seen["exit"]
    assert seen["held"] is None
    assert seen["state"] == "qa"


async def test_a_requirement_bound_to_a_deliverable_is_checked_by_the_harness(tmp_path):
    bound = [{**UNCHECKED[0], "where": str(tmp_path / "output" / "drop.json") + "#drop"}]
    seen = await check_exit(tmp_path, bound)
    assert not (seen["exit"] or "").startswith("Back to the check")


async def test_checkexit_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checkexit")
    seen = await check_exit(tmp_path, UNCHECKED)
    assert not (seen["exit"] or "").startswith("Back to the check")
