"""The calc tool: arithmetic on quantities with units, kept as calculation records.

An expression is parsed with `ast` and only numbers, the input names, `pi`, `+ - * / **`, unary signs and a
short list of functions are evaluated; anything else is refused before it runs. Units travel with the values,
so adding feet to amperes is an error and `sqrt` of an area is a length. A result bound to a deliverable is
compared with the number the deliverable shows, to that number's own precision.
"""

import ast
import csv
import io
import json
import math
import re
from dataclasses import dataclass

from ple.requirements import unit_from_header
from ple.units import Quantity, UnitError, convert, difference_unit, format_quantity, parse_quantity, parse_unit

MAX_EXPRESSION_CHARS = 500
MAX_POWER = 10
RELATIVE = 1e-9
_NONE = parse_quantity("1").dim
_TEMPERATURE = parse_unit("K")[1]

_SAME_UNIT = ("sqrt", "abs", "min", "max")
_PLAIN = {
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
}
FUNCTIONS = (*_SAME_UNIT, *_PLAIN)
_PAIR = re.compile(r"^\s*([^=:]+?)\s*[=:]\s*(.+?)\s*$")
_NUMBER = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.(?P<frac>\d+))?(?:[eE](?P<exp>[-+]?\d+))?")


def _plain(value: float) -> Quantity:
    return Quantity(float(value), _NONE)


def _power(node: ast.expr) -> float:
    """The constant exponent of a power, within MAX_POWER."""
    sign = 1.0
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        sign = -1.0 if isinstance(node.op, ast.USub) else 1.0
        node = node.operand
    if not (isinstance(node, ast.Constant) and type(node.value) in (int, float)):
        raise ValueError("a power needs a constant exponent, such as `x ** 2`")
    p = sign * node.value
    if abs(p) > MAX_POWER:
        raise ValueError(f"an exponent may be at most {MAX_POWER} in size")
    return p


_SCALE = (
    "a temperature on the °F or °C scale can only be subtracted from another or have a difference added; give a"
    " temperature difference as `10 delta_F` or `10 delta_C`, or an absolute temperature in R or K"
)

# A value in evaluation: the quantity, and whether it is a temperature on the °F or °C scale.
_Value = tuple[Quantity, bool]


def _call(node: ast.Call, inputs: dict[str, Quantity]) -> _Value:
    if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords:
        raise ValueError(f"calls are limited to {', '.join(FUNCTIONS)}")
    name = node.func.id
    args = [_eval(a, inputs) for a in node.args]
    if name in ("min", "max"):
        if not args:
            raise ValueError(f"{name} needs at least one value")
        scales = {on_scale for _, on_scale in args}
        if len(scales) > 1:
            raise ValueError(_SCALE)
        return (min if name == "min" else max)(q for q, _ in args), scales.pop()
    if len(args) != 1:
        raise ValueError(f"{name} takes one value")
    ((x, on_scale),) = args
    if on_scale:
        raise ValueError(_SCALE)
    if name == "sqrt":
        if x.si < 0:
            raise ValueError("sqrt of a negative value")
        return x**0.5, False
    if name == "abs":
        return abs(x), False
    if x.dim != _NONE:
        raise UnitError(f"{name} needs a plain number or an angle, not a value with units")
    try:
        return _plain(_PLAIN[name](x.si)), False
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{name}: {exc}") from None


def _eval(node: ast.expr, inputs: dict[str, Quantity]) -> _Value:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return _plain(node.value), False
    if isinstance(node, ast.Name):
        if node.id in inputs:
            q = inputs[node.id]
            return q, parse_unit(q.unit)[2] != 0
        if node.id == "pi":
            return _plain(math.pi), False
        known = ", ".join(inputs) or "none"
        raise ValueError(f"unknown name `{node.id}`; inputs: {known}")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value, on_scale = _eval(node.operand, inputs)
        if isinstance(node.op, ast.UAdd):
            return value, on_scale
        if on_scale:
            raise ValueError(_SCALE)
        return -value, False
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Pow):
            (base, on_scale), p = _eval(node.left, inputs), _power(node.right)
            if on_scale:
                raise ValueError(_SCALE)
            if base.si < 0 and p != int(p):
                raise ValueError("a fractional power of a negative value")
            return base**p, False
        (left, ls), (right, rs) = _eval(node.left, inputs), _eval(node.right, inputs)
        if isinstance(node.op, ast.Add):
            if ls and rs:
                raise ValueError(_SCALE)
            return left + right, ls or rs
        if isinstance(node.op, ast.Sub):
            if rs and not ls:
                raise ValueError(_SCALE)
            return left - right, ls and not rs
        if (ls or rs) and isinstance(node.op, (ast.Mult, ast.Div)):
            raise ValueError(_SCALE)
        if isinstance(node.op, ast.Mult):
            return left * right, False
        if isinstance(node.op, ast.Div):
            return left / right, False
    if isinstance(node, ast.Call):
        return _call(node, inputs)
    raise ValueError(f"not allowed in a calculation: {type(node).__name__}")


def _evaluate(expression: str, inputs: dict[str, Quantity]) -> _Value:
    if len(expression) > MAX_EXPRESSION_CHARS:
        raise ValueError(f"the expression is longer than {MAX_EXPRESSION_CHARS} characters")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"not an arithmetic expression: {exc.msg}") from None
    try:
        result, on_scale = _eval(tree.body, inputs)
    except ZeroDivisionError:
        raise ValueError("division by zero") from None
    except OverflowError:
        raise ValueError("the result is too large") from None
    except RecursionError:
        raise ValueError("the expression is nested too deeply") from None
    if isinstance(result.si, complex) or not math.isfinite(result.si):
        raise ValueError("the result is not a finite number")
    return result, on_scale


def evaluate(expression: str, inputs: dict[str, Quantity]) -> Quantity:
    """The value of `expression` over `inputs`; raises ValueError or UnitError when it cannot be computed. A
    temperature on the °F or °C scale may only be subtracted from another or have a difference added."""
    return _evaluate(expression, inputs)[0]


@dataclass
class Calc:
    id: str
    label: str
    expression: str
    inputs: dict[str, str]  # each name's value as given
    result: Quantity
    unit: str
    source: str = ""
    where: str = ""
    difference: bool = False  # a temperature difference, shown in delta_F or delta_C rather than on a scale


def _inputs(value) -> dict[str, str]:
    """The inputs a tool call gives: an object, a JSON object in a string, or a list of `name = value`."""
    if value is None or value == "":
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise ValueError('inputs must be an object such as {"L": "250 ft"}') from None
    if isinstance(value, list):
        pairs = {}
        for item in value:
            if not (m := _PAIR.match(str(item))):
                raise ValueError(f"inputs must read `name = value`, not `{item}`")
            pairs[m.group(1)] = m.group(2)
        return pairs
    if not isinstance(value, dict):
        raise TypeError('inputs must be an object such as {"L": "250 ft"}')
    return {str(k).strip(): ("" if v is None else str(v).strip()) for k, v in value.items()}


def _half_step(raw: str) -> float | None:
    """Half a unit of the last digit `raw` shows, in its own unit, or None when `raw` shows no number."""
    m = _NUMBER.match(raw.strip().lstrip("$"))
    if not m or not re.search(r"\d", m.group(0)):
        return None
    decimals = len(m.group("frac") or "")
    exponent = int(m.group("exp") or 0)
    try:
        return 0.5 * 10.0 ** (exponent - decimals)
    except OverflowError:
        return None


class Calculations:
    """One trial's calculation records, with ids K1, K2, ... in call order."""

    def __init__(self):
        self._items: list[Calc] = []

    def items(self) -> list[Calc]:
        return list(self._items)

    def run(self, args: dict) -> str:
        """Computes one calculation and keeps it; returns the reply for the model."""
        label = str(args.get("label") or "").strip()
        expression = str(args.get("expression") or "").strip()
        if not label:
            return "error: label is required"
        if not expression:
            return "error: expression is required"
        try:
            given = _inputs(args.get("inputs"))
        except (ValueError, TypeError) as exc:
            return f"error: {exc}"
        if bad := [n for n in given if not n.isidentifier() or n.startswith("_") or n in FUNCTIONS or n == "pi"]:
            return f"error: input names must be plain names such as L or I_load, not {', '.join(bad)}"
        values = {}
        for name, raw in given.items():
            try:
                values[name] = parse_quantity(raw)
            except UnitError as exc:
                return f"error: input {name}: {exc}"
        try:
            result, on_scale = _evaluate(expression, values)
        except (ValueError, UnitError) as exc:
            return f"error: {exc}"
        unit = str(args.get("unit") or "").strip()
        if not unit and result.dim != _NONE:
            return "error: give the unit for the result"
        difference = result.dim == _TEMPERATURE and not on_scale
        try:
            if difference:
                unit = difference_unit(unit)
            shown = format_quantity(result, unit)
        except UnitError as exc:
            return f"error: {exc}"
        calc = Calc(
            f"K{len(self._items) + 1}",
            label,
            expression,
            given,
            result,
            unit,
            str(args.get("source") or "").strip(),
            str(args.get("where") or "").strip(),
            difference,
        )
        self._items.append(calc)
        basis = "; ".join([expression, ", ".join(f"{n} = {v}" for n, v in given.items())]) if given else expression
        return f"{calc.id} {label} = {shown}  [{basis}]"

    def key_results(self, most: int = 12) -> str:
        """`Key results:` and, for each place in a deliverable, the latest calculation bound there, with its value
        as recorded; empty when none is bound."""
        latest = {}  # where -> the latest calculation bound there
        for c in self._items:
            if c.where:
                latest[c.where] = c
        bound = list(latest.values())
        if not bound:
            return ""
        lines = [f"- {c.id} {c.label} = {format_quantity(c.result, c.unit)} ({c.where})" for c in bound[:most]]
        if len(bound) > most:
            lines.append(f"- and {len(bound) - most} more")
        return "\n".join(["Key results:", *lines])

    def sheet(self, ids: list[str] | None = None, fmt: str = "md") -> str:
        """The calculations (all, or those `ids` names) as a calc sheet: id, description, formula, inputs, the clause
        or formula it follows, and result, as a Markdown table or CSV; empty when none is selected."""
        wanted = {i.strip().upper() for i in ids} if ids else None
        rows = [
            [
                c.id,
                c.label,
                c.expression,
                ", ".join(f"{n} = {v}" for n, v in c.inputs.items()),
                c.source,
                format_quantity(c.result, c.unit),
            ]
            for c in self._items
            if wanted is None or c.id in wanted
        ]
        if not rows:
            return ""
        if fmt == "csv":
            out = io.StringIO()
            writer = csv.writer(out, lineterminator="\n")
            writer.writerows([["id", "calculation", "formula", "inputs", "reference", "result"], *rows])
            return out.getvalue()
        cell = lambda text: " ".join(str(text).replace("|", "\\|").split())
        lines = ["| ID | Calculation | Formula | Inputs | Reference | Result |", "|---|---|---|---|---|---|"]
        lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
        return "\n".join(lines) + "\n"

    def compare(self, calc: Calc, raw: str, header: str = "") -> str | None:
        """None when the issued `raw` value matches `calc` to the precision it shows, else the finding. A bare
        number takes the unit `header` states when it fits, else the calculation's unit."""
        raw = str(raw).strip()
        mismatch = f"{calc.id} {calc.label} = {format_quantity(calc.result, calc.unit)} but {calc.where} shows {raw}"
        unit = unit_from_header(header) or calc.unit
        if parse_unit(unit)[1] != calc.result.dim:
            unit = calc.unit
        try:
            issued = parse_quantity(raw, unit)
            step = _half_step(raw)
            shown_unit = issued.unit
            value = convert(issued, shown_unit)
            expected = convert(calc.result, difference_unit(shown_unit) if calc.difference else shown_unit)
        except UnitError:
            return mismatch
        if step is None:
            return mismatch
        slack = step + RELATIVE * max(abs(value), abs(expected))
        return None if abs(value - expected) <= slack else mismatch
