"""Orthogonal 3D routing on a lattice: A* with clearances around obstacles, separations from routes already
placed, a cost per bend and per unit of rise, and an optional bend limit.

Boxes are (xmin, ymin, zmin, xmax, ymax, zmax); points are (x, y, z); one consistent length unit throughout.
A route may run along a box face, never through its inside. Separations are centreline to centreline.
"""

from __future__ import annotations

import heapq
import itertools
import math
import time

from .common import log

EPS = 1e-9
MAX_EXPANSIONS = 3_000_000
_DIRS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_BUCKET_STEPS = 4
_MAX_BUCKETS_PER_BOX = 100_000


def _box(b) -> tuple:
    b = [float(v) for v in b]
    return tuple(min(b[i], b[i + 3]) for i in range(3)) + tuple(max(b[i], b[i + 3]) for i in range(3))


def _inflate(b: tuple, d: float) -> tuple:
    return tuple(b[i] - d for i in range(3)) + tuple(b[i + 3] + d for i in range(3))


def _inside(p, b) -> bool:
    return all(b[i] + EPS < p[i] < b[i + 3] - EPS for i in range(3))


def _hits(p, q, b) -> bool:
    """Whether the axis-aligned segment pq passes through the inside of box b."""
    for i in range(3):
        lo, hi = min(p[i], q[i]), max(p[i], q[i])
        if hi - lo <= EPS:
            if not b[i] + EPS < lo < b[i + 3] - EPS:
                return False
        elif max(lo, b[i]) >= min(hi, b[i + 3]) - EPS:
            return False
    return True


def _named(obstacles) -> list:
    if isinstance(obstacles, dict):
        return [(str(k), _box(v)) for k, v in obstacles.items()]
    return [(f"obstacle {n}", _box(b)) for n, b in enumerate(obstacles or (), start=1)]


def _point(p) -> tuple:
    return (float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0)


def _clean(x: float):
    x = round(x, 9)
    return int(x) if x == int(x) else x


def _meets(p, q, b, ends) -> bool:
    """Whether the axis-aligned move pq shares more than a point with the earlier route segment held as the
    zero-width box b, or touches it at a point that is not one of `ends` (where routes may meet)."""
    lo = [max(min(p[i], q[i]), b[i]) for i in range(3)]
    hi = [min(max(p[i], q[i]), b[i + 3]) for i in range(3)]
    if any(lo[i] > hi[i] + EPS for i in range(3)):
        return False
    if any(hi[i] - lo[i] > EPS for i in range(3)):
        return True
    return not any(all(abs(lo[i] - e[i]) <= EPS for i in range(3)) for e in ends)


class _Blockers:
    """The boxes a route must not pass through, bucketed on a coarse grid for quick lookup."""

    def __init__(self, boxes: list, size: float, hit=_hits) -> None:
        self.hit = hit
        self.size = size
        self.cells: dict = {}
        self.everywhere: list = []
        for b in boxes:
            lo = [math.floor(b[i] / size) for i in range(3)]
            hi = [math.floor(b[i + 3] / size) for i in range(3)]
            if math.prod(hi[i] - lo[i] + 1 for i in range(3)) > _MAX_BUCKETS_PER_BOX:
                self.everywhere.append(b)
                continue
            for key in itertools.product(*(range(lo[i], hi[i] + 1) for i in range(3))):
                self.cells.setdefault(key, []).append(b)

    def _key(self, p) -> tuple:
        return tuple(math.floor(p[i] / self.size) for i in range(3))

    def blocked(self, p, q) -> bool:
        seen = self.cells.get(self._key(p), []) + self.cells.get(self._key(q), [])
        return any(self.hit(p, q, b) for b in itertools.chain(seen, self.everywhere))


def route(
    start,
    goal,
    obstacles=(),
    step: float = 1.0,
    clearance: float = 0.0,
    keep_away=(),
    separation: float = 0.0,
    bend_cost: float = 2.0,
    rise_cost: float = 1.0,
    bounds=None,
    max_bends: int | None = None,
    max_seconds: float = 60.0,
    name: str | None = None,
    _quiet: bool = False,
) -> dict:
    """The cheapest orthogonal route from `start` to `goal` keeping `clearance` from every obstacle (a dict of
    named boxes or a list of boxes) and `separation` from every polyline in `keep_away`.

    Returns found, path (the corner points), length, bends, reason ("found", "no path", "time limit", ...),
    nearest (the reached point closest to the goal when not found), expanded and notes.
    """
    began = time.monotonic()
    start, goal = _point(start), _point(goal)
    result = {"found": False, "path": [], "length": 0.0, "bends": 0, "reason": "", "nearest": None, "notes": []}
    result["expanded"] = 0

    def done(reason: str) -> dict:
        result["reason"] = reason
        if not _quiet:
            log({"solver": "route", "name": name, **{k: result[k] for k in ("found", "length", "bends", "reason")}})
        return result

    if step <= 0:
        return done("step must be positive")
    steps = []
    for i in range(3):
        span = abs(goal[i] - start[i])
        steps.append(span / max(1, round(span / step)) if span > EPS else float(step))

    blocking = []
    for label, raw in _named(obstacles):
        grown = _inflate(raw, clearance)
        for end, point in (("start", start), ("goal", goal)):
            if _inside(point, raw):
                result["notes"].append(f"{end} is inside {label}; it is not treated as an obstacle")
                break
            if _inside(point, grown):
                result["notes"].append(f"{end} is within the clearance of {label}; only its body is avoided")
                grown = raw
        else:
            blocking.append(grown)
    lines = []  # earlier routes as lines, when they need no separation
    for path in keep_away or ():
        pts = [_point(p) for p in path]
        for a, b in zip(pts, pts[1:]):
            if separation <= EPS:
                lines.append(_box(a + b))
                continue
            grown = _inflate(_box(a + b), separation)
            for end, point in (("start", start), ("goal", goal)):
                if _inside(point, grown):
                    return done(f"{end} is within the separation of an earlier route")
            blocking.append(grown)

    if bounds is None:
        boxes = [b for _, b in _named(obstacles)]
        margin = 2 * max(steps) + clearance + separation
        lows = [min([start[i], goal[i]] + [b[i] for b in boxes]) - margin for i in range(3)]
        highs = [max([start[i], goal[i]] + [b[i + 3] for b in boxes]) + margin for i in range(3)]
        bounds = lows + highs
    bounds = _box(bounds)
    if not all(bounds[i] - EPS <= start[i] <= bounds[i + 3] + EPS for i in range(3)):
        return done("start is outside the bounds")
    if not all(bounds[i] - EPS <= goal[i] <= bounds[i + 3] + EPS for i in range(3)):
        return done("goal is outside the bounds")
    kmin = [math.ceil((bounds[i] - start[i]) / steps[i] - EPS) for i in range(3)]
    kmax = [math.floor((bounds[i + 3] - start[i]) / steps[i] + EPS) for i in range(3)]
    target = tuple(round((goal[i] - start[i]) / steps[i]) for i in range(3))
    weight = (steps[0], steps[1], steps[2] * rise_cost)

    def at(k) -> tuple:
        return tuple(start[i] + k[i] * steps[i] for i in range(3))

    def h(k) -> float:
        return sum(abs(target[i] - k[i]) * weight[i] for i in range(3))

    blockers = _Blockers(blocking, _BUCKET_STEPS * max(steps))
    crossings = _Blockers(lines, _BUCKET_STEPS * max(steps), lambda p, q, b: _meets(p, q, b, (start, goal)))
    origin = (0, 0, 0)
    first = (origin, -1, 0)
    g: dict = {first: 0.0}
    came: dict = {}
    tick = itertools.count()
    heap: list = [(h(origin), h(origin), next(tick), first)]
    nearest, nearest_h = origin, h(origin)
    while heap:
        _, hk, _, state = heapq.heappop(heap)
        k, d, bends = state
        cost = g[state]
        if hk < nearest_h:
            nearest, nearest_h = k, hk
        if k == target:
            corners = [state]
            while corners[-1] in came:
                corners.append(came[corners[-1]])
            nodes = [s[0] for s in reversed(corners)]
            points = [at(n) for n in nodes]
            keep = [points[0]] + [
                points[n]
                for n in range(1, len(points) - 1)
                if (nodes[n][0] - nodes[n - 1][0], nodes[n][1] - nodes[n - 1][1], nodes[n][2] - nodes[n - 1][2])
                != (nodes[n + 1][0] - nodes[n][0], nodes[n + 1][1] - nodes[n][1], nodes[n + 1][2] - nodes[n][2])
            ]
            keep += [points[-1]] if len(points) > 1 else []
            result["path"] = [tuple(_clean(v) for v in p) for p in keep]
            result["length"] = _clean(sum(math.dist(a, b) for a, b in zip(keep, keep[1:])))
            result["bends"] = max(0, len(keep) - 2)
            result["found"] = True
            return done("found")
        result["expanded"] += 1
        if result["expanded"] % 2048 == 0 and time.monotonic() - began > max_seconds:
            result["nearest"] = tuple(_clean(v) for v in at(nearest))
            return done("time limit")
        if result["expanded"] > MAX_EXPANSIONS:
            result["nearest"] = tuple(_clean(v) for v in at(nearest))
            return done("search limit")
        here = at(k)
        for nd, (dx, dy, dz) in enumerate(_DIRS):
            if d >= 0 and nd == d ^ 1:
                continue  # straight back
            nk = (k[0] + dx, k[1] + dy, k[2] + dz)
            if not all(kmin[i] <= nk[i] <= kmax[i] for i in range(3)):
                continue
            turn = d >= 0 and nd != d
            nb = bends + 1 if turn and max_bends is not None else bends
            if max_bends is not None and nb > max_bends:
                continue
            new = (nk, nd, nb)
            axis = nd // 2
            step_cost = weight[axis] + (bend_cost if turn else 0.0)
            if cost + step_cost >= g.get(new, math.inf) - EPS:
                continue
            if blockers.blocked(here, at(nk)) or crossings.blocked(here, at(nk)):
                continue
            g[new] = cost + step_cost
            came[new] = state
            heapq.heappush(heap, (g[new] + h(nk), h(nk), next(tick), new))
    result["nearest"] = tuple(_clean(v) for v in at(nearest))
    return done("no path")


def route_many(
    requests, obstacles=(), step: float = 1.0, keep_away=(), max_seconds_total: float = 300.0, **options
) -> dict:
    """Routes each request ({"name", "start", "goal"}, optionally its own "clearance" and "separation") in turn,
    keeping later routes clear of earlier ones; if any fails, routes once more with the first failure first and
    keeps whichever attempt placed more routes.

    Returns routes (by name), order, failed and retried.
    """
    deadline = time.monotonic() + max_seconds_total
    by_name = {str(r.get("name", n)): r for n, r in enumerate(requests, start=1)}

    def attempt(order: list) -> dict:
        placed, results = [list(p) for p in keep_away or ()], {}
        for key in order:
            req = by_name[key]
            opts = dict(options)
            for field in ("clearance", "separation"):
                if field in req:
                    opts[field] = req[field]
            opts["max_seconds"] = max(0.1, min(opts.get("max_seconds", 60.0), deadline - time.monotonic()))
            res = route(req["start"], req["goal"], obstacles, step, keep_away=placed, name=key, _quiet=True, **opts)
            results[key] = res
            if res["found"]:
                placed.append(res["path"])
        return results

    order = list(by_name)
    results = attempt(order)
    failed = [k for k in order if not results[k]["found"]]
    retried = False
    if failed and time.monotonic() < deadline:
        again_order = [failed[0]] + [k for k in order if k != failed[0]]
        again = attempt(again_order)
        if sum(r["found"] for r in again.values()) > len(order) - len(failed):
            results, order, retried = again, again_order, True
            failed = [k for k in order if not results[k]["found"]]
    log({"solver": "route_many", "routes": len(order), "failed": failed, "retried": retried})
    return {"routes": results, "order": order, "failed": failed, "retried": retried}


def _nearest_on(point, segments) -> tuple:
    """The point of the axis-aligned `segments` nearest `point` (in run length), and that distance."""
    best, gap = None, math.inf
    for p, q in segments:
        c = tuple(min(max(point[i], min(p[i], q[i])), max(p[i], q[i])) for i in range(3))
        d = sum(abs(point[i] - c[i]) for i in range(3))
        if d < gap - EPS:
            best, gap = c, d
    return best, gap


def _grow(seed, terminals, obstacles, step, keep_away, deadline, options) -> dict:
    """A tree grown from `seed` (one or two terminal indices): each step joins the terminal nearest the tree
    to the nearest point of it."""
    segments, paths, failed, length = [], [], [], 0.0
    first = terminals[seed[0]]
    left = [i for i in range(len(terminals)) if i != seed[0]]
    segments.append((first, first))
    if len(seed) == 2:
        left.remove(seed[1])
        left.insert(0, seed[1])
    while left:
        if len(seed) == 2 and left[0] == seed[1] and not paths:
            i, (point, _) = seed[1], (first, 0)
        else:
            i, (point, _) = min(((i, _nearest_on(terminals[i], segments)) for i in left), key=lambda x: x[1][1])
        left.remove(i)
        seconds = max(0.1, min(options.get("max_seconds", 60.0), deadline - time.monotonic()))
        opts = {k: v for k, v in options.items() if k != "max_seconds"}
        res = route(terminals[i], point, obstacles, step, keep_away=keep_away, max_seconds=seconds, _quiet=True, **opts)
        if not res["found"]:
            failed.append(i)
            continue
        path = [tuple(p) for p in res["path"]]
        segments += list(zip(path, path[1:]))
        paths.append({"terminal": i, "to": list(point), "path": res["path"], "length": res["length"]})
        length += res["length"]
    return {"segments": segments[1:], "paths": paths, "failed": failed, "length": _clean(length)}


def steiner(terminals, obstacles=(), step: float = 1.0, keep_away=(), max_seconds_total: float = 120.0, **options):
    """One orthogonal tree joining every terminal (a header with branches, a cable tray network) with the same
    clearances and costs as `route`: each terminal in turn is routed to the nearest point of the tree so far,
    from a few starting pairs, and the shortest tree that joins the most terminals is kept. Shorter than routing
    each terminal back to one source, because branches share the trunk.

    Returns found, segments ([[p, q], ...]), paths (each terminal's branch and where it joins), length, failed
    (terminal indices not joined) and seed.
    """
    deadline = time.monotonic() + max_seconds_total
    points = [_point(t) for t in terminals]
    if len(points) < 2:
        return {
            "found": False,
            "segments": [],
            "paths": [],
            "length": 0.0,
            "failed": [],
            "seed": [],
            "reason": "fewer than two terminals",
        }
    pairs = sorted(
        itertools.combinations(range(len(points)), 2),
        key=lambda ij: -sum(abs(points[ij[0]][k] - points[ij[1]][k]) for k in range(3)),
    )
    best = None
    for seed in [*pairs[:3], (0,)]:
        if best is not None and time.monotonic() >= deadline:
            break
        tree = _grow(seed, points, obstacles, step, keep_away, deadline, options)
        tree["seed"] = list(seed)
        if best is None or (len(tree["failed"]), tree["length"]) < (len(best["failed"]), best["length"]):
            best = tree
    best["found"] = not best["failed"]
    best["segments"] = [[list(p), list(q)] for p, q in best["segments"]]
    log({"solver": "steiner", "terminals": len(points), "length": best["length"], "failed": best["failed"]})
    return best
