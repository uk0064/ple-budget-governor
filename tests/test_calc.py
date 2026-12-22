"""The calc tool: safe arithmetic on quantities with units, kept as calculation records."""

import json

import pytest

from ple.calc import Calculations, evaluate
from ple.units import UnitError, convert, parse_quantity

DROP = {
    "label": "drop",
    "expression": "2 * L * I * R",
    "inputs": {"L": "250 ft", "I": "120 A", "R": "0.1236 ohm/kft"},
    "unit": "V",
}


def q(text):
    return parse_quantity(text)


def test_voltage_drop_with_units():
    result = evaluate("2 * L * I * R", {"L": q("250 ft"), "I": q("120 A"), "R": q("0.1236 ohm/kft")})
    assert convert(result, "V") == pytest.approx(7.416)


def test_sqrt_of_area_is_length():
    assert convert(evaluate("sqrt(A)", {"A": q("16 ft^2")}), "ft") == pytest.approx(4)
    with pytest.raises(UnitError):
        evaluate("sqrt(L)", {"L": q("16 ft")})


def test_trig_takes_degrees():
    assert convert(evaluate("sin(theta)", {"theta": q("30 deg")}), "") == pytest.approx(0.5)
    assert convert(evaluate("max(a, b) - min(a, b) + abs(-a)", {"a": q("2 m"), "b": q("5 m")}), "m") == pytest.approx(5)
    assert convert(evaluate("log10(x) + pi", {"x": q("100")}), "") == pytest.approx(2 + 3.141592653589793)
    with pytest.raises(UnitError):
        evaluate("exp(L)", {"L": q("2 ft")})


def test_calc_reply_and_ids():
    calcs = Calculations()
    assert calcs.run(DROP) == "K1 drop = 7.416 V  [2 * L * I * R; L = 250 ft, I = 120 A, R = 0.1236 ohm/kft]"
    assert calcs.run({"label": "ratio", "expression": "3 / 4"}) == "K2 ratio = 0.75  [3 / 4]"
    assert [c.id for c in calcs.items()] == ["K1", "K2"]
    assert calcs.items()[0].inputs == {"L": "250 ft", "I": "120 A", "R": "0.1236 ohm/kft"}


def test_unit_is_required_unless_dimensionless():
    calcs = Calculations()
    assert calcs.run({**DROP, "unit": ""}) == "error: give the unit for the result"
    assert calcs.run({**DROP, "unit": "ft"}).startswith("error: cannot convert")
    assert calcs.items() == []


def test_inputs_in_other_shapes():
    calcs = Calculations()
    as_json = {**DROP, "inputs": json.dumps(DROP["inputs"])}
    as_list = {**DROP, "inputs": ["L = 250 ft", "I: 120 A", "R = 0.1236 ohm/kft"]}
    assert calcs.run(as_json).startswith("K1 drop = 7.416 V")
    assert calcs.run(as_list).startswith("K2 drop = 7.416 V")
    assert calcs.run({"label": "n", "expression": "x * 2", "inputs": {"x": 250}}) == "K3 n = 500  [x * 2; x = 250]"


def test_compare_uses_the_issued_precision():
    calcs = Calculations()
    calcs.run({**DROP, "where": "out/r.json#drop_v"})
    calc = calcs.items()[0]
    assert calcs.compare(calc, "7.42") is None
    assert calcs.compare(calc, "7.4") is None
    assert calcs.compare(calc, "7416 mV") is None
    assert calcs.compare(calc, "7.5") == "K1 drop = 7.416 V but out/r.json#drop_v shows 7.5"
    assert calcs.compare(calc, "7.41") == "K1 drop = 7.416 V but out/r.json#drop_v shows 7.41"
    assert calcs.compare(calc, "7416", "Drop (mV)") is None
    assert calcs.compare(calc, "n/a") == "K1 drop = 7.416 V but out/r.json#drop_v shows n/a"


@pytest.mark.parametrize(
    "expression",
    ["__import__('os')", "L.real", "[1]*9", "2 ** 99", "L ** I", "L + I", "Q * 2", "L if I else R", "x" * 600, "1 / 0"],
)
def test_calc_rejects_unsafe_or_malformed_input(expression):
    reply = Calculations().run({**DROP, "expression": expression})
    assert reply.startswith("error: ")


def test_calc_rejects_bad_arguments():
    calcs = Calculations()
    assert calcs.run({"expression": "1"}) == "error: label is required"
    assert calcs.run({"label": "x"}) == "error: expression is required"
    assert calcs.run({**DROP, "inputs": {"L": "250 furlongs"}}).startswith("error: input L: ")
    assert calcs.run({**DROP, "inputs": {"__class__": "1"}}).startswith("error: input names")
    assert calcs.run({**DROP, "inputs": "not json"}).startswith("error: inputs")


HEAT = {"label": "q", "expression": "m * cp * dT", "unit": "BTU/h"}


def test_a_temperature_on_the_f_scale_is_not_a_rise():
    calcs = Calculations()
    reply = calcs.run({**HEAT, "inputs": ["m = 1000 lbm/h", "cp = 1 BTU/lbm-F", "dT = 10 F"]})
    assert reply.startswith("error: ") and "delta_F" in reply
    reply = calcs.run({**HEAT, "inputs": ["m = 1000 lbm/h", "cp = 1 BTU/lbm-F", "dT = 10 delta_F"]})
    assert reply.startswith("K1 q = 10000 BTU/h")


def test_temperatures_subtract_to_a_difference_and_add_a_rise():
    calcs = Calculations()
    reply = calcs.run({"label": "dT", "expression": "Ts - Tr", "inputs": ["Ts = 55 F", "Tr = 45 F"], "unit": "F"})
    assert reply == "K1 dT = 10 delta_F  [Ts - Tr; Ts = 55 F, Tr = 45 F]"
    reply = calcs.run({"label": "T", "expression": "Tr + r", "inputs": ["Tr = 45 F", "r = 10 delta_F"], "unit": "F"})
    assert reply == "K2 T = 55 F  [Tr + r; Tr = 45 F, r = 10 delta_F]"
    assert calcs.run(
        {"label": "x", "expression": "Ts + Tr", "inputs": ["Ts = 55 F", "Tr = 45 F"], "unit": "F"}
    ).startswith("error: ")
    assert calcs.run(
        {"label": "x", "expression": "Tr - Ts * 1", "inputs": ["Ts = 5 C", "Tr = 4 C"], "unit": "C"}
    ).startswith("error: ")


def test_a_difference_compares_with_the_shown_number():
    calcs = Calculations()
    calcs.run(
        {
            "label": "dT",
            "expression": "Ts - Tr",
            "inputs": ["Ts = 55 F", "Tr = 45 F"],
            "unit": "F",
            "where": "r.json#dt",
        }
    )
    dt = calcs.items()[0]
    assert calcs.compare(dt, "10", "dT (F)") is None
    assert calcs.compare(dt, "10 F") is None
    assert calcs.compare(dt, "5.56", "dT (C)") is None
    assert calcs.compare(dt, "-449.67") is not None


def test_out_of_range_numbers_are_errors_not_exceptions():
    calcs = Calculations()
    assert calcs.run({"label": "x", "expression": "L", "inputs": ["L = 3 mm^-200"], "unit": "m"}).startswith("error: ")
    calcs.run({**DROP, "where": "r.json#v"})
    assert calcs.compare(calcs.items()[0], "1e400") is not None


def _two_calcs() -> Calculations:
    calcs = Calculations()
    calcs.run(
        {
            "label": "Feeder | drop",
            "expression": "2 * I * L * R / V * 100",
            "inputs": {"I": "25 A", "L": "300 ft", "R": "0.0012 ohm/ft", "V": "240 V"},
            "unit": "",
            "source": "Basis of design 4.2",
        }
    )
    calcs.run({"label": "Slab area", "expression": "a * b", "inputs": {"a": "30 ft", "b": "40 ft"}, "unit": "ft2"})
    return calcs


def test_calc_sheet_markdown():
    sheet = _two_calcs().sheet()
    assert sheet.splitlines()[:4] == [
        "| ID | Calculation | Formula | Inputs | Reference | Result |",
        "|---|---|---|---|---|---|",
        (
            "| K1 | Feeder \\| drop | 2 * I * L * R / V * 100 | I = 25 A, L = 300 ft, R = 0.0012 ohm/ft, V = 240 V"
            " | Basis of design 4.2 | 7.5 |"
        ),
        "| K2 | Slab area | a * b | a = 30 ft, b = 40 ft |  | 1200 ft2 |",
    ]


def test_calc_sheet_csv_and_selection():
    calcs = _two_calcs()
    rows = calcs.sheet(ids=["k2"], fmt="csv").splitlines()
    assert rows == [
        "id,calculation,formula,inputs,reference,result",
        'K2,Slab area,a * b,"a = 30 ft, b = 40 ft",,1200 ft2',
    ]
    assert calcs.sheet(ids=["K9"]) == ""


def test_key_results_keep_the_recorded_value():
    calcs = Calculations()
    reply = calcs.run({**DROP, "where": "out/r.json#drop_v"})
    calcs.run({"label": "spare", "expression": "1 + 1"})  # bound to no deliverable: left out
    shown = reply.split(" = ", 1)[1].split("  [", 1)[0]
    assert calcs.key_results() == f"Key results:\n- K1 drop = {shown} (out/r.json#drop_v)"
    assert Calculations().key_results() == ""
    many = Calculations()
    for n in range(14):
        many.run({**DROP, "where": f"out/r{n}.json#drop_v"})
    assert many.key_results(most=12).splitlines()[-1] == "- and 2 more"


def test_key_results_show_the_latest_value_for_each_place():
    calcs = Calculations()
    calcs.run({**DROP, "where": "out/r.json#drop_v"})
    reply = calcs.run({**DROP, "inputs": {**DROP["inputs"], "L": "40 m"}, "where": "out/r.json#drop_v"})
    shown = reply.split(" = ", 1)[1].split("  [", 1)[0]
    assert calcs.key_results() == f"Key results:\n- K2 drop = {shown} (out/r.json#drop_v)"
