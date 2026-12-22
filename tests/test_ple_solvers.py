"""The solver package uploaded to the task container: 3D routing."""

import itertools
import json
import time

import pytest

from toolbelt.ple_solvers import common, sizing
from toolbelt.ple_solvers import routing as route


@pytest.fixture(autouse=True)
def log(tmp_path, monkeypatch):
    path = tmp_path / "solvers.jsonl"
    monkeypatch.setattr(common, "LOG", str(path))
    return path


def test_route_straight_and_around(log):
    straight = route.route((0, 0, 0), (10, 0, 0), [], step=1)
    assert straight["found"] and straight["path"] == [(0, 0, 0), (10, 0, 0)]
    assert straight["length"] == 10 and straight["bends"] == 0

    wall = {"beam B-2": (4, -3, -1, 6, 3, 1)}
    around = route.route((0, 0, 0), (10, 0, 0), wall, step=1)
    assert around["found"] and around["length"] == pytest.approx(12) and around["bends"] == 2
    assert around["path"][1][2] in (1, -1)

    kept = route.route((0, 0, 0), (10, 0, 0), wall, step=1, clearance=0.5)
    assert kept["found"] and kept["length"] == pytest.approx(14)
    assert json.loads(log.read_text().splitlines()[-1])["solver"] == "route"


def test_route_steps_divide_the_span():
    result = route.route((0, 0, 0), (10.5, 0, 3), [], step=1)
    assert result["found"] and result["path"][-1] == (10.5, 0, 3)
    assert result["length"] == pytest.approx(13.5)


def test_bends_cost_and_limit():
    corner = route.route((0, 0, 0), (5, 5, 0), [], step=1)
    assert corner["found"] and corner["bends"] == 1 and corner["length"] == 10
    none = route.route((0, 0, 0), (5, 5, 0), [], step=1, max_bends=0)
    assert not none["found"] and none["reason"] == "no path"

    low = route.route((0, 0, 0), (10, 0, 0), {"duct": (4, -1, -1, 6, 1, 1)}, step=1, rise_cost=10)
    assert low["found"] and all(p[2] == 0 for p in low["path"])


def test_second_route_keeps_its_separation():
    first = [(0, 0, 0), (10, 0, 0)]
    result = route.route((5, -5, 0), (5, 5, 0), [], step=1, keep_away=[first], separation=1)
    assert result["found"]
    assert result["path"] in (
        [(5, -5, 0), (5, -5, 1), (5, 5, 1), (5, 5, 0)],
        [(5, -5, 0), (5, -5, -1), (5, 5, -1), (5, 5, 0)],
    )
    close = route.route((4, 0.5, 0), (4, 5, 0), [], step=1, keep_away=[first], separation=1)
    assert not close["found"] and close["reason"] == "start is within the separation of an earlier route"


def test_ends_inside_an_obstacle_clearance():
    unit = {"AHU-1": (0, 0, 0, 2, 2, 2)}
    result = route.route((2, 1, 1), (8, 1, 1), unit, step=1, clearance=1)
    assert result["found"]
    assert result["notes"] == ["start is within the clearance of AHU-1; only its body is avoided"]


def test_route_gives_up_in_time():
    shell = {
        "floor": (90, 90, 5, 110, 110, 6),
        "roof": (90, 90, 14, 110, 110, 15),
        "west": (90, 90, 5, 91, 110, 15),
        "east": (109, 90, 5, 110, 110, 15),
        "south": (90, 90, 5, 110, 91, 15),
        "north": (90, 109, 5, 110, 110, 15),
    }
    began = time.monotonic()
    result = route.route((0, 0, 0), (100, 100, 10), shell, step=1, bounds=(0, 0, 0, 200, 200, 20), max_seconds=1)
    assert time.monotonic() - began < 3
    assert not result["found"] and result["reason"] == "time limit"
    assert result["nearest"] is not None


def test_route_many_retries_once():
    walls = {"north wall": (3, 1, -1, 7, 8, 1), "south wall": (3, -8, -1, 7, -1, 1)}
    requests = [
        {"name": "A", "start": (0, 0, 0), "goal": (10, 0, 0)},
        {"name": "B", "start": (4, 0, 0), "goal": (6, 0, 0)},
    ]
    result = route.route_many(requests, walls, step=1, separation=0.5, bounds=(-1, -10, 0, 11, 10, 0))
    assert result["order"] == ["B", "A"] and result["retried"] and result["failed"] == []
    assert result["routes"]["B"]["path"] == [(4, 0, 0), (6, 0, 0)]
    assert result["routes"]["A"]["found"]


AMPS = [["Size", "Amps"], ["14", "15"], ["12", "20"], ["10", "30"], ["8", "40"], ["6", "55"], ["4", "70"], ["2", "95"]]
OHMS = [["Size", "Ohm/kft"], ["14", "3.1"], ["12", "2.0"], ["10", "1.2"], ["8", "0.78"], ["6", "0.49"], ["4", "0.31"]]
CONDUITS = [["Trade size", "Area"], ["1/2", "0.30"], ["3/4", "0.53"], ["1", "0.86"], ["1-1/4", "1.50"]]


def feeder(amps, length, **kw):
    return sizing.size_conductor(amps, length, 240, AMPS, OHMS, length_per=1000, **kw)


def test_size_names_the_governing_criterion():
    short = feeder(25, 50)
    assert short["size"] == "10" and short["governs"] == "ampacity" and short["vd_pct"] == pytest.approx(1.25)
    long = feeder(25, 300)
    assert long["size"] == "4" and long["governs"] == "voltage drop" and long["by_ampacity"] == "10"
    both = feeder(50, 120)
    assert both["size"] == "6" and both["governs"] == "both"


def test_continuous_load_uses_125_percent():
    result = feeder(25, 50, continuous=True)
    assert result["required_amps"] == pytest.approx(31.25) and result["size"] == "8"
    derated = feeder(28, 50, factors=(0.8,))
    assert derated["size"] == "8" and derated["ampacity"] == pytest.approx(32)


def test_size_beyond_the_table_says_so():
    result = feeder(150, 50)
    assert not result["found"] and result["size"] is None
    assert result["detail"].startswith("no listed size carries 150 A")
    no_ohms = feeder(80, 50)
    assert no_ohms["size"] is None and "2 has no resistance in the table" in no_ohms["detail"]


def test_conduit_fill_by_count():
    assert sizing.conduit_size([0.15], CONDUITS)["size"] == "1/2"
    two = sizing.conduit_size([0.05, 0.05], CONDUITS)
    assert two["size"] == "3/4" and two["limit_pct"] == 31
    assert sizing.conduit_size([0.1] * 4, CONDUITS)["size"] == "1-1/4"
    full = sizing.conduit_size([0.1] * 10, CONDUITS)
    assert not full["found"] and full["detail"] == "no listed conduit holds 1 at 40 % fill"


def test_selftest_is_clean(log):
    from toolbelt import ple_solvers

    assert ple_solvers.selftest() == []
    assert not log.exists()


def _runs_along(path, a, b) -> bool:
    """Whether some segment of `path` overlaps the segment ab for more than a point."""
    for p, q in itertools.pairwise(path):
        axis = [i for i in range(3) if abs(p[i] - q[i]) > 1e-9]
        line = [i for i in range(3) if abs(a[i] - b[i]) > 1e-9]
        if axis == line and all(abs(p[i] - a[i]) < 1e-9 for i in range(3) if i not in axis):
            i = axis[0]
            lo, hi = max(min(p[i], q[i]), min(a[i], b[i])), min(max(p[i], q[i]), max(a[i], b[i]))
            if hi - lo > 1e-9:
                return True
    return False


def test_routes_never_share_a_line_without_a_separation():
    first = [(0, 0, 0), (10, 0, 0)]
    along = route.route((-5, 0, 0), (15, 0, 0), [], step=1, keep_away=[first])
    assert along["found"] and not _runs_along(along["path"], *first)
    across = route.route((5, -5, 0), (5, 5, 0), [], step=1, keep_away=[first])
    assert across["found"] and all(p[2] != 0 for p in across["path"][1:-1])
    shared = route.route((0, 0, 0), (0, 5, 0), [], step=1, keep_away=[first])
    assert shared["found"]  # a service may leave from a point an earlier route also uses


def _on_tree(point, segments) -> bool:
    for p, q in segments:
        if all(min(p[i], q[i]) - 1e-9 <= point[i] <= max(p[i], q[i]) + 1e-9 for i in range(3)):
            return True
    return False


def test_steiner_connects_every_terminal_shorter_than_pairs():
    terminals = [(0, 0, 0), (10, 0, 0), (5, 5, 0), (5, -4, 0)]
    tree = route.steiner(terminals, step=1)
    assert tree["found"] and tree["failed"] == []
    assert all(_on_tree(t, tree["segments"]) for t in terminals)
    star = sum(route.route(terminals[0], t, step=1, _quiet=True)["length"] for t in terminals[1:])
    assert tree["length"] == 19 < star
    blocked = route.steiner([(0, 0, 0), (10, 0, 0)], {"wall": (4, -1, -1, 6, 1, 1)}, step=1)
    assert blocked["found"] and blocked["length"] == 12  # up onto the face and back down


def test_cooling_and_fire_calcs():
    from toolbelt.ple_solvers import fire, hvac

    assert hvac.sensible_load_btuh(1000, 20) == pytest.approx(21_600)
    assert hvac.airflow_cfm(21_600, 20) == pytest.approx(1000)
    assert hvac.chilled_water_gpm(120_000, 10) == 24
    assert round(hvac.sensible_load_kw(1.0, 10), 2) == 12.07
    assert round(hvac.chilled_water_lps(41.86, 5), 3) == 2.0
    assert fire.sprinkler_flow(5.6, 16) == pytest.approx(22.4)
    assert fire.sprinkler_pressure(5.6, 22.4) == pytest.approx(16)
    loss = fire.hazen_williams_psi(100, 120, 2.067, 100)
    assert loss == pytest.approx(4.52 * 100**1.85 / (120**1.85 * 2.067**4.87) * 100)
    assert fire.hazen_williams_bar(400, 120, 52.5, 1) == pytest.approx(6.05e5 * 400**1.85 / (120**1.85 * 52.5**4.87))


def test_conductor_data_is_computed():
    from toolbelt.ple_solvers import conductors

    assert conductors.area_mm2("4") == pytest.approx(21.15, rel=1e-3)
    assert conductors.area_mm2("4/0") == pytest.approx(107.2, rel=1e-3)
    assert conductors.area_mm2("250 kcmil") == pytest.approx(126.7, rel=1e-3)
    assert conductors.area_mm2("95 mm2") == 95
    assert conductors.kcmil("4/0") == pytest.approx(211.6, rel=1e-3)
    per_kft = conductors.dc_resistance("4", per="kft", temp_c=75, stranding=1.02)
    assert per_kft == pytest.approx(0.308, rel=0.01)
    rows = conductors.resistance_rows(["4", "2"], per="kft")
    assert [r[0] for r in rows] == ["4", "2"] and float(rows[1][1]) < float(rows[0][1])
    assert sizing.size_conductor(80, 10, 240, [["4", "70"], ["2", "95"]], rows, length_per=1000)["size"] == "2"
