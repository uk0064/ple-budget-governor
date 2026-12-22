"""Quantities with units: parsing, conversion, arithmetic and display."""

import pytest

from ple.units import UnitError, convert, format_quantity, parse_quantity, parse_unit


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [
        ("1 ft", "m", 0.3048),
        ("3'-6\"", "ft", 3.5),
        ("3 ft 6 in", "ft", 3.5),
        ("1 psi", "Pa", 6894.757),
        ("1 kip", "N", 4448.222),
        ("2 kip/in", "lb/in", 2000),
        ("100 psf", "kPa", 4.788026),
        ("1 pcf", "N/m^3", 157.0875),
        ("1 gpm", "L/s", 0.0630902),
        ("1 ton", "BTU/h", 12000),
        ("1 ton", "kW", 3.516853),
        ("1 hp", "W", 745.6999),
        ("500 kcmil", "mm^2", 253.3538),
        ("1 kWh", "BTU", 3412.142),
        ("68 °F", "°C", 20),
        ("68 degF", "C", 20),
        ("20 C", "F", 68),
        ("300 K", "°C", 26.85),
        ("1 ohm/kft", "ohm/m", 0.00328084),
        ("3 %", "", 0.03),
        ("250 ppm", "%", 0.025),
        ("$1,250.50", "USD", 1250.5),
        ("10 fc", "lux", 107.6391),
        ("1 ft w.c.", "Pa", 2989.067),
        ("1 in. w.c.", "Pa", 249.0889),
        ("1 kgal", "gal", 1000),
        ("1 W/m²", "W/m^2", 1),
        ("1 BTU/h·°F", "W/K", 0.5275279),
        ("1 lb", "N", 4.448222),
        ("1 lbm", "kg", 0.4535924),
        ("85 dB", "dB", 85),
        ("−4.5 kN·m", "kip-ft", -3.319030),
    ],
)
def test_conversions(text, unit, expected):
    assert convert(parse_quantity(text), unit) == pytest.approx(expected, rel=1e-5)


def test_unknown_unit_names_itself():
    with pytest.raises(UnitError, match="furlongs"):
        parse_quantity("3 furlongs")


def test_incompatible_conversion_names_both_units():
    with pytest.raises(UnitError) as caught:
        convert(parse_quantity("3 ft"), "psi")
    assert "ft" in str(caught.value) and "psi" in str(caught.value)


def test_arithmetic_keeps_dimensions():
    assert convert(parse_quantity("2 kip") / parse_quantity("4 ft"), "plf") == pytest.approx(500)


def test_adding_unlike_dimensions_fails():
    with pytest.raises(UnitError):
        parse_quantity("1 m") + parse_quantity("1 s")


def test_bare_number_takes_the_default_unit():
    assert convert(parse_quantity("12", "in"), "ft") == pytest.approx(1)


def test_db_does_not_convert_to_dimensionless():
    with pytest.raises(UnitError):
        convert(parse_quantity("85 dB"), "")


def test_format_quantity():
    assert format_quantity(parse_quantity("7.41600 V"), "V") == "7.416 V"


def test_numbers_alone_and_malformed_text():
    assert convert(parse_quantity(2.5), "") == 2.5
    assert convert(parse_quantity("1,250,000"), "") == 1_250_000
    with pytest.raises(UnitError):
        parse_quantity("about three feet")


@pytest.mark.parametrize("text", ["mm^-200", "mm^999", "ft^-700/s"])
def test_units_out_of_range_are_unit_errors(text):
    with pytest.raises(UnitError):
        parse_unit(text)


@pytest.mark.parametrize("text", ["1e400 m", "2 mm^-999", "3 mm^999"])
def test_quantities_out_of_range_are_unit_errors(text):
    with pytest.raises(UnitError):
        parse_quantity(text)


@pytest.mark.parametrize("text", ["18 delta_F", "18 ΔF", "18 Δ°F", "18 deltaF", "18 delta F", "18 delta °F"])
def test_temperature_differences_have_their_own_units(text):
    assert convert(parse_quantity(text), "K") == pytest.approx(10)
    assert convert(parse_quantity(text), "delta_C") == pytest.approx(10)
    assert convert(parse_quantity("10 ΔC"), "delta_F") == pytest.approx(18)
