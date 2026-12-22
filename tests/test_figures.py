import itertools
import json
import re

import pytest

import eval.report
from eval.figures import before_after_svg, breakdown_svg, budget_svg, main, repeat_svg
from tests.test_report import SENT, SPLITS, dev_set, run_of, tasks_dir

SPLITS_GRADED = {"held_out": [], "disciplines": {"pump-schedule": "m", "feeder-table": "e", "duct-sizing": "m"}}


def marks(svg, kind):
    return [float(x) for x in re.findall(rf'<circle class="{kind}" cx="([\d.]+)"', svg)]


def headings(svg):
    return re.findall(r'<text class="group"[^>]*>([^<]+)</text>', svg)


def height(svg):
    return int(re.search(r'<svg [^>]*height="(\d+)"', svg).group(1))


def test_a_task_measured_in_both_runs_gets_a_row_and_the_others_none():
    svg = before_after_svg({"alpha": 0.0, "beta": 0.4, "gamma": 0.2}, {"alpha": 0.3, "beta": 0.2, "delta": 0.9})
    assert svg.count('class="row"') == 2
    assert ">alpha<" in svg and ">beta<" in svg
    assert ">gamma<" not in svg and ">delta<" not in svg


def test_marks_are_placed_from_the_scores():
    svg = before_after_svg({"alpha": 0.0, "beta": 0.4}, {"alpha": 0.4, "beta": 0.8})
    (zero, low), (also_low, high) = marks(svg, "before"), marks(svg, "after")
    assert low == also_low  # one score, one place on the axis, whichever run it is from
    assert high - low == low - zero > 0  # equal steps in score are equal steps along the axis


def test_group_headings_give_the_task_count_and_the_mean_change():
    svg = before_after_svg({"a": 0.0, "b": 0.0, "c": 0.5}, {"a": 0.2, "b": 0.4, "c": 0.4})
    assert "2 tasks" in svg and "+0.300" in svg
    assert "1 task" in svg and "−0.100" in svg


def test_a_group_with_no_task_is_left_out():
    svg = before_after_svg({"a": 0.0}, {"a": 0.2})
    assert svg.count('class="group"') == 1


def test_many_tasks_make_the_figure_taller_rather_than_the_rows_too_thin_to_read():
    few = before_after_svg({"a": 0.0}, {"a": 0.2})
    tasks = {f"task-{n:02d}": n / 100 for n in range(40)}
    many = before_after_svg(tasks, {t: s + 0.1 for t, s in tasks.items()})
    tops = sorted(float(y) for y in re.findall(r'<circle class="after" cx="[\d.]+" cy="([\d.]+)"', many))
    assert min(b - a for a, b in itertools.pairwise(tops)) >= 30
    assert height(many) > height(few) == 900
    assert max(tops) < height(many) - 80  # the axis labels still fit below the last row


def test_text_in_the_figure_is_escaped():
    svg = before_after_svg({"a&b": 0.0}, {"a&b": 0.2}, title="Before <and> after")
    assert "a&amp;b" in svg and "Before &lt;and&gt; after" in svg


def test_the_before_and_after_figure_can_be_grouped_another_way():
    before = {"pump-schedule": 0.0, "feeder-table": 0.2, "duct-sizing": 0.0, "slab-check": 0.5}
    after = {"pump-schedule": 0.3, "feeder-table": 0.1, "duct-sizing": 0.0}
    groups = [
        ("Graded by checks", ["pump-schedule", "feeder-table", "slab-check"]),
        ("Graded by a rubric", ["duct-sizing"]),
        ("Graded by hand", ["slab-check"]),
    ]
    svg = before_after_svg(before, after, groups=groups, names=("plain", "harness"))
    assert headings(svg) == [
        "Graded by checks: 2 tasks, harness +0.100 on average",
        "Graded by a rubric: 1 task, harness +0.000 on average",
    ]
    assert svg.count('class="row"') == 3 and ">slab-check<" not in svg  # only one arm measured it
    assert svg.index(">pump-schedule<") < svg.index(">feeder-table<") < svg.index(">duct-sizing<")


# --- the breakdown figure ---


def segments(svg):
    """Each bar's segments as (label, x, width), bar by bar."""
    bars = re.findall(r'<g class="bar">(.*?)</g>', svg, flags=re.DOTALL)
    found = re.compile(r'<rect class="segment" data-label="([^"]+)" x="([\d.]+)" y="[\d.]+" width="([\d.]+)"')
    return [[(name, float(x), float(w)) for name, x, w in found.findall(bar)] for bar in bars]


def test_each_bar_has_a_segment_for_every_label_it_counts():
    svg = breakdown_svg([("first", {"scored": 2, "no deliverable": 6}), ("second", {"scored": 8, "no deliverable": 0})])
    first, second = segments(svg)
    assert [name for name, _, _ in first] == ["scored", "no deliverable"]
    assert [name for name, _, _ in second] == ["scored"]  # a count of zero draws nothing


def test_segments_share_one_scale_and_follow_each_other():
    svg = breakdown_svg([("first", {"scored": 2, "no deliverable": 6}), ("second", {"scored": 4})])
    (scored, none), (other,) = segments(svg)
    assert none[2] > scored[2] > 0
    assert other[2] > scored[2]  # four trials are wider than two, whichever bar they are in
    assert other[1] == scored[1]  # every bar starts at the same place
    assert none[1] > scored[1] + scored[2]  # the next segment starts after the one before it, with a gap


def test_a_bar_gives_its_counts_and_its_total():
    svg = breakdown_svg([("first", {"scored": 12, "no deliverable": 9})])
    assert ">12<" in svg and ">9<" in svg
    assert ">21 trials<" in svg


def test_the_legend_names_only_the_labels_that_appear():
    svg = breakdown_svg([("first", {"scored": 2, "no deliverable": 6, "not measured": 0})])
    legend = re.findall(r'<text class="legend"[^>]*>([^<]+)</text>', svg)
    assert legend == ["scored", "no deliverable"]


def test_labels_keep_the_order_they_are_given_in():
    order = ("no deliverable", "scored")
    svg = breakdown_svg([("first", {"scored": 2, "no deliverable": 6})], labels=order)
    assert [name for name, _, _ in segments(svg)[0]] == ["no deliverable", "scored"]


def test_text_in_the_breakdown_is_escaped():
    svg = breakdown_svg([("a&b", {"scored": 1})], title="One <or> two")
    assert "a&amp;b" in svg and "One &lt;or&gt; two" in svg


def test_a_heading_sets_a_group_of_bars_apart():
    bars = [("plain", {"no deliverable": 2}), ("harness", {"scored": 2}), ("plain", {"scored": 3})]
    svg = breakdown_svg(bars, headings={0: "Graded by checks: 2 tasks", 2: "Graded by <a> rubric: 3 tasks"})
    assert headings(svg) == ["Graded by checks: 2 tasks", "Graded by &lt;a&gt; rubric: 3 tasks"]
    assert len(segments(svg)) == 3
    assert height(svg) > height(breakdown_svg(bars))  # a heading takes room of its own
    tops = [float(y) for y in re.findall(r'<rect class="segment" [^>]*? y="([\d.]+)"', svg)]
    assert tops[2] - tops[1] > tops[1] - tops[0]  # and that room is above its first bar


def test_the_breakdown_command_draws_a_bar_per_arm_over_the_tasks_they_share(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS)
    tasks = tasks_dir(
        tmp_path / "tasks",
        {"pump-schedule": "Save the schedule as `output/schedule.csv`.", "feeder-table": "Save it as `feeders.xlsx`."},
    )
    plain = run_of(
        tmp_path / "plain",
        [("pump-schedule", 0.0, [SENT], ["work/make.py"]), ("feeder-table", 0.3, [SENT], ["work/feeders.xlsx"])],
    )
    first = run_of(tmp_path / "h1", [("pump-schedule", 0.4, [SENT], ["work/output/schedule.csv"])])
    out = tmp_path / "figures" / "breakdown.svg"
    arms = ["--bar", "plain", str(plain), "--bar", "harness", str(first)]
    main(["breakdown", "--tasks-dir", str(tasks), *arms, "--shared", "--title", "What became of it", "--out", str(out)])
    svg = out.read_text()
    assert [[name for name, _, _ in bar] for bar in segments(svg)] == [["no deliverable"], ["scored"]]
    assert svg.count(">1 trial<") == 2 and "What became of it" in svg


def test_the_breakdown_command_goes_by_the_file_the_grader_reads(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS)
    tasks = tasks_dir(
        tmp_path / "tasks", {"pump-schedule": "Write `output/build.py`; it must produce `output/plan.json`."}
    )
    listed = dev_set(tmp_path / "dev_set.yaml", [("pump-schedule", "checks", ["/work/output/build.py"])])
    run = run_of(tmp_path / "h1", [("pump-schedule", 0.0, [SENT], ["work/output/build.py"])])
    out = tmp_path / "breakdown.svg"
    main(["breakdown", "--tasks-dir", str(tasks), "--bar", "harness", str(run), "--out", str(out)])
    assert [[name for name, _, _ in bar] for bar in segments(out.read_text())] == [["no deliverable"]]
    main(
        [
            "breakdown",
            "--tasks-dir",
            str(tasks),
            "--dev-set",
            str(listed),
            "--bar",
            "harness",
            str(run),
            "--out",
            str(out),
        ]
    )
    assert [[name for name, _, _ in bar] for bar in segments(out.read_text())] == [["delivered and scored zero"]]


GRADED = [
    ("pump-schedule", "checks", ["/work/output/pack.zip"]),
    ("feeder-table", "rubric", ["/work/"]),
    ("duct-sizing", "checks-judge", ["/work/output/ducts.zip"]),
]


def graded_arms(tmp_path):
    """A plain arm and a harness arm over three tasks, and the dev-set file that says how each is graded."""
    plain = [
        ("pump-schedule", 0.0, [SENT], []),
        ("feeder-table", 0.3, [SENT], ["work/feeders.xlsx"]),
        ("duct-sizing", 0.0, [SENT], []),
    ]
    ours = [
        ("pump-schedule", 0.4, [SENT], ["work/output/pack.zip"]),
        ("feeder-table", 0.3, [SENT], ["work/feeders.xlsx"]),
        ("duct-sizing", 0.0, [SENT], ["work/output/ducts.zip"]),
    ]
    listed = dev_set(tmp_path / "dev_set.yaml", GRADED)
    return run_of(tmp_path / "plain", plain), run_of(tmp_path / "ours", ours), listed


def test_the_breakdown_command_can_split_each_arm_by_how_its_tasks_are_graded(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    plain, ours, listed = graded_arms(tmp_path)
    out = tmp_path / "breakdown.svg"
    arms = ["--bar", "plain", str(plain), "--bar", "harness", str(ours)]
    main(["breakdown", "--dev-set", str(listed), "--by-grading", *arms, "--out", str(out)])
    svg = out.read_text()
    assert headings(svg) == ["Graded by checks: 2 tasks", "Graded by a rubric: 1 task"]
    assert [[name for name, _, _ in bar] for bar in segments(svg)] == [
        ["no deliverable"],
        ["scored", "delivered and scored zero"],
        ["scored"],
        ["scored"],
    ]


def test_a_task_the_dev_set_does_not_list_gets_a_group_of_its_own(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    plain, _, _ = graded_arms(tmp_path)
    listed = dev_set(tmp_path / "short.yaml", GRADED[:1])
    out = tmp_path / "breakdown.svg"
    main(["breakdown", "--dev-set", str(listed), "--by-grading", "--bar", "plain", str(plain), "--out", str(out)])
    assert headings(out.read_text()) == ["Graded by checks: 1 task", "Grading not known: 2 tasks"]


def test_the_before_and_after_command_groups_by_grading_with_the_dev_set(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    plain, ours, listed = graded_arms(tmp_path)
    out = tmp_path / "cover.svg"
    arms = ["--before", str(plain), "--after", str(ours), "--names", "plain", "harness"]
    main(["before-after", "--dev-set", str(listed), *arms, "--out", str(out)])
    assert headings(out.read_text()) == [
        "Graded by checks: 2 tasks, harness +0.200 on average",
        "Graded by a rubric: 1 task, harness +0.000 on average",
    ]


def test_the_before_and_after_command_still_draws_its_figure(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS)
    before = run_of(tmp_path / "a", [("pump-schedule", 0.0, [], 0)])
    after = run_of(tmp_path / "b", [("pump-schedule", 0.4, [], 1)])
    out = tmp_path / "cover.svg"
    main(["before-after", "--before", str(before), "--after", str(after), "--out", str(out)])
    assert out.read_text().count('class="row"') == 1


def test_the_before_and_after_command_shows_a_held_out_task_only_after_the_final_run(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS)
    before = run_of(tmp_path / "a", [("pump-schedule", 0.0, [], 0), ("quay-wall-check", 0.1, [], 0)])
    after = run_of(tmp_path / "b", [("pump-schedule", 0.4, [], 1), ("quay-wall-check", 0.3, [], 1)])
    out = tmp_path / "cover.svg"
    arms = ["--before", str(before), "--after", str(after), "--out", str(out)]
    main(["before-after", *arms])
    assert out.read_text().count('class="row"') == 1
    main(["before-after", "--final", *arms])
    assert out.read_text().count('class="row"') == 2


# --- the score against the spend cap ---


def panels_of(svg):
    return re.findall(r'<g class="panel">(.*?)</g>', svg, flags=re.DOTALL)


def points(panel, series):
    """A line's points in one panel as (x, y), in the order drawn."""
    found = re.findall(rf'<circle class="point" data-series="{series}" cx="([\d.]+)" cy="([\d.]+)"', panel)
    return [(float(x), float(y)) for x, y in found]


def lone(panel, series):
    """The middle of each lone marker of a series in one panel."""
    found = re.findall(rf'<polygon class="lone" data-series="{series}" points="([^"]+)"', panel)
    corners = [[tuple(float(n) for n in pair.split(",")) for pair in shape.split()] for shape in found]
    return [(sum(x for x, _ in c) / len(c), sum(y for _, y in c) / len(c)) for c in corners]


RISING = ("harness", [(1.0, 0.1), (2.0, 0.2), (4.0, 0.4)])


def near(value):
    """Equal as drawn: a place is written to a tenth of a pixel."""
    return pytest.approx(value, abs=0.21)


def test_a_point_is_placed_from_its_cap_and_its_mean():
    [panel] = panels_of(budget_svg([("", [RISING])]))
    (x1, y1), (x2, y2), (x4, y4) = points(panel, "harness")
    assert x4 - x2 == near(2 * (x2 - x1)) and x2 > x1  # equal steps in the cap are equal steps across
    assert y2 - y4 == near(2 * (y1 - y2)) and y1 > y2  # and a higher mean is drawn higher, in proportion


def test_several_points_are_joined_and_one_point_stands_alone():
    [panel] = panels_of(budget_svg([("", [RISING, ("plain", [(4.0, 0.1)])])]))
    [line] = re.findall(r'<polyline class="line" data-series="harness" points="([^"]+)"', panel)
    assert len(line.split()) == 3
    assert not re.findall(r'<polyline class="line" data-series="plain"', panel)
    [(x, y)] = lone(panel, "plain")
    assert x == near(points(panel, "harness")[2][0])  # the same cap, the same place across
    assert y == near(points(panel, "harness")[0][1])  # the same mean, the same height


def test_the_points_are_drawn_in_the_order_of_their_caps():
    [panel] = panels_of(budget_svg([("", [("harness", [(4.0, 0.4), (1.0, 0.1), (2.0, 0.2)])])]))
    across = [x for x, _ in points(panel, "harness")]
    assert across == sorted(across)


def test_every_panel_is_drawn_on_one_scale():
    low = ("harness", [(1.0, 0.1), (2.0, 0.2)])
    high = ("harness", [(1.0, 0.1), (2.0, 0.8)])
    svg = budget_svg([("Graded by checks: 2 tasks", [low]), ("Graded by <a> rubric: 3 tasks", [high])])
    first, second = panels_of(svg)
    assert headings(svg) == ["Graded by checks: 2 tasks", "Graded by &lt;a&gt; rubric: 3 tasks"]
    (ax, ay), (bx, by) = points(first, "harness")[0], points(second, "harness")[0]
    assert ay == by and bx > ax  # one mean is one height in both; the second panel stands to the right
    assert points(first, "harness")[1][0] - ax == near(points(second, "harness")[1][0] - bx)


def test_each_point_gives_its_mean_and_each_cap_its_dollars():
    svg = budget_svg([("", [("harness", [(0.6875, 0.0891), (2.75, 0.2)]), ("plain", [(2.75, 0.0)])])])
    for value in (">0.089<", ">0.200<", ">0.000<", ">$0.69<", ">$2.75<"):
        assert svg.count(value) == 1


def test_the_legend_names_each_series_once_however_many_panels():
    one = [RISING, ("plain & simple", [(4.0, 0.1)])]
    svg = budget_svg([("first", one), ("second", one)])
    legend = re.findall(r'<text class="legend"[^>]*>([^<]+)</text>', svg)
    assert legend == ["harness", "plain &amp; simple"]


def test_a_cap_can_be_marked_and_a_note_written_under_the_figure():
    svg = budget_svg([("a", [RISING]), ("b", [RISING])], mark=(4.0, "the cap shipped"), note="One run at each cap.")
    assert svg.count(">the cap shipped<") == 2  # under that cap in each panel
    assert svg.count(">One run at each cap.<") == 1


def test_more_series_than_the_figure_has_marks_for_are_refused():
    with pytest.raises(ValueError, match="at most"):
        budget_svg([("", [RISING, ("b", [(1.0, 0.1)]), ("c", [(1.0, 0.2)])])])


def budget_runs(tmp_path):
    """A harness arm at two caps and a plain arm at the higher one; `duct-sizing` is missing from the low run."""
    low = run_of(tmp_path / "low", [("pump-schedule", 0.2, [SENT], 1), ("feeder-table", 0.4, [SENT], 1)])
    high = [("pump-schedule", 0.4, [SENT], 1), ("feeder-table", 0.6, [SENT], 1), ("duct-sizing", 0.9, [SENT], 1)]
    plain = [("pump-schedule", 0.0, [SENT], 0), ("feeder-table", 0.2, [SENT], 1), ("duct-sizing", 0.5, [SENT], 1)]
    return low, run_of(tmp_path / "high", high), run_of(tmp_path / "plain", plain)


def budget_args(low, high, plain):
    return [
        "budget",
        *("--point", "harness", "1", str(low)),
        *("--point", "harness", "2", str(high)),
        *("--point", "plain", "2", str(plain)),
    ]


def test_the_budget_command_takes_each_mean_over_the_tasks_every_run_measured(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    out = tmp_path / "figures" / "budget.svg"
    main([*budget_args(*budget_runs(tmp_path)), "--title", "Score against the cap", "--out", str(out)])
    svg = out.read_text()
    for value in (">0.300<", ">0.500<", ">0.100<"):  # the task only two runs measured is in none of the means
        assert svg.count(value) == 1
    assert "over the 2 tasks every run measured" in svg and "Score against the cap" in svg
    assert len(panels_of(svg)) == 1


def test_a_task_one_run_could_not_measure_is_left_out_of_every_mean(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    low = run_of(tmp_path / "low", [("pump-schedule", 0.2, [SENT], 1), ("feeder-table", None, [], None)])
    high = run_of(tmp_path / "high", [("pump-schedule", 0.4, [SENT], 1), ("feeder-table", 0.6, [SENT], 1)])
    out = tmp_path / "budget.svg"
    main(["budget", "--point", "harness", "1", str(low), "--point", "harness", "2", str(high), "--out", str(out)])
    svg = out.read_text()
    assert ">0.200<" in svg and ">0.400<" in svg and "over the 1 task every run measured" in svg


def test_several_runs_at_one_cap_are_one_arm(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    a = run_of(tmp_path / "a", [("pump-schedule", 0.2, [SENT], 1)])
    b = run_of(tmp_path / "b", [("feeder-table", 0.6, [SENT], 1)])
    out = tmp_path / "budget.svg"
    main(["budget", "--point", "harness", "2", str(a), str(b), "--out", str(out)])
    assert ">0.400<" in out.read_text()


def test_the_budget_command_can_draw_a_panel_for_each_way_of_grading(tmp_path, monkeypatch):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    low, high, plain = budget_runs(tmp_path)
    low = run_of(
        tmp_path / "low3",
        [("pump-schedule", 0.2, [SENT], 1), ("feeder-table", 0.4, [SENT], 1), ("duct-sizing", 0.0, [SENT], 1)],
    )
    listed = dev_set(tmp_path / "dev_set.yaml", GRADED)
    out = tmp_path / "budget.svg"
    main(
        [
            *budget_args(low, high, plain),
            "--dev-set",
            str(listed),
            "--by-grading",
            "--mark",
            "2",
            "shipped",
            "--out",
            str(out),
        ]
    )
    svg = out.read_text()
    assert headings(svg) == ["Graded by checks: 2 tasks", "Graded by a rubric: 1 task"]
    checks, rubric = panels_of(svg)
    assert ">0.100<" in checks and ">0.650<" in checks and ">0.250<" in checks  # pump-schedule and duct-sizing
    assert ">0.400<" in rubric and ">0.600<" in rubric and ">0.200<" in rubric  # feeder-table alone
    assert svg.count(">shipped<") == 2
    assert "the panels hold the 3 tasks every run measured" in svg


def test_the_budget_command_refuses_what_it_cannot_draw(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(eval.report, "default_splits", lambda: SPLITS_GRADED)
    low, _, _ = budget_runs(tmp_path)
    other = run_of(tmp_path / "other", [("duct-sizing", 0.9, [SENT], 1)])
    out = str(tmp_path / "budget.svg")
    for args, said in (
        (["--point", "harness", "cheap", str(low)], "a cap in US dollars"),
        (["--point", "harness", "2"], "a name, a cap and at least one run"),
        (["--point", "harness", "1", str(low), "--point", "harness", "2", str(other)], "no task"),
        (["--point", "harness", "1", str(low), "--by-grading"], "--dev-set"),
        (
            [*("--point", "a", "1", str(low)), *("--point", "b", "1", str(low)), *("--point", "c", "1", str(low))],
            "at most",
        ),
    ):
        with pytest.raises(SystemExit):
            main(["budget", *args, "--out", out])
        assert said in capsys.readouterr().err


AGAIN = [
    {"task": "pump-schedule", "runs": 4, "always": 0.25, "some": 0.25, "never": 0.5},
    {"task": "duct & sizing", "runs": 9, "always": 0.96, "some": 0.04, "never": 0.0},
]


def test_a_share_of_the_score_is_as_wide_as_its_part_of_the_bar():
    first = repeat_svg(AGAIN).split('<g class="bar">')[1]
    widths = {key: float(w) for key, w in re.findall(r'data-label="(\w+)"[^>]* width="([\d.]+)"', first)}
    assert widths["always"] == widths["some"]
    assert widths["never"] + 3 == pytest.approx(2 * (widths["always"] + 3))  # each gives up the gap after it


def test_a_share_too_small_for_its_figure_is_drawn_without_one():
    second = repeat_svg(AGAIN).split('<g class="bar">')[2]
    assert ">96%<" in second and ">4%<" not in second and second.count('class="segment"') == 2
    assert "duct &amp; sizing" in second and ">9 runs<" in second


def test_the_repeat_command_draws_the_tasks_in_the_order_given(tmp_path):
    (tmp_path / "shares.json").write_text(json.dumps(AGAIN))
    out = tmp_path / "repeat.svg"
    main(["repeat", "--shares", str(tmp_path / "shares.json"), "--title", "Again", "--out", str(out)])
    svg = out.read_text()
    assert svg.index("pump-schedule") < svg.index("duct &amp; sizing")
    assert [s for s in re.findall(r'class="legend"[^>]*>([^<]+)<', svg)] == [
        "earned in every run",
        "earned in some runs",
        "earned in no run",
    ]


def test_shares_that_do_not_add_up_are_refused(tmp_path, capsys):
    (tmp_path / "shares.json").write_text(json.dumps([{**AGAIN[0], "never": 0.9}]))
    with pytest.raises(SystemExit):
        main(["repeat", "--shares", str(tmp_path / "shares.json"), "--out", str(tmp_path / "x.svg")])
    assert "add up to 1" in capsys.readouterr().err
