"""Sanity bounds on the values a deliverable's tables hold."""

from ple.bounds import out_of_bounds
from ple.readback import Content, Table


def csv(header, *rows, name=""):
    return Content(tables=(Table(name, (tuple(header), *(tuple(str(c) for c in r) for r in rows))),))


def test_bounds_flag_a_unit_slip():
    found = out_of_bounds("out/feeders.csv", csv(["feeder", "voltage_drop_pct"], ["F-1", "2.1"], ["F-2", "31.5"]))
    assert found == [
        (
            "out/feeders.csv: column `voltage_drop_pct` row 3 value 31.5 % is outside the usual range 0 to 10 % for"
            " voltage drop; check its units"
        )
    ]


def test_bounds_convert_units():
    assert out_of_bounds("w.csv", csv(["zone", "Basic wind speed (m/s)"], ["A", "50"])) == []
    bad = out_of_bounds("w.csv", csv(["zone", "Basic wind speed (m/s)"], ["A", "500"]))
    assert len(bad) == 1 and "value 500 m/s is outside the usual range 70 to 250 mph for basic wind speed" in bad[0]


def test_bounds_need_a_known_quantity():
    content = csv(
        ["notes_pct", "voltage_drop", "vd_pct", "Supply voltage (V)", "label"],
        ["300", "31.5", "3.2", "480", "AHU-1"],
    )
    assert out_of_bounds("x.csv", content) == []


def test_bounds_for_a_unitless_quantity():
    found = out_of_bounds(
        "m.csv", csv(["motor", "power_factor", "efficiency"], ["M-1", "0.92", "95"], ["M-2", "92", "0.9"])
    )
    assert len(found) == 1 and "column `power_factor` row 3 value 92 is outside the usual range 0 to 1" in found[0]


def test_bounds_name_the_sheet_and_skip_text_cells():
    content = csv(["zone", "settlement_in"], ["Z1", "n/a"], ["Z2", "36"], name="Settlement")
    assert out_of_bounds("s.xlsx", content) == [
        (
            "s.xlsx: sheet Settlement column `settlement_in` row 3 value 36 in is outside the usual range -12 to 24"
            " in for settlement; check its units"
        )
    ]


def test_bounds_cap_lines_per_file():
    rows = [[f"F-{n}", "40"] for n in range(20)]
    found = out_of_bounds("f.csv", csv(["feeder", "vd_pct"], *rows))
    assert len(found) == 5 and found[-1].endswith("(15 more such values in this file)")


def test_fault_and_starting_currents_are_not_held_to_the_load_current_range():
    from ple.readback import content_of

    csv = (
        b"Fault current (kA),Available fault current (A),Inrush current (A),Short circuit current (A),"
        b"Locked rotor current (A),Load current (A)\n65,22000,7200,30000,9000,22000\n"
    )
    found = out_of_bounds("out/sc.csv", content_of("csv", csv))
    assert len(found) == 1 and "`Load current (A)`" in found[0]


def test_check_value_reads_the_label_and_unit():
    from ple.bounds import check_value

    assert check_value("load current", 9000, "A") == "outside the usual range 0 to 6000 A for current"
    assert check_value("load current", 9, "kA") == "outside the usual range 0 to 6000 A for current"
    assert check_value("available fault current", 22000, "A") is None
    assert check_value("load current", 90, "A") is None
    assert check_value("pump head", 9000, "ft") is None
