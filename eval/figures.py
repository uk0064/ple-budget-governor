"""Figures drawn as SVG from run results.

    uv run python -m eval.figures before-after --before RUN --after RUN [RUN ...] --out before-after.svg
    uv run python -m eval.figures breakdown --tasks-dir DATASET/tasks --dev-set KIT/eval/dev_set.yaml \\
        --bar NAME RUN [RUN ...] --bar ... --out FILE.svg
    uv run python -m eval.figures budget --point NAME CAP RUN [RUN ...] --point ... --out FILE.svg
    uv run python -m eval.figures repeat --shares FILE.json --out FILE.svg

The before-and-after figure has one row per task both runs measured: a dot for each run's score on one axis,
joined by a line. Tasks the first run scored zero on are grouped apart from the ones it scored on, and each
group's heading gives the mean change. With `--dev-set` the tasks are grouped by how they are graded instead:
that is fixed before any run, where a group chosen by the first run's score can only move one way.

The breakdown figure has one bar per arm, split by what became of its trials (the labels of eval/failures.py).
An arm may be several runs; `--shared` keeps only the tasks every arm ran. With `--by-grading` each arm gets a
bar for every way of grading, under a heading.

The budget figure is the mean score against the spend cap. Each `--point` is an arm at one cap, in US dollars a
task; points with one name are joined into a line and a name with one point stands alone. Every mean is taken
over the tasks all the runs measured, and the figure says how many those are. With `--dev-set` and
`--by-grading` there is a panel for each way of grading, all on one scale.

The repeat figure has one bar per task that was run several times, split into the share of its score that every
run earned, that some did and that none did. `--shares` is a JSON list of `{"task", "runs", "always", "some",
"never"}`, the three shares adding up to 1; the bars keep its order.
"""

import argparse
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

from eval.failures import DELIVERED_ZERO, LABELS, NO_DELIVERABLE, SCORED, counts, merged, opened_in_all
from eval.report import TaskRow, load_run

WIDTH, HEIGHT = 1600, 900
MARGIN = 60
LABEL_END, AXIS_START, AXIS_END = 540, 570, 1500
ROWS_TOP, ROWS_BOTTOM = 250, 790
MAX_ROW_HEIGHT = 46
MIN_ROW_HEIGHT = 32  # below this the task names overlap: the figure grows taller instead
TICK_STEP = 0.2
DOT_RADIUS, TIE_RADIUS = 9, 15
# One hue in two steps for the two runs; the inks and rules stay grey so only the data carries colour.
BEFORE_FILL, AFTER_FILL = "#84b9f3", "#257de0"
SURFACE, INK, QUIET_INK, GRID, RULE = "#ffffff", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
# The breakdown: one hue, darker the further a trial got, with the ink that reads on each step. A trial that
# was not measured is no step on that scale, so it is drawn hollow.
STEPS = {SCORED: ("#0f4a96", "#ffffff"), DELIVERED_ZERO: ("#257de0", "#ffffff"), NO_DELIVERABLE: ("#84b9f3", INK)}
HOLLOW_RULE = "#8f8f8f"
BAR_LABEL_END, BAR_START, BAR_END = 300, 330, 1380
BARS_TOP, BAR_HEIGHT, BAR_PITCH = 250, 64, 104
SEGMENT_GAP = 3
MIN_COUNT_WIDTH = 28  # a segment narrower than this has no room for its count
SWATCH = 22
HEADING_PITCH = 52  # the room a heading takes above the bar it stands over
# The groups the figures draw from how the dev set says a task is graded: checks read a named file, with or
# without a judge beside them; a rubric is judged over the work folders and the final message.
GRADING_GROUPS = (("checks", ("checks", "checks-judge")), ("a rubric", ("rubric",)))
NOT_KNOWN = "Grading not known"
# The budget figure: panels side by side on one pair of scales. A line's points are dots and a point that stands
# alone is a diamond, in the two steps the before-and-after figure uses, so a series is never told by colour alone.
PLOT_LEFT, PLOT_RIGHT, PLOT_TOP, PLOT_BOTTOM = 170, 1540, 320, 720
PANEL_GAP = 120
CAP_ROOM = 1.2  # the axis runs this far past the highest cap, for the labels beside its marks
# The repeat figure: the breakdown's steps, darker the more often a point is earned.
SHARES = (
    ("always", "earned in every run", STEPS[SCORED]),
    ("some", "earned in some runs", STEPS[DELIVERED_ZERO]),
    ("never", "earned in no run", STEPS[NO_DELIVERABLE]),
)
SHARE_START, SHARE_END, SHARE_PITCH = 590, 1390, 88
MIN_SHARE_WIDTH = 64  # a segment narrower than this has no room for its percentage
SERIES_FILLS = (AFTER_FILL, BEFORE_FILL)
POINT_RADIUS, LONE_RADIUS, LINE_WIDTH = 10, 18, 4
HALO = f'stroke="{SURFACE}" stroke-width="7" paint-order="stroke" '


def _signed(value: float) -> str:
    return f"{value:+.3f}".replace("-", "−")


def _text(x: float, y: float, body: str, *, size: int, fill: str = INK, anchor: str = "start", extra: str = "") -> str:
    return f'<text {extra}x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}">{escape(body)}</text>'


def _dot(kind: str, x: float, y: float, radius: int, fill: str) -> str:
    ring = f'stroke="{SURFACE}" stroke-width="2"'
    return f'<circle class="{kind}" cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{fill}" {ring}/>'


def before_after_svg(
    before: dict[str, float],
    after: dict[str, float],
    *,
    title: str = "",
    subtitle: str = "",
    names: tuple[str, str] = ("before", "after"),
    groups: list[tuple[str, list[str]]] | None = None,
) -> str:
    """The figure for the tasks both score tables hold, as an SVG document.

    `groups` is the headings and the tasks under each; a task only one table holds is left out, and so is a
    group left with none. Without it the tasks are grouped by whether the first table's score is zero."""
    shared = set(before) & set(after)
    if groups is None:
        groups = [
            (f"{names[0]} scored zero", [t for t in shared if before[t] == 0]),
            (f"{names[0]} scored", [t for t in shared if before[t] > 0]),
        ]
    groups = [
        (label, sorted((t for t in tasks if t in shared), key=lambda t: (-after[t], t))) for label, tasks in groups
    ]
    groups = [(label, tasks) for label, tasks in groups if tasks]
    drawn = [task for _, tasks in groups for task in tasks]
    top = max([before[t] for t in drawn] + [after[t] for t in drawn] + [TICK_STEP])
    axis_max = min(1.0, math.ceil(top / TICK_STEP - 1e-9) * TICK_STEP) if top <= 1 else top
    slots = len(drawn) + len(groups)
    row = max(MIN_ROW_HEIGHT, min(MAX_ROW_HEIGHT, (ROWS_BOTTOM - ROWS_TOP) / max(slots, 1)))
    tall = max(HEIGHT, round(ROWS_TOP + slots * row + HEIGHT - ROWS_BOTTOM))

    def x(score: float) -> float:
        return AXIS_START + score / axis_max * (AXIS_END - AXIS_START)

    size = f'viewBox="0 0 {WIDTH} {tall}" width="{WIDTH}" height="{tall}"'
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} font-family="{FONT}">',
        f'<rect width="{WIDTH}" height="{tall}" fill="{SURFACE}"/>',
        _text(MARGIN, 92, title, size=44, extra='font-weight="600" '),
        _text(MARGIN, 136, subtitle, size=25, fill=QUIET_INK),
    ]
    # the legend: a dot beside each run's name, and what a ringed dot means
    legend_y, legend_x = 190, MARGIN + DOT_RADIUS
    for name, fill in ((names[0], BEFORE_FILL), (names[1], AFTER_FILL)):
        parts.append(f'<circle cx="{legend_x}" cy="{legend_y - 8}" r="{DOT_RADIUS}" fill="{fill}"/>')
        parts.append(_text(legend_x + 18, legend_y, name, size=24, fill=QUIET_INK))
        legend_x += 18 + 12 * len(name) + 40
    parts.append(f'<circle cx="{legend_x}" cy="{legend_y - 8}" r="{TIE_RADIUS}" fill="{BEFORE_FILL}"/>')
    parts.append(
        f'<circle cx="{legend_x}" cy="{legend_y - 8}" r="{DOT_RADIUS}" fill="{AFTER_FILL}" stroke="{SURFACE}" stroke-width="2"/>'
    )
    parts.append(_text(legend_x + 24, legend_y, "the same score in both", size=24, fill=QUIET_INK))

    bottom = ROWS_TOP + slots * row
    ticks = [i * TICK_STEP for i in range(round(axis_max / TICK_STEP) + 1)]
    for tick in ticks:
        parts.append(f'<line x1="{x(tick):.1f}" y1="{ROWS_TOP}" x2="{x(tick):.1f}" y2="{bottom:.1f}" stroke="{GRID}"/>')
        parts.append(_text(x(tick), bottom + 34, f"{tick:.1f}", size=22, fill=QUIET_INK, anchor="middle"))
    parts.append(_text(AXIS_END, bottom + 70, "score, 0 to 1", size=22, fill=QUIET_INK, anchor="end"))

    y = ROWS_TOP
    for label, tasks in groups:
        mean = sum(after[t] - before[t] for t in tasks) / len(tasks)
        count = f"{len(tasks)} task" + ("" if len(tasks) == 1 else "s")
        heading = f"{label[:1].upper()}{label[1:]}: {count}, {names[1]} {_signed(mean)} on average"
        parts.append(_text(MARGIN, y + row * 0.68, heading, size=24, extra='class="group" font-weight="600" '))
        y += row
        for task in tasks:
            mid = y + row / 2
            a, b = x(before[task]), x(after[task])
            tie = abs(a - b) < 1
            parts.append('<g class="row">')
            parts.append(_text(LABEL_END, mid + 8, task, size=23, anchor="end"))
            parts.append(
                f'<line x1="{a:.1f}" y1="{mid:.1f}" x2="{b:.1f}" y2="{mid:.1f}" stroke="{RULE}" stroke-width="2"/>'
            )
            parts.append(_dot("before", a, mid, TIE_RADIUS if tie else DOT_RADIUS, BEFORE_FILL))
            parts.append(_dot("after", b, mid, DOT_RADIUS, AFTER_FILL))
            parts.append("</g>")
            y += row
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _box(x: float, y: float, width: float, height: float, label: str, extra: str = "") -> str:
    """A filled box for a step of the scale, a hollow one for anything else."""
    fill, _ = STEPS.get(label, (SURFACE, QUIET_INK))
    look = f'fill="{fill}"' if label in STEPS else f'fill="{SURFACE}" stroke="{HOLLOW_RULE}" stroke-width="2"'
    return f'<rect {extra}x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" rx="4" {look}'


def breakdown_svg(
    bars: list[tuple[str, dict[str, int]]],
    *,
    title: str = "",
    subtitle: str = "",
    labels: tuple[str, ...] = LABELS,
    unit: str = "trial",
    headings: dict[int, str] | None = None,
) -> str:
    """One horizontal bar per (name, count by label), split into a segment per label in the order of `labels`.

    Every bar is drawn on one scale, so a count is the same width in each; a label no bar counts is left out of
    the bars and the legend. `headings` gives, by a bar's place in the list, a line to write above it: it sets
    the bars from there on apart as a group."""
    headings = headings or {}
    shown = [label for label in labels if any(split.get(label) for _, split in bars)]
    most = max([sum(split.get(label) or 0 for label in shown) for _, split in bars] + [1])
    height = BARS_TOP + len(bars) * BAR_PITCH + sum(row in headings for row in range(len(bars))) * HEADING_PITCH + 30
    size = f'viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}"'
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} font-family="{FONT}">',
        f'<rect width="{WIDTH}" height="{height}" fill="{SURFACE}"/>',
        _text(MARGIN, 92, title, size=44, extra='font-weight="600" '),
        _text(MARGIN, 136, subtitle, size=25, fill=QUIET_INK),
    ]
    legend_x = MARGIN
    for label in shown:
        parts.append(_box(legend_x, 190 - SWATCH + 3, SWATCH, SWATCH, label) + "/>")
        parts.append(_text(legend_x + SWATCH + 10, 190, label, size=24, fill=QUIET_INK, extra='class="legend" '))
        legend_x += SWATCH + 10 + 12 * len(label) + 40
    top = float(BARS_TOP - BAR_PITCH)
    for row, (name, split) in enumerate(bars):
        top += BAR_PITCH
        if row in headings:
            parts.append(_text(MARGIN, top + 26, headings[row], size=26, extra='class="group" font-weight="600" '))
            top += HEADING_PITCH
        mid = top + BAR_HEIGHT / 2
        total = sum(split.get(label) or 0 for label in shown)
        parts.append('<g class="bar">')
        parts.append(_text(BAR_LABEL_END, mid + 9, name, size=26, anchor="end"))
        x = float(BAR_START)
        for label in shown:
            count = split.get(label) or 0
            if not count:
                continue
            width = count / most * (BAR_END - BAR_START) - SEGMENT_GAP
            tip = f"<title>{escape(f'{name}: {label}, {count} of {total}')}</title>"
            segment = _box(x, top, width, BAR_HEIGHT, label, f'class="segment" data-label="{escape(label)}" ')
            parts.append(f"{segment}>{tip}</rect>")
            if width >= MIN_COUNT_WIDTH:
                ink = STEPS.get(label, (SURFACE, QUIET_INK))[1]
                parts.append(_text(x + width / 2, mid + 9, str(count), size=26, fill=ink, anchor="middle"))
            x += width + SEGMENT_GAP
        ending = f"{total} {unit}" + ("" if total == 1 else "s")
        parts.append(_text(x + 14, mid + 8, ending, size=23, fill=QUIET_INK))
        parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


Series = tuple[str, list[tuple[float, float]]]  # a name and its (cap in US$, mean score) points


class CannotDraw(ValueError):
    """What was asked for is no figure; the message says why."""


def _legend_mark(x: float, y: float, fill: str, joined: bool) -> str:
    if joined:
        rule = f'<line x1="{x - 22}" y1="{y}" x2="{x + 22}" y2="{y}" stroke="{fill}" stroke-width="{LINE_WIDTH}"/>'
        return rule + f'<circle cx="{x}" cy="{y}" r="{POINT_RADIUS}" fill="{fill}"/>'
    return f'<polygon points="{_diamond(x, y, LONE_RADIUS - 3)}" fill="{fill}"/>'


def _diamond(x: float, y: float, radius: float) -> str:
    corners = ((x, y - radius), (x + radius, y), (x, y + radius), (x - radius, y))
    return " ".join(f"{cx:.1f},{cy:.1f}" for cx, cy in corners)


def budget_svg(
    panels: list[tuple[str, list[Series]]],
    *,
    title: str = "",
    subtitle: str = "",
    note: str = "",
    mark: tuple[float, str] | None = None,
) -> str:
    """The mean score against the spend cap, one panel per (heading, series), every panel on the same scales.

    A series of several points is a line through a dot at each; a series of one point is a diamond, drawn under
    the dots so that a dot at the same place still shows it. Each mark gives its mean, each cap its dollars, and
    `mark` writes a line under one cap. At most two series: there is a mark and a step of the hue for each."""
    names = list(dict.fromkeys(name for _, series in panels for name, _ in series))
    if len(names) > len(SERIES_FILLS):
        raise CannotDraw(f"the budget figure draws at most {len(SERIES_FILLS)} series, not {len(names)}")
    fills = dict(zip(names, SERIES_FILLS, strict=False))
    joined = {name: any(n == name and len(pts) > 1 for _, series in panels for n, pts in series) for name in names}
    every = [point for _, series in panels for _, pts in series for point in pts]
    caps = sorted({cap for cap, _ in every})
    cap_max = max(caps + [1e-9]) * CAP_ROOM
    top = max([mean for _, mean in every] + [0.2])
    step = 0.1 if top <= 0.5 else TICK_STEP
    score_max = math.ceil(top / step - 1e-9) * step
    width = (PLOT_RIGHT - PLOT_LEFT - PANEL_GAP * (len(panels) - 1)) / max(len(panels), 1)

    def y(mean: float) -> float:
        return PLOT_BOTTOM - mean / score_max * (PLOT_BOTTOM - PLOT_TOP)

    size = f'viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}"'
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} font-family="{FONT}">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{SURFACE}"/>',
        _text(MARGIN, 92, title, size=44, extra='font-weight="600" '),
        _text(MARGIN, 136, subtitle, size=25, fill=QUIET_INK),
    ]
    legend_x = MARGIN + 22
    for name in names:
        parts.append(_legend_mark(legend_x, 182, fills[name], joined[name]))
        parts.append(_text(legend_x + 34, 190, name, size=24, fill=QUIET_INK, extra='class="legend" '))
        legend_x += 34 + 12 * len(name) + 62
    parts.append(_text(PLOT_LEFT - 16, PLOT_TOP - 38, "mean score", size=22, fill=QUIET_INK, anchor="end"))
    for tick in [i * step for i in range(round(score_max / step) + 1)]:
        parts.append(_text(PLOT_LEFT - 16, y(tick) + 8, f"{tick:.1f}", size=22, fill=QUIET_INK, anchor="end"))
    for place, (heading, series) in enumerate(panels):
        left = PLOT_LEFT + place * (width + PANEL_GAP)

        def x(cap: float, left: float = left) -> float:
            return left + cap / cap_max * width

        parts.append('<g class="panel">')
        parts.append(_text(left, PLOT_TOP - 38, heading, size=26, extra='class="group" font-weight="600" '))
        for tick in [i * step for i in range(round(score_max / step) + 1)]:
            stroke = RULE if tick == 0 else GRID
            parts.append(
                f'<line x1="{left:.1f}" y1="{y(tick):.1f}" x2="{left + width:.1f}" y2="{y(tick):.1f}" stroke="{stroke}"/>'
            )
        for cap in caps:
            parts.append(_text(x(cap), PLOT_BOTTOM + 36, f"${cap:.2f}", size=22, fill=QUIET_INK, anchor="middle"))
            if mark and cap == mark[0]:
                parts.append(_text(x(cap), PLOT_BOTTOM + 66, mark[1], size=20, fill=QUIET_INK, anchor="middle"))
        drawn = [(name, sorted(pts)) for name, pts in series]
        for name, pts in drawn:  # the diamonds first, under everything a line draws
            if len(pts) == 1:
                (cap, mean), fill = pts[0], fills[name]
                tip = f"<title>{escape(f'{name} at US${cap:.2f} a task: mean {mean:.3f}')}</title>"
                corners = _diamond(x(cap), y(mean), LONE_RADIUS)
                ring = f'stroke="{SURFACE}" stroke-width="2"'
                parts.append(
                    f'<polygon class="lone" data-series="{escape(name)}" points="{corners}" fill="{fill}" {ring}>{tip}</polygon>'
                )
        for name, pts in drawn:
            if len(pts) > 1:
                path = " ".join(f"{x(cap):.1f},{y(mean):.1f}" for cap, mean in pts)
                look = f'fill="none" stroke="{fills[name]}" stroke-width="{LINE_WIDTH}" stroke-linejoin="round"'
                parts.append(f'<polyline class="line" data-series="{escape(name)}" points="{path}" {look}/>')
                for cap, mean in pts:
                    tip = f"<title>{escape(f'{name} at US${cap:.2f} a task: mean {mean:.3f}')}</title>"
                    spot = f'cx="{x(cap):.1f}" cy="{y(mean):.1f}" r="{POINT_RADIUS}"'
                    ring = f'fill="{fills[name]}" stroke="{SURFACE}" stroke-width="2"'
                    parts.append(f'<circle class="point" data-series="{escape(name)}" {spot} {ring}>{tip}</circle>')
        for name, pts in drawn:  # the means last, over the lines: above a dot, beside a diamond
            for cap, mean in pts:
                if len(pts) > 1:
                    parts.append(_text(x(cap), y(mean) - 22, f"{mean:.3f}", size=22, anchor="middle", extra=HALO))
                else:
                    parts.append(_text(x(cap) + LONE_RADIUS + 10, y(mean) + 8, f"{mean:.3f}", size=22, extra=HALO))
        parts.append("</g>")
    parts.append(_text(PLOT_RIGHT, PLOT_BOTTOM + 104, "spend cap a task, US$", size=22, fill=QUIET_INK, anchor="end"))
    parts.append(_text(MARGIN, HEIGHT - 40, note, size=22, fill=QUIET_INK))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def repeat_svg(rows: list[dict], *, title: str = "", subtitle: str = "") -> str:
    """One bar per task, split into the shares of its score earned in every run, in some and in none."""
    if any(abs(sum(row[key] for key, _, _ in SHARES) - 1) > 0.01 for row in rows):
        raise CannotDraw("the shares of a task must add up to 1")
    height = BARS_TOP + len(rows) * SHARE_PITCH + 10
    size = f'viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}"'
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} font-family="{FONT}">',
        f'<rect width="{WIDTH}" height="{height}" fill="{SURFACE}"/>',
        _text(MARGIN, 92, title, size=44, extra='font-weight="600" '),
        _text(MARGIN, 136, subtitle, size=25, fill=QUIET_INK),
    ]
    legend_x = MARGIN
    for _, label, (fill, _) in SHARES:
        box = f'x="{legend_x}" y="{190 - SWATCH + 3}" width="{SWATCH}" height="{SWATCH}"'
        parts.append(f'<rect {box} rx="4" fill="{fill}"/>')
        parts.append(_text(legend_x + SWATCH + 10, 190, label, size=24, fill=QUIET_INK, extra='class="legend" '))
        legend_x += SWATCH + 10 + 12 * len(label) + 40
    for place, row in enumerate(rows):
        top, x = BARS_TOP + place * SHARE_PITCH, float(SHARE_START)
        mid = top + BAR_HEIGHT / 2
        parts.append('<g class="bar">')
        parts.append(_text(SHARE_START - 30, mid + 9, row["task"], size=26, anchor="end"))
        for key, label, (fill, ink) in SHARES:
            width = row[key] * (SHARE_END - SHARE_START) - SEGMENT_GAP
            if width <= 0:
                continue
            named = f"{row['task']}: {row[key]:.0%} {label}"
            tip = f"<title>{escape(named)}</title>"
            box = f'x="{x:.1f}" y="{top:.1f}" width="{width:.1f}" height="{BAR_HEIGHT}"'
            parts.append(f'<rect class="segment" data-label="{key}" {box} rx="4" fill="{fill}">{tip}</rect>')
            if width >= MIN_SHARE_WIDTH:
                parts.append(_text(x + width / 2, mid + 9, f"{row[key]:.0%}", size=26, fill=ink, anchor="middle"))
            x += width + SEGMENT_GAP
        parts.append(_text(x + 14, mid + 8, f"{row['runs']} runs", size=23, fill=QUIET_INK))
        parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _repeat(args: argparse.Namespace) -> str:
    return repeat_svg(json.loads(args.shares.read_text()), title=args.title, subtitle=args.subtitle)


def _scores(runs: list[Path], final: bool = False) -> dict[str, float]:
    """Each measured task's score; a held-out task is left out unless `final` is set, and a later run's score
    replaces an earlier one's."""
    found: dict[str, float] = {}
    for run in runs:
        found.update({r.task: r.score for r in load_run(run, final=final) if r.score is not None and not r.held})
    return found


def _graded_by(row: TaskRow) -> str:
    if row.grading is None:
        return NOT_KNOWN
    return "Graded by " + next((name for name, kinds in GRADING_GROUPS if row.grading in kinds), row.grading)


def _by_grading(rows: list[TaskRow]) -> list[tuple[str, list[str]]]:
    """The opened tasks under a heading for how each is graded: the groups of GRADING_GROUPS first and in that
    order, then any other kind, then the tasks whose grading is not known."""
    order = ["Graded by " + name for name, _ in GRADING_GROUPS]
    found: dict[str, list[str]] = {}
    for row in rows:
        if not row.held:
            found.setdefault(_graded_by(row), []).append(row.task)

    def place(heading: str) -> int:
        return order.index(heading) if heading in order else len(order) + (heading == NOT_KNOWN)

    return sorted(found.items(), key=lambda item: place(item[0]))


def _before_after(args: argparse.Namespace) -> str:
    names = (args.names[0], args.names[1])
    groups = None
    if args.dev_set:
        runs = [load_run(Path(run), final=args.final, dev_set=args.dev_set) for run in (*args.before, *args.after)]
        groups = _by_grading(merged(runs))
    before, after = _scores(args.before, args.final), _scores(args.after, args.final)
    return before_after_svg(before, after, title=args.title, subtitle=args.subtitle, names=names, groups=groups)


def _breakdown(args: argparse.Namespace) -> str:
    load = {"final": args.final, "tasks_dir": args.tasks_dir, "dev_set": args.dev_set}
    arms = [(name, merged([load_run(Path(run), **load) for run in runs])) for name, *runs in args.bar]
    tasks = opened_in_all([rows for _, rows in arms]) if args.shared else None
    if not args.by_grading:
        bars = [(name, counts(rows, tasks)) for name, rows in arms]
        return breakdown_svg(bars, title=args.title, subtitle=args.subtitle)
    bars, headings = [], {}
    each_once = [row for row in merged([rows for _, rows in arms]) if tasks is None or row.task in tasks]
    for heading, group in _by_grading(each_once):
        headings[len(bars)] = f"{heading}: {len(group)} task{'' if len(group) == 1 else 's'}"
        bars += [(name, counts(rows, set(group))) for name, rows in arms]
    return breakdown_svg(bars, title=args.title, subtitle=args.subtitle, headings=headings)


def _budget(args: argparse.Namespace) -> str:
    arms: list[tuple[str, float, list[TaskRow]]] = []
    for name, cap, *runs in args.point:
        arms.append((name, float(cap), merged([load_run(Path(run), dev_set=args.dev_set) for run in runs])))
    measured = [{row.task: row.score for row in rows if row.score is not None and not row.held} for *_, rows in arms]
    shared = set.intersection(*(set(scores) for scores in measured))
    if not shared:
        raise CannotDraw("no task was measured in every run")
    groups: list[tuple[str, list[str]]] = [("", sorted(shared))]
    if args.by_grading:
        each_once = [row for row in merged([rows for *_, rows in arms]) if row.task in shared]
        groups = [
            (f"{heading}: {len(tasks)} task{'' if len(tasks) == 1 else 's'}", tasks)
            for heading, tasks in _by_grading(each_once)
        ]
    panels = []
    for heading, tasks in groups:
        series: dict[str, list[tuple[float, float]]] = {}
        for (name, cap, _), scores in zip(arms, measured, strict=True):
            series.setdefault(name, []).append((cap, sum(scores[task] for task in tasks) / len(tasks)))
        panels.append((heading, list(series.items())))
    count = f"{len(shared)} task{'' if len(shared) == 1 else 's'} every run measured"
    if args.by_grading:
        note = f"Each mark is the mean score of its panel's tasks; the panels hold the {count}. One run at each cap."
    else:
        note = f"Each mark is the mean score over the {count}; one run at each cap."
    mark = (float(args.mark[0]), args.mark[1]) if args.mark else None
    return budget_svg(panels, title=args.title, subtitle=args.subtitle, note=note, mark=mark)


def _is_number(text: str) -> bool:
    try:
        return math.isfinite(float(text)) and float(text) > 0
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Figures drawn as SVG from eval runs.")
    kinds = parser.add_subparsers(dest="kind", required=True)
    pair = kinds.add_parser("before-after", help="each task's score in two arms")
    pair.add_argument("--before", nargs="+", type=Path, required=True, help="run directories of the first arm")
    pair.add_argument("--after", nargs="+", type=Path, required=True, help="run directories of the second arm")
    pair.add_argument("--names", nargs=2, default=["before", "after"], metavar=("BEFORE", "AFTER"))
    pair.add_argument("--dev-set", type=Path, help="the kit's eval/dev_set.yaml, to group the tasks by grading")
    pair.add_argument("--final", action="store_true", help="show the held-out tasks too")
    pair.set_defaults(draw=_before_after)
    split = kinds.add_parser("breakdown", help="what became of each arm's trials")
    split.add_argument("--bar", nargs="+", action="append", required=True, metavar="NAME RUN", help="an arm's runs")
    split.add_argument("--tasks-dir", type=Path, help="the dataset's tasks folder, to check the named deliverables")
    split.add_argument("--dev-set", type=Path, help="the kit's eval/dev_set.yaml, for the paths each grader reads")
    split.add_argument("--shared", action="store_true", help="count only the tasks every arm ran")
    split.add_argument("--by-grading", action="store_true", help="a bar per arm for each way of grading")
    split.add_argument("--final", action="store_true", help="read the held-out tasks' trial folders too")
    split.set_defaults(draw=_breakdown)
    curve = kinds.add_parser("budget", help="the mean score against the spend cap")
    point = "an arm at one cap, in US dollars a task; points with one name are joined"
    curve.add_argument("--point", nargs="+", action="append", required=True, metavar="NAME CAP RUN", help=point)
    curve.add_argument("--dev-set", type=Path, help="the kit's eval/dev_set.yaml, for how each task is graded")
    curve.add_argument("--by-grading", action="store_true", help="a panel for each way of grading")
    curve.add_argument("--mark", nargs=2, metavar=("CAP", "TEXT"), help="a line to write under one cap")
    curve.set_defaults(draw=_budget)
    again = kinds.add_parser("repeat", help="how often each task's points are earned over several runs")
    again.add_argument("--shares", type=Path, required=True, help="the shares of each task's score, as JSON")
    again.set_defaults(draw=_repeat)
    for kind in (pair, split, curve, again):
        kind.add_argument("--title", default="")
        kind.add_argument("--subtitle", default="")
        kind.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.kind == "breakdown" and any(len(bar) < 2 for bar in args.bar):
        parser.error("--bar takes a name and at least one run directory")
    if args.kind == "budget":
        if any(len(point) < 3 for point in args.point):
            parser.error("--point takes a name, a cap and at least one run directory")
        caps = [point[1] for point in args.point] + ([args.mark[0]] if args.mark else [])
        if not all(_is_number(cap) for cap in caps):
            parser.error("--point and --mark take a cap in US dollars, such as 2.75")
        if args.by_grading and not args.dev_set:
            parser.error("--by-grading needs --dev-set to say how each task is graded")
    try:
        svg = args.draw(args)
    except CannotDraw as exc:
        parser.error(str(exc))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg)


if __name__ == "__main__":
    main()
