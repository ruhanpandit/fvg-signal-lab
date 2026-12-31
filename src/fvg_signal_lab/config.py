"""Load and validate YAML strategy configs."""

import datetime as dt
import math
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import yaml

TICK_SIZE = 0.25  # the same for all four contracts


@dataclass(frozen=True)
class Contract:
    data_symbol: str  # micros trade off the full-size contract's bars
    dollars_per_point: float


CONTRACTS = {
    "ES": Contract("ES", 50.0),
    "MES": Contract("ES", 5.0),
    "NQ": Contract("NQ", 20.0),
    "MNQ": Contract("NQ", 2.0),
}


class ConfigError(ValueError):
    """A config is invalid. The message lists every problem found."""


@dataclass(frozen=True)
class StrategyConfig:
    contract: str
    start_date: dt.date
    end_date: dt.date  # inclusive
    setup: str  # "fvg" or "ifvg"
    min_gap_points: float
    signal_life_minutes: int
    window_start: str  # ET; the signal candle opens at or after this
    window_end: str  # ET; the signal candle opens before this
    stop_buffer_ticks: int
    target_r: float
    risk_dollars: float
    max_trades_per_day: int
    commission_per_side: float


def _date(value: Any) -> dt.date:
    if isinstance(value, str):
        value = dt.date.fromisoformat(value)
    if type(value) is not dt.date:
        raise ValueError
    return value


def _time(value: Any) -> str:
    if not isinstance(value, str) or len(value) != 5:
        raise ValueError
    return dt.datetime.strptime(value, "%H:%M").strftime("%H:%M")


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError
    return float(value)


def _positive(value: Any) -> float:
    if _number(value) <= 0:
        raise ValueError
    return float(value)


def _not_negative(value: Any) -> float:
    if _number(value) < 0:
        raise ValueError
    return float(value)


def _whole(minimum: int):
    def check(value: Any) -> int:
        if type(value) is not int or value < minimum:
            raise ValueError
        return value
    return check


def _one_of(*allowed: str):
    def check(value: Any) -> str:
        if value not in allowed:
            raise ValueError
        return value
    return check


_TIME_HELP = 'a quoted ET time such as "09:30" (YAML reads an unquoted 11:00 as the number 660)'

# field: (check, what a valid value looks like)
_RULES = {
    "contract": (_one_of(*CONTRACTS), f"one of {', '.join(CONTRACTS)}"),
    "start_date": (_date, "a date such as 2024-01-31"),
    "end_date": (_date, "a date such as 2024-01-31"),
    "setup": (_one_of("fvg", "ifvg"), "fvg or ifvg"),
    "min_gap_points": (_positive, "a number above 0"),
    "signal_life_minutes": (_whole(1), "a whole number, 1 or more"),
    "window_start": (_time, _TIME_HELP),
    "window_end": (_time, _TIME_HELP),
    "stop_buffer_ticks": (_whole(0), "a whole number, 0 or more"),
    "target_r": (_positive, "a number above 0"),
    "risk_dollars": (_positive, "a number above 0"),
    "max_trades_per_day": (_whole(1), "a whole number, 1 or more"),
    "commission_per_side": (_not_negative, "a number, 0 or more"),
}
assert list(_RULES) == [f.name for f in fields(StrategyConfig)]


def parse_config(raw: Any) -> StrategyConfig:
    """Validate a parsed YAML document. Raises ConfigError listing every problem."""
    if not isinstance(raw, dict):
        raise ConfigError("config must be a list of 'name: value' settings")

    problems = [f"{key}: unknown setting" for key in raw if key not in _RULES]
    values = {}
    for name, (check, expected) in _RULES.items():
        if name not in raw:
            problems.append(f"{name}: missing, expected {expected}")
            continue
        try:
            values[name] = check(raw[name])
        except (ValueError, TypeError):
            problems.append(f"{name}: expected {expected}, got {raw[name]!r}")

    for first, last in (("start_date", "end_date"), ("window_start", "window_end")):
        if first in values and last in values:
            ordered = values[first] <= values[last]
            if first == "window_start":
                ordered = values[first] < values[last]
            if not ordered:
                problems.append(f"{last}: must be after {first}")

    if problems:
        raise ConfigError("invalid config:\n  " + "\n  ".join(problems))
    return StrategyConfig(**values)


def load_config(path: str | Path) -> StrategyConfig:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (yaml.YAMLError, ValueError) as error:
        raise ConfigError(f"{path} is not valid YAML: {error}") from error
    return parse_config(raw)
