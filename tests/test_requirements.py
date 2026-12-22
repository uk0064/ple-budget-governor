"""Requirement records: limits with units, self-tests, and checks of values against them."""

import pytest

from ple.documents import build
from ple.requirements import Requirements, holds, parse_limit, self_test, unit_from_header
from ple.units import format_quantity, parse_quantity


@pytest.mark.parametrize(
    "text, op",
    [
        ("<= 3 %", "<="),
        ("≤3%", "<="),
        ("max 3 %", "<="),
        ("at most 3 %", "<="),
        ("no more than 3 %", "<="),
        ("< 3 %", "<"),
        (">= 12 in", ">="),
        ("≥ 12 in", ">="),
        ("min 12 in", ">="),
        ("at least 12 in", ">="),
        ("no less than 12 in", ">="),
        ("> 12 in", ">"),
        ("= 480 V", "=="),
        ("== 480 V", "=="),
        ("480 V ± 5 %", "between"),
        ("= 2 in ± 0.25 in", "between"),
        ("between 10 ft and 20 ft", "between"),
        ("between 10 and 20 ft", "between"),
        ("10 to 20 ft", "between"),
        ("10–20 ft", "between"),
        ("count = 24", "=="),
        ("sum <= 150,000 USD", "<="),
        ("total <= $150,000", "<="),
    ],
)
def test_limit_forms(text, op):
    assert parse_limit(text).op == op


def test_aggregates_and_display():
    assert parse_limit("count = 24").aggregate == "count"
    assert parse_limit("sum <= 150,000 USD").aggregate == "sum"
    assert parse_limit("≤3%").text == "<= 3 %"
    assert parse_limit("10–20 ft").text == "between 10 ft and 20 ft"
    assert parse_limit("sum <= 150,000 USD").text == "sum <= 150000 USD"


def test_plus_minus_percent_bounds():
    limit = parse_limit("480 V ± 5 %")
    assert (format_quantity(limit.low, "V"), format_quantity(limit.high, "V")) == ("456 V", "504 V")
    inches = parse_limit("= 2 in ± 0.25 in")
    assert (format_quantity(inches.low, "in"), format_quantity(inches.high, "in")) == ("1.75 in", "2.25 in")


def test_unparseable_limits_name_the_accepted_forms():
    with pytest.raises(ValueError, match="<= 3 %"):
        parse_limit("about 3%")
    with pytest.raises(ValueError, match="furlongs"):
        parse_limit("<= 3 furlongs")
    with pytest.raises(ValueError, match="between"):
        parse_limit("between 3 ft and 2 kg")


def test_holds_converts_units():
    assert holds(parse_limit("<= 3 %"), parse_quantity("0.029"))
    assert not holds(parse_limit(">= 12 in"), parse_quantity("0.9 ft"))
    assert holds(parse_limit(">= 12 in"), parse_quantity("1 ft"))
    assert holds(parse_limit("= 480 V"), parse_quantity("480.0000001 V"))
    assert not holds(parse_limit("< 3 %"), parse_quantity("3 %"))
    assert holds(parse_limit("<= 0.1"), parse_quantity("0.30000000000000004") / 3)


def test_holds_with_temperatures():
    assert holds(parse_limit("<= 95 °F"), parse_quantity("34 °C"))
    assert not holds(parse_limit("<= 95 °F"), parse_quantity("36 °C"))


def test_self_test_pairs():
    def shown(text, unit):
        compliant, violating = self_test(parse_limit(text))
        return format_quantity(compliant, unit), format_quantity(violating, unit)

    assert shown("<= 3 %", "%") == ("2.7 %", "3.3 %")
    assert shown(">= 0 psf", "psf") == ("1 psf", "-1 psf")
    assert shown("between 10 ft and 20 ft", "ft") == ("15 ft", "21 ft")
    assert shown("= 480 V", "V") == ("480 V", "528 V")
    assert shown("<= 95 °F", "°F") == ("85.5 °F", "104.5 °F")


def reqs(*paths):
    return Requirements(build("/w", [f"/w/{p}" for p in paths]) if paths else None, "/w")


def test_record_reply_and_update():
    r = reqs()
    assert r.record({"id": "R3", "text": "voltage drop", "limit": "<= 3 %"}) == (
        "Recorded R3: <= 3 % (hard, confirmed). Self-test: 2.7 % passes, 3.3 % fails."
    )
    assert r.record({"id": "R3", "text": "voltage drop", "limit": "<= 5 %", "kind": "soft", "status": "assumed"}) == (
        "Updated R3: <= 5 % (soft, assumed). Self-test: 4.5 % passes, 5.5 % fails."
    )
    assert r.record({"id": "R4", "text": "use copper conductors"}) == "Recorded R4: no limit (hard, confirmed)."
    assert [q.id for q in r.items()] == ["R3", "R4"]
    assert r.get("R3").limit.text == "<= 5 %"


def test_source_warnings(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "namehint")  # a name alone supersedes
    r = reqs("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf", "codes/NEC.pdf")
    reply = r.record({"id": "R1", "text": "flow", "limit": ">= 100 gpm", "source": "specs/Pump_Spec_RevA.pdf, 2.3"})
    assert reply.endswith(
        "\n- source specs/Pump_Spec_RevA.pdf looks superseded (older version of specs/Pump_Spec_RevB.pdf)"
    )
    reply = r.record({"id": "R2", "text": "drop", "limit": "<= 3 %", "source": "nowhere.pdf p. 4"})
    assert reply.endswith("\n- source nowhere.pdf is not among the project files")
    reply = r.record({"id": "R3", "text": "drop", "limit": "<= 3 %", "source": "NEC.pdf, 210.19(A)"})
    assert "\n" not in reply
    assert "\n" not in r.record({"id": "R5", "text": "x", "limit": "<= 1 %", "source": "ASCE 7-22 section 26.10"})


def test_check_values_with_bare_numbers_and_units():
    r = reqs()
    r.record({"id": "R3", "text": "drop", "limit": "<= 3 %"})
    reply = r.check_values({"id": "R3", "values": ["2.5", "3.4 %", "n/a"]})
    assert reply.splitlines() == [
        "R3 <= 3 %: not met (1 of 2 values)",
        "- value 2: 3.4 %",
        "- value 3: not a number (n/a)",
    ]
    assert r.get("R3").outcome == "not met" and r.get("R3").checked_at == "given values"
    assert r.check_values({"id": "R3", "values": ["2.5 %", "0.02"]}) == "R3 <= 3 %: met (2 values)"
    assert r.get("R3").outcome == "met"


def test_values_in_other_units_and_dimensions():
    r = reqs()
    r.record({"id": "R1", "text": "cover", "limit": ">= 12 in"})
    reply = r.check_values({"id": "R1", "values": ["1.1 ft", "310 mm", "4 kg"]})
    assert reply.splitlines() == ["R1 >= 12 in: met (2 values)", "- value 3: not comparable with in (4 kg)"]


def test_failing_lines_are_capped():
    r = reqs()
    r.record({"id": "R1", "text": "drop", "limit": "<= 3 %"})
    reply = r.check_values({"id": "R1", "values": [str(4 + n) for n in range(15)]})
    lines = reply.splitlines()
    assert lines[0] == "R1 <= 3 %: not met (15 of 15 values)"
    assert len(lines) == 12 and lines[-1] == "- and 5 more"


def test_count_and_sum():
    r = reqs()
    r.record({"id": "R1", "text": "three pumps", "limit": "count = 3"})
    assert r.check_values({"id": "R1", "values": ["P-1", "P-2", "P-3"]}) == "R1 count = 3: met (count 3)"
    r.record({"id": "R2", "text": "budget", "limit": "sum <= 10 USD"})
    assert r.check_values({"id": "R2", "values": ["4", "7"]}) == "R2 sum <= 10 USD: not met (sum 11 USD of 2 values)"


def test_record_rejects_bad_arguments_with_the_accepted_forms():
    r = reqs()
    assert r.record({"text": "x"}) == "error: id is required"
    assert r.record({"id": "R1"}) == "error: text is required"
    reply = r.record({"id": "R1", "text": "x", "limit": "about 3%"})
    assert reply.startswith("error:") and "<= 3 %" in reply
    reply = r.record({"id": "R1", "text": "x", "limit": "<= 3 furlongs"})
    assert reply.startswith("error:") and "furlongs" in reply
    reply = r.record({"id": "R1", "text": "x", "kind": "critical"})
    assert reply.startswith("error:") and "hard, soft, objective" in reply
    reply = r.record({"id": "R1", "text": "x", "status": "maybe"})
    assert reply.startswith("error:") and "confirmed, inferred, assumed, conflicted, unknown" in reply
    assert r.items() == []


def test_check_arguments():
    r = reqs()
    r.record({"id": "R1", "text": "drop", "limit": "<= 3 %"})
    r.record({"id": "R2", "text": "copper"})
    assert r.check_values({"id": "R9", "values": ["1"]}) == "error: no requirement R9; recorded: R1, R2"
    assert r.check_values({"id": "R2", "values": ["1"]}) == "error: R2 has no limit to check"
    assert r.check_values({"id": "R1"}) == "error: give values to check"
    assert r.check_values({"id": "R1", "values": [2.5, 3]}) == "R1 <= 3 %: met (2 values)"
    assert r.check_values({"id": "R1", "values": '["2.5"]'}) == "R1 <= 3 %: met (1 value)"
    assert r.check_values({"id": "r1", "values": "2.5"}) == "R1 <= 3 %: met (1 value)"
    assert reqs().check_values({"id": "R1", "values": ["1"]}) == "error: no requirement R1; recorded: none"


@pytest.mark.parametrize(
    "header, unit",
    [
        ("Length (ft)", "ft"),
        ("Length [ft]", "ft"),
        ("Length, ft", "ft"),
        ("VD_pct", "%"),
        ("flow_gpm", "gpm"),
        ("Size_A", "A"),
        ("Flow GPM", "GPM"),
        ("Notes", None),
        ("pump_id", None),
        ("", None),
    ],
)
def test_unit_from_header(header, unit):
    assert unit_from_header(header) == unit


def test_bare_numbers_take_the_header_unit_when_it_fits():
    r = reqs()
    r.record({"id": "R1", "text": "run", "limit": "<= 40 m"})
    assert r.judge(r.get("R1"), [("row 2", "120")], "length_ft") == "R1 <= 40 m: met (1 value)"
    assert r.judge(r.get("R1"), [("row 2", "120")], "load_kw").startswith("R1 <= 40 m: not met")


def test_final_block_lists_each_hard_requirement(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "namehint")  # a name alone supersedes
    r = reqs("specs/Spec_RevA.pdf", "specs/Spec_RevB.pdf")
    r.record({"id": "R1", "text": "Voltage drop", "limit": "<= 3 %", "source": "NEC 210.19", "where": "out/c.csv#vd"})
    r.record({"id": "R2", "text": "Minimum cover", "limit": ">= 24 in", "source": "specs/Spec_RevB.pdf 3.1"})
    r.record({"id": "R3", "text": "Pump count", "limit": "count = 2"})
    r.record({"id": "R4", "text": "Flow", "limit": ">= 100 gpm", "source": "specs/Spec_RevA.pdf 2"})
    r.record({"id": "R5", "text": "Budget", "limit": "sum <= 10 USD"})
    r.record({"id": "R6", "text": "Use copper"})
    r.record({"id": "R7", "text": "Nice to have", "limit": "<= 1 %", "kind": "soft"})
    r.judge(r.get("R1"), [("row 2", "2.5")])
    r.get("R1").checked_at = "out/c.csv#vd"
    r.check_values({"id": "R2", "values": ["20 in"]})
    r.check_values({"id": "R5", "values": ["4"]})
    assert r.final_block().splitlines() == [
        "Not closed: R2 not met (value 1: 20 in); R3 not checked; R6 not checked.",
        "Requirements:",
        "- R1 Voltage drop <= 3 % (NEC 210.19): met, checked at out/c.csv#vd",
        "- R2 Minimum cover >= 24 in (specs/Spec_RevB.pdf 3.1): not met",
        "- R3 Pump count count = 2: not checked",
        "- R4 Flow >= 100 gpm (specs/Spec_RevA.pdf 2): not checked",
        "- R5 Budget sum <= 10 USD: met (checked with given values)",
        "- R6 Use copper: not checked",
    ]
    assert reqs().final_block() == ""


def test_final_block_is_capped():
    r = reqs()
    for n in range(40):
        r.record({"id": f"R{n}", "text": "x", "limit": "<= 1 %"})
    lines = r.final_block(max_lines=10).splitlines()
    assert len(lines) == 10 and lines[-1] == "- and 33 more"


def test_out_of_range_units_are_errors_not_exceptions():
    r = reqs()
    assert r.record({"id": "R1", "text": "x", "limit": "<= 3 mm^999"}).startswith("error: ")
    r.record({"id": "R2", "text": "x", "limit": "<= 3 mm"})
    assert "not a number (2 mm^-999)" in r.check_values({"id": "R2", "values": ["2 mm^-999"]})


def test_temperatures_on_another_scale_are_not_compared():
    r = reqs()
    r.record({"id": "R1", "text": "supply rise", "limit": "<= 5 C"})
    reply = r.check_values({"id": "R1", "values": ["12 F"]})
    assert "not comparable with C" in reply and r.get("R1").outcome != "met"
    assert r.check_values({"id": "R1", "values": ["4 C"]}).startswith("R1 <= 5 C: met")
    r.record({"id": "R2", "text": "rise", "limit": "<= 9 delta_F"})
    assert r.check_values({"id": "R2", "values": ["5 delta_C"]}).startswith("R2 <= 9 delta_F: met")
    assert "not comparable" in r.check_values({"id": "R2", "values": ["4 F"]})


def test_judging_no_numbers_clears_an_earlier_outcome():
    r = reqs()
    r.record({"id": "R1", "text": "Pump flow", "limit": ">= 100 gpm"})
    r.check_values({"id": "R1", "values": ["120 gpm"]})
    req = r.get("R1")
    assert req.outcome == "met"
    r.judge(req, [("row 2", "TBD")], "flow_gpm", at="out/pumps.csv#flow_gpm")
    req.checked_at = "out/pumps.csv#flow_gpm"
    assert req.outcome == ""
    assert r.final_block() == "Not closed: R1 not checked.\nRequirements:\n- R1 Pump flow >= 100 gpm: not checked"


def test_final_block_can_give_the_reasons(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "namehint")  # a name alone supersedes
    r = reqs("specs/Spec_RevA.pdf", "specs/Spec_RevB.pdf")
    r.record({"id": "R1", "text": "Pump flow", "limit": ">= 100 gpm"})
    r.record({"id": "R2", "text": "Flow", "limit": ">= 100 gpm", "source": "specs/Spec_RevA.pdf 2"})
    r.record({"id": "R3", "text": "Head", "limit": ">= 50 ft", "where": "out/h.csv#head"})
    req = r.get("R1")
    r.judge(req, [("row 2", "TBD")], "flow_gpm", at="out/pumps.csv#flow_gpm")
    req.checked_at = "out/pumps.csv#flow_gpm"
    r.get("R3").failing = "out/h.csv is missing"
    assert r.final_block(reasons=True).splitlines() == [
        "Not closed: R1 not checked; R3 not checked.",
        "Requirements:",
        "- R1 Pump flow >= 100 gpm: not checked (no numbers at out/pumps.csv#flow_gpm)",
        "- R2 Flow >= 100 gpm (specs/Spec_RevA.pdf 2): not checked; cites a superseded document (specs/Spec_RevA.pdf)",
        "- R3 Head >= 50 ft: not checked (out/h.csv is missing)",
    ]
    assert r.final_block().splitlines()[2:] == [
        "- R1 Pump flow >= 100 gpm: not checked",
        "- R2 Flow >= 100 gpm (specs/Spec_RevA.pdf 2): not checked",
        "- R3 Head >= 50 ft: not checked",
    ]


def test_a_source_cited_by_number_and_revision_is_checked():
    from ple.docfacts import Facts, Listing

    r = reqs("dwg/E-210_Lighting.dxf", "dwg/E-210_Lighting_new.dxf", "admin/TR-031.pdf")
    r.register.add_facts("dwg/E-210_Lighting.dxf", Facts(number="E-210", revision="C", kind="drawing"))
    r.register.add_facts("dwg/E-210_Lighting_new.dxf", Facts(number="E-210", revision="D", kind="drawing"))
    listing = Listing("E-210", "C", "", "superseded", "p1", "E-210 C superseded")
    r.register.add_facts("admin/TR-031.pdf", Facts(number="TR-031", kind="change", listings=(listing,)))
    reply = r.record({"id": "R1", "text": "lux", "limit": ">= 300 lx", "source": "E-210 Rev C, note 4"})
    assert reply.endswith(
        "\n- source dwg/E-210_Lighting.dxf looks superseded (admin/TR-031.pdf lists E-210 rev C as superseded; older revision of E-210 (rev C; rev D is dwg/E-210_Lighting_new.dxf))"
    )
    assert r.superseded_source(r.get("R1")) == "dwg/E-210_Lighting.dxf"
    assert "\n" not in r.record({"id": "R2", "text": "lux", "limit": ">= 300 lx", "source": "E-210 Rev D, note 4"})


def test_authority_from_the_source_kind():
    from ple.docfacts import Facts

    r = reqs("specs/QX_Spec_26.pdf", "addenda/Addendum_02.pdf", "notes/site_walk.txt")
    r.register.add_facts("specs/QX_Spec_26.pdf", Facts(number="QX-26", kind="specification"))
    r.record({"id": "R1", "text": "drop", "limit": "<= 3 %", "source": "specs/QX_Spec_26.pdf, 2.3"})
    r.record({"id": "R2", "text": "drop", "limit": "<= 3 %", "source": "Addendum_02.pdf item 4"})
    r.record({"id": "R3", "text": "drop", "limit": "<= 3 %", "source": "notes/site_walk.txt"})
    r.record({"id": "R4", "text": "wind", "limit": ">= 110 mph", "source": "ASCE 7-22 section 26.5"})
    r.record({"id": "R5", "text": "drop", "limit": "<= 3 %", "source": "owner's email"})
    r.record({"id": "R6", "text": "drop", "limit": "<= 3 %"})
    assert [q.authority for q in r.items()] == [
        "specification",
        "change document",
        "project file",
        "published standard",
        "",
        "",
    ]


def test_source_not_current_makes_superseded(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "namehint")  # a name alone supersedes
    r = reqs("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf")
    reply = r.record(
        {"id": "R1", "text": "flow", "limit": ">= 100 gpm", "source": "specs/Pump_Spec_RevA.pdf", "status": "assumed"}
    )
    assert reply.startswith("Recorded R1: >= 100 gpm (hard, superseded).")
    assert "looks superseded (older version of specs/Pump_Spec_RevB.pdf)" in reply
    assert r.get("R1").status == "superseded"
    r.record({"id": "R1", "text": "flow", "limit": ">= 120 gpm", "source": "specs/Pump_Spec_RevB.pdf"})
    assert r.get("R1").status == "confirmed"


def test_same_as_with_another_limit_is_a_conflict():
    r = reqs()
    r.record({"id": "R3", "text": "feeder voltage drop", "limit": "<= 3 %", "source": "spec 2.3", "status": "assumed"})
    reply = r.record({"id": "R7", "text": "drop", "limit": "<= 5 %", "source": "drawing note 4", "same_as": "R3"})
    assert reply.endswith("\n- R7 and R3 disagree: <= 5 % against <= 3 %; both are conflicted until one governs")
    assert (r.get("R3").status, r.get("R7").status) == ("conflicted", "conflicted")
    assert (r.get("R3").conflicts, r.get("R7").conflicts) == (("R7",), ("R3",))
    assert r.conflict_pairs() == [("R3", "R7")]
    reply = r.record({"id": "R7", "text": "drop", "limit": "<= 3.0 %", "source": "drawing note 4", "same_as": "R3"})
    assert reply.endswith("\n- R7 agrees with R3")
    assert (r.get("R3").status, r.get("R7").status) == ("assumed", "confirmed")
    assert r.conflict_pairs() == []
    assert r.record({"id": "R8", "text": "x", "limit": "<= 1 %", "same_as": "R9"}).endswith(
        "\n- same_as R9: no such requirement; recorded: R3, R7"
    )
    seen = []
    r.on_conflict = lambda a, b: seen.append((a.id, b.id)) or "R3 governs: the specification comes first"
    reply = r.record({"id": "R7", "text": "drop", "limit": "<= 5 %", "source": "drawing note 4", "same_as": "R3"})
    assert reply.endswith("\n- R3 governs: the specification comes first")
    assert seen == [("R7", "R3")]
    assert r.conflict_pairs() == [("R3", "R7")]
    assert r.get("R7").status == "confirmed"


def test_similar_requirements_only_get_a_hint():
    r = reqs()
    r.record({"id": "R3", "text": "voltage drop on feeders", "limit": "<= 3 %"})
    reply = r.record({"id": "R7", "text": "Feeder voltage drop", "limit": "<= 5 %"})
    assert reply.endswith("\n- R7 may restate R3 with another limit; if so, record it again with same_as=R3")
    assert (r.get("R3").status, r.get("R7").status) == ("confirmed", "confirmed")
    assert r.conflict_pairs() == []
    r = reqs()
    r.record({"id": "R3", "text": "voltage drop on feeders", "limit": "<= 3 %"})
    assert "\n" not in r.record({"id": "R8", "text": "power factor at the main board", "limit": ">= 0.9"})
    assert "\n" not in r.record({"id": "R9", "text": "feeder voltage drop", "limit": "<= 3 %"})  # same limit
    assert "\n" not in r.record({"id": "R10", "text": "feeder voltage drop", "limit": "<= 30 V"})  # other kind
    r = reqs()
    r.record({"id": "R3", "text": "feeder voltage drop", "limit": "<= 2 %"})
    assert "\n" not in r.record({"id": "R4", "text": "total voltage drop", "limit": "<= 5 %"})
    assert "\n" not in r.record({"id": "R5", "text": "branch circuit voltage drop", "limit": "<= 3 %"})
    assert r.record({"id": "R6", "text": "voltage drop", "limit": "<= 4 %"}).endswith("same_as=R3")


def test_inferred_and_unknown_statuses():
    r = reqs()
    assert r.record({"id": "R1", "text": "lux", "limit": ">= 300 lx", "status": "inferred"}).startswith(
        "Recorded R1: >= 300 lx (hard, inferred)."
    )
    assert "(hard, unknown)" in r.record({"id": "R2", "text": "lux", "status": "unknown"})
    assert r.record({"id": "R3", "text": "lux", "status": "superseded"}) == (
        "error: status must be one of confirmed, inferred, assumed, conflicted, unknown"
    )


def test_closure_ignores_superseded_and_objectives(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "namehint")  # a name alone supersedes
    r = reqs("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf")
    r.record({"id": "R1", "text": "flow", "limit": ">= 100 gpm"})
    r.check_values({"id": "R1", "values": ["120 gpm"]})
    r.record({"id": "R2", "text": "cost", "limit": "<= 9000 USD", "kind": "objective"})
    r.record({"id": "R3", "text": "flow", "limit": ">= 90 gpm", "source": "specs/Pump_Spec_RevA.pdf"})
    assert r.closure() == (True, [])
    r.record({"id": "R4", "text": "clear access to the valves", "kind": "hard"})
    r.record({"id": "R5", "text": "head", "limit": ">= 40 ft", "status": "unknown"})
    r.check_values({"id": "R5", "values": ["45 ft"]})
    r.record({"id": "R6", "text": "drop", "limit": "<= 3 %"})
    r.check_values({"id": "R6", "values": ["2 %", "3.4 %"]})
    assert r.closure() == (False, ["R4 not checked", "R5 needs review (unknown)", "R6 not met (value 2: 3.4 %)"])
    r.get("R6").checked_at, r.get("R6").failing = "checker: compare", "3.4 % does not meet <= 3 %"
    assert r.closure()[1][-1] == "R6 not met (checker: compare 3.4 % does not meet <= 3 %)"
    block = r.final_block()
    assert block.startswith(
        "Not closed: R4 not checked; R5 needs review (unknown); R6 not met (checker: compare 3.4 % does not meet"
        " <= 3 %).\nRequirements:\n"
    )
    assert "\n- R4 clear access to the valves: not checked" in block
    r = reqs()
    r.record({"id": "R1", "text": "flow", "limit": ">= 100 gpm"})
    r.check_values({"id": "R1", "values": ["120 gpm"]})
    assert r.final_block().startswith("Closed: every hard requirement passes its check.\nRequirements:\n- R1 flow")


def test_requirements_without_a_limit_hold_closure_only_when_a_checker_can_close_them():
    r = reqs()
    r.record({"id": "R1", "text": "drop", "limit": "<= 3 %"})
    r.record({"id": "R2", "text": "clear access to the valves"})
    r.check_values({"id": "R1", "values": ["2 %"]})
    assert r.closure(checker=True) == (False, ["R2 not checked"])
    assert r.closure(checker=False) == (True, [])
    assert r.final_block(checker=False).splitlines()[0] == (
        "Closed: every hard requirement with a limit passes its check; not checkable here (no limit): R2."
    )
    assert r.final_block().splitlines()[0] == "Not closed: R2 not checked."


def test_authority_and_closure_follow_their_switches(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "authority,closure")
    r = reqs("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf")
    r.record({"id": "R1", "text": "pump flow", "limit": ">= 100 gpm"})
    reply = r.record({"id": "R2", "text": "pump flow", "limit": ">= 90 gpm", "source": "specs/Pump_Spec_RevA.pdf"})
    assert "(hard, confirmed)" in reply and "may restate" not in reply
    assert "restates" not in r.record({"id": "R3", "text": "flow", "limit": ">= 95 gpm", "same_as": "R1"})
    assert r.conflict_pairs() == [] and r.get("R2").status == "confirmed"
    assert r.final_block().splitlines()[0] == "Requirements:"


def test_assumptions_list_assumed_requirements():
    r = reqs()
    r.record({"id": "R1", "text": "site altitude", "limit": "<= 1000 m", "status": "assumed", "source": "typical"})
    r.record({"id": "R2", "text": "drop", "limit": "<= 3 %"})
    r.record({"id": "R3", "text": "spare ways in each panel", "status": "assumed"})
    assert r.assumptions() == "Assumptions:\n- R1 site altitude <= 1000 m (typical)\n- R3 spare ways in each panel"
    assert reqs().assumptions() == ""


def test_a_name_only_flag_is_a_hint_not_a_supersession():
    r = reqs("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf")
    reply = r.record({"id": "R1", "text": "flow", "limit": ">= 100 gpm", "source": "specs/Pump_Spec_RevA.pdf, 2.3"})
    assert reply.endswith(
        "\n- source specs/Pump_Spec_RevA.pdf: only its name says it is not current (older version of"
        " specs/Pump_Spec_RevB.pdf); confirm from its title block, a transmittal or a document listing which"
        " version governs, and record that with decide"
    )
    assert r.get("R1").status == "confirmed" and r.superseded_source(r.get("R1")) is None


def test_namehint_off_lets_the_name_supersede(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "namehint")
    r = reqs("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf")
    r.record({"id": "R1", "text": "flow", "limit": ">= 100 gpm", "source": "specs/Pump_Spec_RevA.pdf, 2.3"})
    assert r.get("R1").status == "superseded"
