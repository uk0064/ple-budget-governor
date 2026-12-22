"""Values that two deliverables state differently."""

from ple import crossfile
from ple.readback import content_of


def contents(**files: bytes) -> dict:
    """Contents by path; a keyword `summary_json` is the file `out/summary.json`."""
    found = {}
    for key, data in files.items():
        stem, ext = key.rsplit("_", 1)
        found[f"out/{stem}.{ext}"] = content_of(ext, data)
    return found


def test_same_value_in_two_files_is_quiet():
    found = contents(summary_json=b'{"total_load_kw": 120}', loads_csv=b"Total load (kW),feeders\n120,4\n")
    assert crossfile.disagreements(found) == []


def test_different_values_are_reported():
    found = contents(summary_json=b'{"total_load_kw": 120}', loads_csv=b"Total load (kW),feeders\n118,4\n")
    assert crossfile.disagreements(found) == [
        "out/loads.csv `Total load (kW)` = 118 but out/summary.json `total_load_kw` = 120; one of them is stale"
    ]


def test_rounding_to_shown_precision_is_not_a_disagreement():
    quiet = contents(summary_json=b'{"result": {"voltage_drop_pct": 2.84}}', table_csv=b"Voltage drop (%)\n2.8\n")
    assert crossfile.disagreements(quiet) == []
    loud = contents(summary_json=b'{"result": {"voltage_drop_pct": 2.84}}', table_csv=b"Voltage drop (%)\n2.9\n")
    assert len(crossfile.disagreements(loud)) == 1


def test_values_in_other_units_are_converted():
    quiet = contents(a_json=b'{"run_length_ft": 100}', b_csv=b"Run length (m)\n30.48\n")
    assert crossfile.disagreements(quiet) == []
    loud = contents(a_json=b'{"run_length_ft": 100}', b_csv=b"Run length (m)\n30.0\n")
    assert len(crossfile.disagreements(loud)) == 1


def test_one_file_is_never_compared_with_itself():
    found = contents(a_json=b'{"x": {"peak_flow_gpm": 120}, "y": {"peak_flow_gpm": 90}}')
    assert crossfile.disagreements(found) == []


def test_generic_names_and_many_row_tables_are_not_compared():
    found = contents(a_json=b'{"total": 3, "count": 7}', b_csv=b"total,count\n5,9\n", c_csv=b"peak_kw\n10\n12\n")
    found.update(contents(d_json=b'{"peak_kw": 99}'))
    assert crossfile.disagreements(found) == []


def test_at_most_five_lines():
    a = b"{" + b", ".join(b'"pump_%d_flow_gpm": %d' % (n, n) for n in range(9)) + b"}"
    b = b"{" + b", ".join(b'"pump_%d_flow_gpm": %d' % (n, n + 50) for n in range(9)) + b"}"
    assert len(crossfile.disagreements(contents(a_json=a, b_json=b))) == crossfile.MAX_LINES == 5


def test_names_of_different_objects_are_not_matched():
    cases = [
        contents(a_json=b'{"feeder": {"length_m": 30}}', b_json=b'{"branch": {"length_m": 12}}'),
        contents(vd_json=b'{"limit_pct": 3, "actual_pct": 2.1}', fill_json=b'{"limit_pct": 40, "actual_pct": 31}'),
        contents(a_json=b'{"clearance": {"required_in": 36}}', b_json=b'{"egress": {"required_in": 44}}'),
        contents(a_csv=b"Span (ft)\n20\n", b_json=b'{"beam": {"span_ft": 24}}'),
    ]
    assert [crossfile.disagreements(c) for c in cases] == [[], [], [], []]
    same = contents(a_json=b'{"feeder": {"length_m": 30}}', b_json=b'{"feeder_length_m": 31}')
    assert crossfile.disagreements(same) == [
        "out/a.json `length_m` = 30 but out/b.json `feeder_length_m` = 31; one of them is stale"
    ]
