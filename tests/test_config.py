"""Config loading and error messages."""

import datetime as dt
from pathlib import Path

import pytest
import yaml

from fvg_signal_lab.config import ConfigError, load_config, parse_config

CONFIGS = sorted((Path(__file__).parents[1] / "configs").glob("*.yaml"))


def raw(**changes) -> dict:
    return yaml.safe_load(CONFIGS[0].read_text(encoding="utf-8")) | changes


@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.stem)
def test_shipped_configs_load(path):
    config = load_config(path)
    assert path.stem == f"{config.contract}_{config.setup}".lower()
    assert config.end_date == dt.date(2024, 12, 30)


@pytest.mark.parametrize("name, value", [
    ("contract", "SPY"),
    ("setup", "FVG"),
    ("setup", ["fvg"]),
    ("start_date", "2024-13-01"),
    ("start_date", dt.date(2025, 1, 1)),      # after end_date
    ("window_end", 660),                      # what YAML makes of an unquoted 11:00
    ("window_end", "9:30"),
    ("window_end", "09:30"),                  # same as window_start
    ("min_gap_points", "2"),
    ("target_r", 0),
    ("target_r", float("nan")),
    ("stop_buffer_ticks", 1.5),
    ("max_trades_per_day", True),
    ("risk_dollars", None),
])
def test_bad_value_names_the_setting(name, value):
    with pytest.raises(ConfigError, match=name):
        parse_config(raw(**{name: value}))


def test_every_problem_is_reported_at_once():
    bad = raw(target_r=-1, stop_bufer_ticks=2)
    del bad["stop_buffer_ticks"]
    with pytest.raises(ConfigError) as error:
        parse_config(bad)
    message = str(error.value)
    assert "target_r: expected a number above 0, got -1" in message
    assert "stop_bufer_ticks: unknown setting" in message
    assert "stop_buffer_ticks: missing" in message


@pytest.mark.parametrize("text", ["", "- a\n- b", "a: [1", "start_date: 2024-02-31"])
def test_a_file_that_is_not_a_config(tmp_path, text):
    path = tmp_path / "bad.yaml"
    path.write_text(text)
    with pytest.raises(ConfigError):
        load_config(path)
