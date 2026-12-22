"""Quantities with units: parsing, conversion, arithmetic and display, for the units engineering documents use.

A quantity keeps its magnitude in SI base units and its dimension as exponents over DIMS. Unit names are listed
explicitly, without generic prefixes, so `m` stays a metre and `mm` a millimetre. US practice settles the
ambiguous names: `lb` is pound-force and `lbm` pound-mass; `ton` is the refrigeration ton and `t` the metric
tonne; `F` or `C` alone is a temperature. A temperature inside a compound unit (`BTU/h·°F`) is a difference, and
`delta_F` (`ΔF`) and `delta_C` (`ΔC`) name a difference alone.
`dB` and `pH` convert only to themselves, and lumens count as dimensionless, so lux and foot-candles convert.
"""

import functools
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

DIMS = ("m", "kg", "s", "A", "K", "USD", "dB", "pH")


class UnitError(ValueError):
    """A unit that is unknown, malformed, or of the wrong dimension for the operation."""


def _dim(**exps: int) -> tuple[int, ...]:
    return tuple(exps.get(name, 0) for name in DIMS)


_NONE = _dim()
_L, _M, _T, _I, _TH = _dim(m=1), _dim(kg=1), _dim(s=1), _dim(A=1), _dim(K=1)


def _mul(a: tuple[int, ...], b: tuple[int, ...], k: int = 1) -> tuple[int, ...]:
    return tuple(x + k * y for x, y in zip(a, b, strict=True))


def _pow(a: tuple[int, ...], p: int) -> tuple[int, ...]:
    return tuple(x * p for x in a)


_FORCE = _dim(kg=1, m=1, s=-2)
_PRESSURE = _dim(kg=1, m=-1, s=-2)
_ENERGY = _dim(kg=1, m=2, s=-2)
_POWER = _dim(kg=1, m=2, s=-3)
_VOLT = _dim(kg=1, m=2, s=-3, A=-1)
_OHM = _dim(kg=1, m=2, s=-3, A=-2)

FT = 0.3048
IN = 0.0254
GAL = 3.785411784e-3
LBF = 4.4482216152605
LBM = 0.45359237
BTU = 1055.05585262
WATER_FT = 2989.0669  # pressure of one foot of water at 4 °C
CMIL = math.pi / 4 * (IN / 1000) ** 2

# name: (factor to SI, dimension, offset to SI); offsets apply only when the unit stands alone
_UNITS: dict[str, tuple[float, tuple[int, ...], float]] = {}


def _add(names: str, factor: float, dim: tuple[int, ...], offset: float = 0.0) -> None:
    for name in names.split():
        _UNITS[name] = (factor, dim, offset)


_add("m meter meters metre metres", 1, _L)
_add("mm", 1e-3, _L)
_add("cm", 1e-2, _L)
_add("km", 1e3, _L)
_add("in inch inches", IN, _L)
_add("ft foot feet", FT, _L)
_add("kft", 1000 * FT, _L)
_add("yd yard yards", 3 * FT, _L)
_add("mi mile miles", 1609.344, _L)
_add("mil mils", IN / 1000, _L)
_add("sf SF sqft ft²", FT**2, _pow(_L, 2))
_add("m²", 1, _pow(_L, 2))
_add("in²", IN**2, _pow(_L, 2))
_add("acre acres ac", 4046.8564224, _pow(_L, 2))
_add("ha", 1e4, _pow(_L, 2))
_add("cmil", CMIL, _pow(_L, 2))
_add("kcmil MCM", 1000 * CMIL, _pow(_L, 2))
_add("gal gallon gallons", GAL, _pow(_L, 3))
_add("kgal", 1000 * GAL, _pow(_L, 3))
_add("Mgal MG", 1e6 * GAL, _pow(_L, 3))
_add("L l liter liters litre litres", 1e-3, _pow(_L, 3))
_add("cf CF ft³", FT**3, _pow(_L, 3))
_add("CY cy yd³", (3 * FT) ** 3, _pow(_L, 3))
_add("m³", 1, _pow(_L, 3))
_add("kg", 1, _M)
_add("g", 1e-3, _M)
_add("lbm", LBM, _M)
_add("t tonne tonnes", 1000, _M)
_add("N", 1, _FORCE)
_add("kN", 1e3, _FORCE)
_add("MN", 1e6, _FORCE)
_add("lb lbs lbf", LBF, _FORCE)
_add("kip kips", 1000 * LBF, _FORCE)
_add("plf", LBF / FT, _mul(_FORCE, _L, -1))
_add("klf", 1000 * LBF / FT, _mul(_FORCE, _L, -1))
_add("Pa", 1, _PRESSURE)
_add("kPa", 1e3, _PRESSURE)
_add("MPa", 1e6, _PRESSURE)
_add("GPa", 1e9, _PRESSURE)
_add("bar", 1e5, _PRESSURE)
_add("atm", 101325, _PRESSURE)
_add("psi psig psia", LBF / IN**2, _PRESSURE)
_add("ksi", 1000 * LBF / IN**2, _PRESSURE)
_add("psf", LBF / FT**2, _PRESSURE)
_add("ksf", 1000 * LBF / FT**2, _PRESSURE)
_add("inHg", 3386.389, _PRESSURE)
_add("ftH2O ftwc", WATER_FT, _PRESSURE)
_add("inH2O inwc", WATER_FT / 12, _PRESSURE)
_add("pcf", LBF / FT**3, _mul(_PRESSURE, _L, -1))
_add("s sec secs second seconds", 1, _T)
_add("min mins minute minutes", 60, _T)
_add("h hr hrs hour hours", 3600, _T)
_add("day days", 86400, _T)
_add("week weeks wk", 7 * 86400, _T)
_add("yr yrs year years", 365 * 86400, _T)
_add("Hz", 1, _pow(_T, -1))
_add("gpm GPM", GAL / 60, _mul(_pow(_L, 3), _T, -1))
_add("gph", GAL / 3600, _mul(_pow(_L, 3), _T, -1))
_add("mgd MGD", 1e6 * GAL / 86400, _mul(_pow(_L, 3), _T, -1))
_add("cfm CFM", FT**3 / 60, _mul(_pow(_L, 3), _T, -1))
_add("cfs", FT**3, _mul(_pow(_L, 3), _T, -1))
_add("mph", 1609.344 / 3600, _mul(_L, _T, -1))
_add("fps", FT, _mul(_L, _T, -1))
_add("fpm", FT / 60, _mul(_L, _T, -1))
_add("K", 1, _TH)
_add("R", 5 / 9, _TH)
_add("°C degC C", 1, _TH, 273.15)
_add("°F degF F", 5 / 9, _TH, 459.67 * 5 / 9)
_add("delta_F ΔF Δ°F", 5 / 9, _TH)
_add("delta_C ΔC Δ°C", 1, _TH)
_add("J", 1, _ENERGY)
_add("kJ", 1e3, _ENERGY)
_add("MJ", 1e6, _ENERGY)
_add("Wh", 3600, _ENERGY)
_add("kWh", 3.6e6, _ENERGY)
_add("MWh", 3.6e9, _ENERGY)
_add("GWh", 3.6e12, _ENERGY)
_add("BTU Btu btu", BTU, _ENERGY)
_add("MMBTU MMBtu", 1e6 * BTU, _ENERGY)
_add("therm therms", 1e5 * BTU, _ENERGY)
_add("W VA VAR var", 1, _POWER)
_add("kW kVA kVAR kvar", 1e3, _POWER)
_add("MW MVA MVAR", 1e6, _POWER)
_add("hp HP", 745.69987158227, _POWER)
_add("BTUH Btuh", BTU / 3600, _POWER)
_add("MBH", 1000 * BTU / 3600, _POWER)
_add("ton tons TR", 12000 * BTU / 3600, _POWER)
_add("V volt volts", 1, _VOLT)
_add("kV", 1e3, _VOLT)
_add("mV", 1e-3, _VOLT)
_add("A amp amps", 1, _I)
_add("kA", 1e3, _I)
_add("mA", 1e-3, _I)
_add("ohm ohms Ω", 1, _OHM)
_add("kohm kΩ", 1e3, _OHM)
_add("mohm mΩ", 1e-3, _OHM)
_add("lux lx", 1, _pow(_L, -2))
_add("fc", 1 / FT**2, _pow(_L, -2))
_add("USD usd $ dollars", 1, _dim(USD=1))
_add("% pct percent", 0.01, _NONE)
_add("ppm", 1e-6, _NONE)
_add("ratio", 1, _NONE)
_add("deg degrees °", math.pi / 180, _NONE)
_add("rad", 1, _NONE)
_add("dB dBA", 1, _dim(dB=1))
_add("pH", 1, _dim(pH=1))

_LOWER: dict[str, str] = {}
for _name in _UNITS:
    _LOWER.setdefault(_name.lower(), _name)
_AMBIGUOUS = {k for k in _LOWER if sum(1 for n in _UNITS if n.lower() == k) > 1}

# names with spaces or dots, rewritten to single atoms before the unit is split
_PHRASES = [
    (
        re.compile(r"\b(ft|feet)\.?\s*(of\s+)?(w\.?\s*c\.?|wc|water(\s+column)?|h2o)(?=$|[\s/*·^)-])", re.IGNORECASE),
        "ftH2O",
    ),
    (
        re.compile(
            r"\b(in|inch|inches)\.?\s*(of\s+)?(w\.?\s*c\.?|wc|water(\s+column)?|h2o)(?=$|[\s/*·^)-])", re.IGNORECASE
        ),
        "inH2O",
    ),
    (re.compile(r"\bsq\.?\s*ft\b\.?", re.IGNORECASE), "sf"),
    (re.compile(r"\bsq\.?\s*in\b\.?", re.IGNORECASE), "in²"),
    (re.compile(r"\bcu\.?\s*ft\b\.?", re.IGNORECASE), "cf"),
    (re.compile(r"\bcu\.?\s*yd\b\.?", re.IGNORECASE), "CY"),
    (re.compile(r"(?:\bdelta|Δ)\s*(?:°|deg\.?\s*)?F\b"), "delta_F"),
    (re.compile(r"(?:\bdelta|Δ)\s*(?:°|deg\.?\s*)?C\b"), "delta_C"),
    (re.compile(r"\bdeg(rees?)?\.?\s*F\b"), "°F"),
    (re.compile(r"\bdeg(rees?)?\.?\s*C\b"), "°C"),
]
_SUPER = str.maketrans({"²": "^2", "³": "^3", "⁻": "^-", "¹": "1"})
_ATOM = re.compile(r"^(?P<name>[^\^\d]+?)(?:\^?(?P<exp>-?\d+))?$")


@dataclass(frozen=True)
class Quantity:
    """A magnitude in SI base units with its dimension; `unit` is the unit it was written in, for messages."""

    si: float
    dim: tuple[int, ...]
    unit: str = field(default="", compare=False)

    def _same(self, other: "Quantity", op: str) -> None:
        if self.dim != other.dim:
            raise UnitError(f"cannot {op} {_describe(self)} and {_describe(other)}")

    def __add__(self, other: "Quantity") -> "Quantity":
        other = _as_quantity(other)
        self._same(other, "add")
        return Quantity(self.si + other.si, self.dim)

    def __sub__(self, other: "Quantity") -> "Quantity":
        other = _as_quantity(other)
        self._same(other, "subtract")
        return Quantity(self.si - other.si, self.dim)

    def __radd__(self, other: "Quantity") -> "Quantity":
        return _as_quantity(other) + self

    def __rsub__(self, other: "Quantity") -> "Quantity":
        return _as_quantity(other) - self

    def __mul__(self, other: "Quantity | float") -> "Quantity":
        other = _as_quantity(other)
        return Quantity(self.si * other.si, _mul(self.dim, other.dim))

    __rmul__ = __mul__

    def __truediv__(self, other: "Quantity | float") -> "Quantity":
        other = _as_quantity(other)
        if other.si == 0:
            raise ZeroDivisionError("division by zero")
        return Quantity(self.si / other.si, _mul(self.dim, other.dim, -1))

    def __rtruediv__(self, other: float) -> "Quantity":
        return _as_quantity(other) / self

    def __pow__(self, p: float) -> "Quantity":
        dims = [d * p for d in self.dim]
        if any(abs(d - round(d)) > 1e-9 for d in dims):
            raise UnitError(f"{_describe(self)} raised to {p} has a fractional dimension")
        return Quantity(self.si**p, tuple(round(d) for d in dims))

    def __neg__(self) -> "Quantity":
        return Quantity(-self.si, self.dim, self.unit)

    def __abs__(self) -> "Quantity":
        return Quantity(abs(self.si), self.dim, self.unit)

    def __lt__(self, other: "Quantity") -> bool:
        self._same(other, "compare")
        return self.si < other.si

    def __le__(self, other: "Quantity") -> bool:
        self._same(other, "compare")
        return self.si <= other.si

    def __gt__(self, other: "Quantity") -> bool:
        self._same(other, "compare")
        return self.si > other.si

    def __ge__(self, other: "Quantity") -> bool:
        self._same(other, "compare")
        return self.si >= other.si


def _as_quantity(value: "Quantity | float") -> Quantity:
    if isinstance(value, Quantity):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnitError(f"not a quantity: {value!r}")
    return Quantity(float(value), _NONE)


_KINDS = {
    _L: "length",
    _pow(_L, 2): "area",
    _pow(_L, 3): "volume",
    _M: "mass",
    _T: "time",
    _TH: "temperature",
    _FORCE: "force",
    _PRESSURE: "pressure",
    _ENERGY: "energy",
    _POWER: "power",
    _VOLT: "voltage",
    _I: "current",
    _OHM: "resistance",
    _NONE: "dimensionless",
    _dim(USD=1): "money",
    _mul(_pow(_L, 3), _T, -1): "flow",
    _mul(_L, _T, -1): "speed",
}


def _kind(dim: tuple[int, ...]) -> str:
    if dim in _KINDS:
        return _KINDS[dim]
    parts = [f"{n}^{e}" if e != 1 else n for n, e in zip(DIMS, dim, strict=True) if e]
    return "·".join(parts)


def _describe(q: Quantity) -> str:
    return f"{q.unit} ({_kind(q.dim)})" if q.unit else _kind(q.dim)


def _lookup(name: str, text: str) -> tuple[float, tuple[int, ...], float]:
    if name in _UNITS:
        return _UNITS[name]
    bare = name.rstrip(".")
    if bare in _UNITS:
        return _UNITS[bare]
    low = bare.lower()
    if low in _LOWER and low not in _AMBIGUOUS:
        return _UNITS[_LOWER[low]]
    raise UnitError(f"unknown unit {name!r} in {text!r}")


def _atoms(group: str, text: str) -> list[tuple[str, int]]:
    """Splits a product of units (`kip-ft`, `K·m`, `ft2`) into (name, exponent) pairs."""
    group = re.sub(r"\^\s*-", "^~", group)  # keep negative exponents out of the hyphen split
    out = []
    for raw in re.split(r"[\s*·-]+", group):
        if not raw:
            continue
        raw = raw.replace("^~", "^-")
        if raw in _UNITS or raw.rstrip(".") in _UNITS:
            out.append((raw, 1))
            continue
        m = _ATOM.match(raw)
        if not m:
            raise UnitError(f"unknown unit {raw!r} in {text!r}")
        out.append((m.group("name"), int(m.group("exp") or 1)))
    return out


@functools.lru_cache(maxsize=1024)
def parse_unit(text: str) -> tuple[float, tuple[int, ...], float]:
    """(factor, dimension, offset) of a unit expression, so that SI = value × factor + offset; "" is dimensionless.

    `*`, `·`, `-` and spaces multiply; everything after a `/` divides (`W/m·K` is W/(m·K)); `^n`, `²` and `³`
    raise to a power. An offset unit (°C, °F) keeps its offset only when it stands alone.
    """
    s = text.strip()
    if not s:
        return 1.0, _NONE, 0.0
    for pattern, atom in _PHRASES:
        s = pattern.sub(atom, s)
    if s in _UNITS:
        return _UNITS[s]
    s = s.translate(_SUPER)
    groups = [g.strip() for g in s.split("/")]
    if any(not g for g in groups):
        raise UnitError(f"malformed unit {text!r}")
    factor, dim, count, offset = 1.0, _NONE, 0, 0.0
    for i, group in enumerate(groups):
        sign = 1 if i == 0 else -1
        if group in ("1",) and i == 0:
            continue
        for name, exp in _atoms(group, text):
            f, d, off = _lookup(name, text)
            try:
                factor *= f ** (sign * exp)
            except (OverflowError, ZeroDivisionError):
                raise UnitError(f"unit out of range: {text!r}") from None
            dim = _mul(dim, _pow(d, sign * exp))
            count += 1
            offset = off if exp == 1 and sign == 1 else 0.0
    if count != 1:
        offset = 0.0
    if not math.isfinite(factor) or factor == 0:
        raise UnitError(f"unit out of range: {text!r}")
    return factor, dim, offset


def _finite(si: float, text: object) -> float:
    if not math.isfinite(si):
        raise UnitError(f"number out of range: {text!r}")
    return si


def same_scale(a: str, b: str) -> bool:
    """Whether quantities in units `a` and `b` compare as they are: false for two temperature units when either
    is on the °F or °C scale and they differ, since one may be a temperature and the other a difference."""
    fa, da, oa = parse_unit(a)
    fb, db, ob = parse_unit(b)
    if da != _TH or db != _TH or (oa == 0 and ob == 0):
        return True
    return math.isclose(fa, fb) and math.isclose(oa, ob)


def difference_unit(unit: str) -> str:
    """The unit naming a difference on `unit`'s scale: `delta_F` for °F, `delta_C` for °C, else `unit`."""
    factor, dim, offset = parse_unit(unit)
    if dim != _TH or offset == 0:
        return unit
    return "delta_F" if math.isclose(factor, 5 / 9) else "delta_C"


_NUMBER = r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?(?:[eE][-+]?\d+)?"
_VALUE = re.compile(rf"^\s*(?P<money>\$)?\s*(?P<num>{_NUMBER})\s*(?P<unit>.*?)\s*$")
_FEET_INCHES = re.compile(
    r"^\s*(?P<sign>[-+])?\s*(?P<ft>\d+(?:\.\d+)?)\s*(?:'|ft\.?|feet|foot)\s*-?\s*"
    r"(?P<inch>\d+(?:\.\d+)?)\s*(?:\"|in\.?|inch|inches)\s*$"
)


def parse_quantity(text: "str | int | float", default_unit: str = "") -> Quantity:
    """A quantity from text such as `12.5 ft`, `3'-6"`, `$1,250`, `480V` or `3 %`; a bare number takes
    `default_unit`."""
    if isinstance(text, bool):
        raise UnitError(f"not a quantity: {text!r}")
    if isinstance(text, (int, float)):
        factor, dim, offset = parse_unit(default_unit)
        return Quantity(_finite(float(text) * factor + offset, text), dim, default_unit)
    s = str(text).replace("−", "-").replace("–", "-").strip()
    if m := _FEET_INCHES.match(s):
        feet = float(m.group("ft")) + float(m.group("inch")) / 12
        return Quantity((-feet if m.group("sign") == "-" else feet) * FT, _L, "ft")
    m = _VALUE.match(s)
    num = m.group("num") if m else ""
    if not m or not re.search(r"\d", num):
        raise UnitError(f"not a number with a unit: {text!r}")
    value = float(num.replace(",", ""))
    unit = m.group("unit")
    if m.group("money"):
        if unit and unit not in ("USD", "usd", "dollars"):
            raise UnitError(f"a $ amount with another unit: {text!r}")
        unit = "USD"
    if unit == "'":
        unit = "ft"
    elif unit == '"':
        unit = "in"
    unit = unit or default_unit
    factor, dim, offset = parse_unit(unit)
    return Quantity(_finite(value * factor + offset, text), dim, unit)


def convert(q: Quantity, unit: str) -> float:
    """The value of `q` in `unit`; raises UnitError when the dimensions differ."""
    factor, dim, offset = parse_unit(unit)
    if dim != q.dim:
        target = f"{unit} ({_kind(dim)})" if unit else "a plain number"
        raise UnitError(f"cannot convert {_describe(q)} to {target}")
    return (q.si - offset) / factor


def format_value(value: float, sig: int = 6) -> str:
    """`value` to `sig` significant digits, without trailing zeros or an exponent for everyday magnitudes."""
    if value == 0 or not math.isfinite(value):
        return f"{value:g}"
    text = f"{value:.{sig}g}"
    if "e" in text and 1e-4 <= abs(value) < 1e15:
        digits = max(sig - 1 - math.floor(math.log10(abs(value))), 0)
        text = f"{round(value, digits):.{digits}f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
    return text


def format_quantity(q: Quantity, unit: str, sig: int = 6) -> str:
    """`q` in `unit` for display, such as `7.416 V`."""
    number = format_value(convert(q, unit), sig)
    return f"{number} {unit}" if unit else number


def half_step(shown: str) -> float:
    """Half the last place a written number shows: 0.05 for `2.8`, 0.5 for `25`."""
    try:
        exponent = Decimal(shown.replace(",", "")).as_tuple().exponent
    except InvalidOperation:
        return 0.0
    return float(Decimal(10) ** exponent) / 2 if isinstance(exponent, int) else 0.0


def same_as_shown(a: tuple[str, str], b: tuple[str, str], relative: float = 1e-9) -> bool | None:
    """Whether two written amounts, each (number, unit), are the same to the precision the coarser one shows:
    `25 mm` and `1 in` are. None when they cannot be compared (different kinds of quantity, or a unit the
    table does not know)."""
    try:
        qa, qb = parse_quantity(*a), parse_quantity(*b)
        if qa.dim != qb.dim:
            return None
        unit = qa.unit
        va, vb = convert(qa, unit), convert(qb, unit)
        ratio = abs(convert(parse_quantity("1", qb.unit), unit)) if qb.unit != unit else 1.0
    except (UnitError, ValueError, ArithmeticError):
        return None
    slack = max(half_step(a[0]), half_step(b[0]) * ratio) + relative * max(abs(va), abs(vb))
    return abs(va - vb) <= slack
