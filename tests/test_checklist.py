"""The task's own list of asks, and the column, sheet and key names it requires, read from the instruction."""

from ple.checklist import Item, Name, coverage_note, extract

NUMBERED = """Prepare the valve package for the east wing.

1. List every valve with its tag
   and its size in inches.
2) Give the pressure class of each valve.
(c) Note any valve that needs a bypass.

Also:
- Mark the isolation valves.
* Flag valves within 2 m of a door.
"""


def test_numbered_and_bulleted_items():
    c = extract(NUMBERED)
    assert [i.id for i in c.items] == ["C1", "C2", "C3", "C4", "C5"]
    assert c.items[0] == Item("C1", "List every valve with its tag and its size in inches.")
    assert c.items[2].text == "Note any valve that needs a bypass."
    assert c.items[4].text == "Flag valves within 2 m of a door."
    assert c.more == 0


def test_prose_instruction_uses_modal_sentences():
    text = (
        "The client wants a short note on the chiller swap. The note must name the new chiller model. "
        "Keep the tone plain. The total cost must be at most $40,000 including labour."
    )
    c = extract(text)
    assert [i.text for i in c.items] == [
        "The note must name the new chiller model.",
        "The total cost must be at most $40,000 including labour.",
    ]


def test_modal_sentences_are_added_to_short_lists():
    text = "Write the memo.\n\n- Cover the roof drains.\n\nThe memo must not exceed two pages."
    assert [i.text for i in extract(text).items] == ["Cover the roof drains.", "The memo must not exceed two pages."]


def test_duplicates_are_dropped_and_long_items_trimmed():
    text = "- Check the pumps.\n- Check the pumps.\n- " + "x" * 400 + "\n- Size the tank."
    c = extract(text)
    assert [i.id for i in c.items] == ["C1", "C2", "C3"]
    assert len(c.items[1].text) == 220


def test_long_lists_are_capped():
    c = extract("\n".join(f"- Inspect panel P-{n}." for n in range(100)))
    assert len(c.items) == 25 and c.more == 75
    assert coverage_note(c).endswith("(and 75 more items in the task)")


def test_coverage_note_copy():
    note = coverage_note(extract(NUMBERED))
    assert note.startswith(
        "Before you finish, check the deliverables against the task's own list. Make sure each item below is "
        "answered in a deliverable, fix what is missing, then give your final summary:\nC1. List every valve"
    )
    assert "\nC5. Flag valves within 2 m of a door." in note
    assert "more items" not in note


def test_names_need_a_column_word_and_a_deliverable():
    c = extract("Write `out/pumps.csv` with columns `pump_id` and `flow_gpm`.", ["/w/out/pumps.csv"])
    assert c.names == (Name("pump_id", "column", "/w/out/pumps.csv"), Name("flow_gpm", "column", "/w/out/pumps.csv"))


def test_names_without_a_deliverable_in_the_sentence_have_no_file():
    c = extract("Each row needs a `tag` field.", ["/w/out/pumps.csv"])
    assert c.names == (Name("tag", "column", None),)


def test_paths_and_plain_code_are_not_names():
    assert extract("Run `python make.py` and read `data/in.csv`.").names == ()
    assert extract("Use `R-30` insulation on the `north` wall.").names == ()


def test_sheet_and_key_kinds():
    c = extract(
        "Add a sheet named `Summary` to `out/calc.xlsx`. Write `out/r.json` with keys `sum_usd` and `margin`.",
        ["/w/out/calc.xlsx", "/w/out/r.json"],
    )
    assert c.names == (
        Name("Summary", "sheet", "/w/out/calc.xlsx"),
        Name("sum_usd", "key", "/w/out/r.json"),
        Name("margin", "key", "/w/out/r.json"),
    )


def test_json_deliverable_makes_fields_keys():
    c = extract("- `out/r.json`: fields `drop_v` and `ok`.", ["/w/out/r.json"])
    assert [(n.name, n.kind) for n in c.names] == [("drop_v", "key"), ("ok", "key")]


def test_markdown_schema_table():
    text = "Write `out/bom.csv` with this schema:\n\n| Column | Meaning |\n|---|---|\n| `tag` | item tag |\n| `qty` | count |\n"
    c = extract(text, ["/w/out/bom.csv"])
    assert [(n.name, n.kind) for n in c.names] == [("tag", "column"), ("qty", "column")]
    assert all(i.text[:1] != "|" for i in c.items)


def test_short_checklists_give_no_coverage_pass():
    assert coverage_note(extract("Write `a.txt`.")) == ""


def test_names_must_sit_next_to_the_word():
    text = (
        "Every field is checked. No field may contain `TBD`, `NaN` or `<fill in>`. Tags such as `AB-1` and `AB01` "
        "match the header. `sum_qx` goes on the cover and adds them up. The `value` column holds numbers."
    )
    assert extract(text).names == (Name("value", "column", None),)


def test_runs_joined_by_dots_and_comma_lists():
    c = extract(
        "1. `pumps.csv` — one row per pump. Columns: `pump_id` · `flow_gpm` · `head_ft`\n"
        "2. `tanks.csv` -- one row per tank: `tank_id, volume_gal, material`\n",
        ["/w/out/pumps.csv", "/w/out/tanks.csv"],
    )
    assert [(n.name, n.file) for n in c.names] == [
        ("pump_id", "/w/out/pumps.csv"),
        ("flow_gpm", "/w/out/pumps.csv"),
        ("head_ft", "/w/out/pumps.csv"),
        ("tank_id", "/w/out/tanks.csv"),
        ("volume_gal", "/w/out/tanks.csv"),
        ("material", "/w/out/tanks.csv"),
    ]


def test_a_plural_lead_in_names_the_items_below_it():
    text = (
        "Write `out/valves.csv` with these columns:\n- `tag` — the valve tag\n- `size_in` — nominal size\n\n"
        "Give each key a line, with none left out:\n- `QX_KPA`\n"
    )
    c = extract(text, ["/w/out/valves.csv"])
    assert c.names == (Name("tag", "column", "/w/out/valves.csv"), Name("size_in", "column", "/w/out/valves.csv"))


def test_a_heading_that_names_a_deliverable_gives_the_file():
    text = "### 2. `calc.xlsx`\n\nSheet `Loads` with columns `case` and `kw`.\n"
    c = extract(text, ["/w/out/calc.xlsx"])
    assert c.names == (
        Name("Loads", "sheet", "/w/out/calc.xlsx"),
        Name("case", "column", "/w/out/calc.xlsx"),
        Name("kw", "column", "/w/out/calc.xlsx"),
    )


def test_input_sections_give_no_items_or_names():
    text = (
        "## Situation\n\n- `criteria/` — the design criteria\n- `geo/` — the boring logs with columns `depth_ft`\n"
        "- The site drains north.\n\n## Deliverable\n\n- Size the footings.\n- List the soil classes.\n"
        "- State the bearing pressure.\n"
    )
    c = extract(text)
    assert [i.text for i in c.items] == ["Size the footings.", "List the soil classes.", "State the bearing pressure."]
    assert c.names == ()


def test_items_that_only_describe_an_input_path_are_dropped():
    text = "- `docs/rules.md`: the drawing rules.\n- `out/plan.dxf`: the plan you produce.\n- Check the setbacks.\n"
    c = extract(text, ["/w/out/plan.dxf"])
    assert [i.text for i in c.items] == ["`out/plan.dxf`: the plan you produce.", "Check the setbacks."]


def test_absolute_deliverable_paths_name_their_file():
    c = extract("Write `/workdir/out/r.json` with fields `sum_usd` and `items`.", ["/workdir/out/r.json"])
    assert c.names == (Name("sum_usd", "key", "/workdir/out/r.json"), Name("items", "key", "/workdir/out/r.json"))


def test_an_ask_heading_that_mentions_inputs_is_read():
    text = (
        "## Background\n\n1. The site has two pumps.\n2. Each pump is rated 120 gpm.\n\n"
        "## Deliverables (use the provided template)\n\n1. Size each feeder.\n2. Report the voltage drop.\n"
        "3. List the breakers.\n\n## Output format and references\n\n- Cite the clause for each limit.\n"
    )
    c = extract(text, [])
    assert [i.text for i in c.items] == [
        "Size each feeder.",
        "Report the voltage drop.",
        "List the breakers.",
        "Cite the clause for each limit.",
    ]
