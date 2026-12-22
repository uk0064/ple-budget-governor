from ple.manifest import Deliverable, extract


def paths(m):
    return [d.path for d in m.deliverables]


def test_opening_sentence_absolute_path():
    m = extract("You are working in `/work/job`. Write your deliverable to `/work/job/output/package.zip`.", "/work")
    assert paths(m) == ["/work/job/output/package.zip"]
    assert m.deliverables[0].format == "zip"
    assert m.deliverables[0].kind == "file"


def test_save_as_absolute_and_bare_names():
    m = extract(
        "Prepare the memo. Save it as /work/Review_Memo.docx please.\nAlso save the table as summary.csv.", "/work"
    )
    assert set(paths(m)) == {"/work/Review_Memo.docx", "/work/summary.csv"}


def test_relative_paths_resolve_against_workdir():
    m = extract("Put your note in `output/note.md`.", "/work/job")
    assert m.deliverables[0].path == "/work/job/output/note.md"


def test_inputs_are_not_deliverables():
    text = "Use `project/specs/loads.pdf` and `templates/register.schema.json`. Write your deliverable to `/w/output/a.zip`."
    assert paths(extract(text, "/w")) == ["/w/output/a.zip"]


def test_a_later_path_after_a_deliverable_is_not_one():
    text = "Write your deliverable to `/w/report.md`, following `templates/report_outline.md`."
    assert paths(extract(text, "/w")) == ["/w/report.md"]


def test_a_list_of_paths_after_one_verb_are_all_deliverables():
    text = "Write `calc.xlsx`, `register.csv` and `basis.md` to the job folder."
    assert paths(extract(text, "/w")) == ["/w/calc.xlsx", "/w/register.csv", "/w/basis.md"]


def test_zip_members_from_a_deliverables_section():
    text = (
        "Write your deliverable to `/w/output/submission.zip`.\n\n## Deliverables\n"
        "1. `calc.xlsx` — the calculation workbook\n2. `register.csv` — one row per requirement\n"
        "3. `design_basis.md` — the basis; follow `templates/basis.schema.json`\n"
        "| File | Contents |\n|---|---|\n| `drawing.dxf` | the plan |\n"
        "## Notes\n- `other.csv` is not a member\n"
    )
    (zipd,) = extract(text, "/w").deliverables
    assert zipd.members == ("calc.xlsx", "register.csv", "design_basis.md", "drawing.dxf")


def test_output_folder_and_directory_deliverables():
    m = extract("Save everything under `output/`.", "/w")
    assert m.deliverables == [Deliverable("/w/output", None, "dir")]


def test_workdir_named_output_does_not_make_inputs_deliverables():
    m = extract("Read `specs/loads.csv`. Write `report.md`.", "/output")
    assert paths(m) == ["/output/report.md"]


def test_duplicates_and_no_paths():
    text = "Write your deliverable to `/w/output/a.zip`. Remember: `/w/output/a.zip` is graded."
    assert len(extract(text, "/w").deliverables) == 1
    assert extract("Answer the question in your final message.", "/w").deliverables == []


def test_covers_normalizes_paths():
    m = extract("Write your deliverable to `/w/output/a.zip`.", "/w")
    assert m.covers("/w/output/../output/a.zip")
    assert not m.covers("/w/output/b.zip")


def test_files_inside_a_directory_deliverable_are_covered():
    m = extract("Save everything under `output/`.", "/w")
    assert m.covers("/w/output/figures/plan.pdf")
    assert m.get("/w/output/figures/plan.pdf") == Deliverable("/w/output/figures/plan.pdf", "pdf", "file")
    assert not m.covers("/w/scratch.py")


def test_folders_and_to_dict():
    m = extract("Write `/w/out/a.csv` and save everything under `output/`.", "/w")
    assert m.folders() == ["/w/out", "/w/output"]
    assert m.to_dict()["deliverables"][0] == {"path": "/w/out/a.csv", "format": "csv", "kind": "file", "members": []}


def test_a_path_inside_a_parenthetical_aside_is_not_reached():
    text = "The archive is written by a helper script (`packer` and the parts `meta/index.xml`, `x.xml`)."
    assert extract(text, "/w").deliverables == []


def test_templates_and_schemas_are_inputs():
    text = "4. `issue.csv`: columns per `templates/issue.schema.json`. Save it with `templates/copy.xlsx` open."
    assert extract(text, "/w").deliverables == []


def test_plural_noun_is_not_a_verb_and_values_are_not_paths():
    text = "Tab names and pen names are in `docs/`. The ratio is written `12/k` for k bolts."
    assert extract(text, "/w").deliverables == []


def test_a_bare_name_refers_to_the_deliverable_of_that_name():
    text = "Write your deliverable to `/w/output/submission.zip`.\n\n    cd output; zip -q -r submission.zip files\n"
    assert paths(extract(text, "/w")) == ["/w/output/submission.zip"]


def test_members_listed_after_a_containing_line_in_several_styles():
    text = (
        "## What you must deliver\n\nWrite **`output/package.zip`** with these files inside:\n\n"
        "**1. `ledger.xlsx`** — four worksheets.\n\n* `Panels`: a row for each panel\n"
        "2. **`layout.json`** — the layout\n### 3. `sketch.dxf` — the sketch\n- `method.md` -- the method\n"
        "## How it is graded\n- `other.csv` is not a member\n"
    )
    (zipd,) = extract(text, "/w").deliverables
    assert zipd.members == ("ledger.xlsx", "layout.json", "sketch.dxf", "method.md")


def test_members_after_a_containing_line_without_a_heading():
    text = "Deliver `output/bundle.zip` containing:\n\n- `members.csv` -- a row per member\n- `costs.csv` -- totals\n"
    (zipd,) = extract(text, "/w").deliverables
    assert zipd.members == ("members.csv", "costs.csv")


def test_relative_paths_resolve_against_the_folder_the_instruction_works_in():
    text = (
        "You are working in `/fs/job_a`. Write your deliverable to `/fs/job_a/output/submission.zip`.\n"
        "Write an early draft of `output/submission.zip` soon, then improve it where it is."
    )
    m = extract(text, "/fs")
    assert paths(m) == ["/fs/job_a/output/submission.zip"]
    assert m.workdir == "/fs/job_a"
    assert m.covers("output/submission.zip")


def test_a_stated_working_directory_is_used_for_bare_names():
    m = extract("Your working directory is `/data/task`. Save the memo as memo.docx.", "/")
    assert paths(m) == ["/data/task/memo.docx"]


def test_paths_joined_by_or_are_alternatives_not_deliverables():
    text = "Save the memo as `memo.docx` or `memo.pdf`. Write `calc.csv`, `calc.xlsx`, or `calc.json`. Write `a.md`."
    assert paths(extract(text, "/w")) == ["/w/a.md"]


def test_a_negated_verb_does_not_reach():
    text = "Do not write to `project/`. Never save files in `inputs/`. Don't put anything in `refs/`. Write `out.md`."
    assert paths(extract(text, "/w")) == ["/w/out.md"]


def test_the_workdir_itself_is_never_a_deliverable():
    for text in ("Save all your files in `/app/`.", "Save everything in `./`.", "Write your files under `/`."):
        assert paths(extract(text, "/app")) == []


def test_a_scratch_folder_is_not_the_stated_workdir():
    text = "You may work in `/tmp/scratch` for temporary files. Write `output/report.md`."
    assert paths(extract(text, "/app")) == ["/app/output/report.md"]
    text = "You can work in `/data/cache` for intermediate results. Write `output/report.md`."
    assert paths(extract(text, "/app")) == ["/app/output/report.md"]


def test_zip_members_end_where_the_list_ends():
    text = (
        "Write `submission.zip`. The zip must contain:\n- `calc.xlsx`\n- `memo.md`\n"
        "Inputs you can use:\n- `loads.csv`\n- `site.pdf`\n\nMore text.\n- `other.txt`\n"
    )
    assert extract(text, "/w").deliverables[0].members == ("calc.xlsx", "memo.md")


def test_sibling_deliverables_are_not_zip_members():
    text = "## Deliverables\n- `submission.zip` containing the calcs\n- `summary.md`\n- `calc.xlsx`\n"
    m = extract(text + "Write `submission.zip` and `summary.md`.", "/w")
    assert paths(m) == ["/w/submission.zip", "/w/summary.md"]
    assert m.deliverables[0].members == ("calc.xlsx",)


def test_wrapped_member_lines_do_not_end_the_list():
    text = (
        "Return `out/pack.zip` containing\n\n- `beams.csv` -- one row per beam,\n  wrapped onto a second line\n"
        "- `notes.md` -- the method\n\nOther files: `site.pdf`\n"
    )
    assert extract(text, "/w").deliverables[0].members == ("beams.csv", "notes.md")


def test_a_member_named_with_a_declared_placeholder_is_listed_once_per_value():
    text = (
        "Deliver `out/pack.zip` containing a set for both sites, S in {NORTH, SOUTH}:\n\n"
        "1. `LAYOUT_S.dxf` -- the plan\n2. `SIZING_S.xlsx` -- the workbook\n3. `basis.md` -- the method\n"
    )
    assert extract(text, "/w").deliverables[0].members == (
        "LAYOUT_NORTH.dxf",
        "LAYOUT_SOUTH.dxf",
        "SIZING_NORTH.xlsx",
        "SIZING_SOUTH.xlsx",
        "basis.md",
    )


def test_a_placeholder_is_replaced_only_as_a_whole_part_of_a_name():
    text = (
        "Deliver `out/pack.zip` containing, for every site S ∈ {`EAST`, `WEST`}:\n\n"
        "- `SITES_S.csv` -- one row per bay\n- `S-notes.md` -- the method\n- `SUMMARY.md` -- the totals\n"
    )
    assert extract(text, "/w").deliverables[0].members == (
        "SITES_EAST.csv",
        "SITES_WEST.csv",
        "EAST-notes.md",
        "WEST-notes.md",
        "SUMMARY.md",
    )


def test_a_letter_no_sentence_declares_stays_in_the_member_name():
    text = "Deliver `out/pack.zip` containing:\n\n- `PLAN_S.dxf` -- the plan\n- `notes.md` -- the method\n"
    assert extract(text, "/w").deliverables[0].members == ("PLAN_S.dxf", "notes.md")


def test_a_deliverable_path_with_a_declared_placeholder_is_one_file_per_value():
    text = "For each zone Z in {A1, B2}, write `output/LOADS_Z.csv`. Also write `output/basis.md`."
    assert paths(extract(text, "/w")) == ["/w/output/LOADS_A1.csv", "/w/output/LOADS_B2.csv", "/w/output/basis.md"]


def test_a_set_that_is_not_a_list_of_names_declares_no_placeholder():
    text = (
        "Deliver `out/pack.zip` containing, with the factor K in {0.5 to 1.5}:\n\n"
        "- `TABLE_K.csv` -- the factors\n- `notes.md` -- the method\n"
    )
    assert extract(text, "/w").deliverables[0].members == ("TABLE_K.csv", "notes.md")


def test_a_column_with_listed_values_is_no_placeholder_for_file_names():
    text = (
        "Deliver `out/pack.zip` containing:\n\n- `register.csv` -- one row per item, with status in {OPEN, CLOSED}\n"
        "- `status.md` -- what is still open\n- `status_log.csv` -- each change\n"
    )
    assert extract(text, "/w").deliverables[0].members == ("register.csv", "status.md", "status_log.csv")


def test_an_optional_deliverable_is_not_required():
    text = (
        "Write the QX tray routes to `output/routes.json`.\n"
        "7. **Site diary (optional)** — You may add `output/qx_notes.md` for anything not settled.\n"
        "If you wish, add a sketch at `output/sketch.png`."
    )
    m = extract(text, "/work")
    assert [d.path for d in m.deliverables] == ["/work/output/routes.json"]
    assert [d.path for d in m.optional] == ["/work/output/qx_notes.md", "/work/output/sketch.png"]


def test_a_permission_elsewhere_in_the_sentence_does_not_make_a_path_optional():
    for text in (
        "You may use any method you like, but write the QX results to `output/results.csv`.",
        "Using the optional QX survey data, save the sizing to `output/sizing.xlsx`.",
        "Using the optional QX survey data save the sizing to `output/sizing.xlsx`.",
        "You may need to write `output/qx_log.txt` as well.",
        "You may use any tool; you must write `output/results.csv`.",
    ):
        m = extract(text, "/work")
        assert len(m.deliverables) == 1 and m.optional == [], text


def test_a_leading_permission_makes_the_next_path_optional():
    m = extract("Write `output/a.json`. Optionally, write `output/qx_extra.md`.", "/work")
    assert [d.path for d in m.deliverables] == ["/work/output/a.json"]
    assert [d.path for d in m.optional] == ["/work/output/qx_extra.md"]


def test_optional_off_keeps_every_path_required(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "optional")
    m = extract("Write `output/a.json`. You may write `output/b.md` too.", "/work")
    assert [d.path for d in m.deliverables] == ["/work/output/a.json", "/work/output/b.md"] and m.optional == []
