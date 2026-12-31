"""Signal selection, stops, targets, rounding and size."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fvg_signal_lab.config import load_config
from fvg_signal_lab.orders import build_orders, select_signals, snap
from fvg_signal_lab.signals import SIGNAL_DTYPE

CONFIG = load_config(Path(__file__).parents[1] / "configs" / "mes_fvg.yaml")


def one_order(side, bottom, top, close, config=CONFIG):
    signals = np.array([(0, side, 0, bottom, top)], dtype=SIGNAL_DTYPE)
    return build_orders({"close": np.array([close])}, signals, config)[0]


def test_worked_example():
    order = one_order(1, 7000.0, 7004.0, 7005.25)
    assert order["stop"] == 6999.50
    assert order["contracts"] == 6      # $28.75 each; 7 would risk $201.25
    assert order["target"] == 7014.0    # 7005.25 + 1.5 * 5.75 = 7013.875, rounded away


def test_worked_example_mirrored():
    order = one_order(-1, 7000.0, 7004.0, 6998.75)
    assert (order["stop"], order["contracts"], order["target"]) == (7004.50, 6, 6990.0)


def test_size_limit_is_inclusive_and_a_wider_stop_is_skipped():
    assert one_order(1, 7000.0, 7039.0, 7039.50)["contracts"] == 1  # 40 points is exactly $200
    assert one_order(1, 7000.0, 7039.0, 7039.75)["contracts"] == 0


def test_dollars_per_point_follow_the_contract():
    assert one_order(1, 7000.0, 7004.0, 7005.25, replace(CONFIG, contract="MNQ"))["contracts"] == 17


def test_snap_direction_and_on_grid_prices():
    price = np.array([7004.875, 7004.875, 7004.75, 7004.75, 7004.75 + 1e-9])
    direction = np.array([1, -1, 1, -1, 1])
    assert snap(price, direction).tolist() == [7005.0, 7004.75, 7004.75, 7004.75, 7004.75]


@pytest.mark.parametrize("day", ["2026-07-21", "2026-12-21"], ids=["EDT", "EST"])
def test_window_is_in_new_york_time(day):
    minutes = ["09:29", "09:30", "10:59", "11:00"]
    ts = [pd.Timestamp(f"{day} {m}", tz="America/New_York").value for m in minutes]
    signals = np.array([(i, 1, 0, 100.0, 103.0) for i in range(4)], dtype=SIGNAL_DTYPE)
    kept = select_signals({"ts_ns": np.array(ts)}, signals, CONFIG)
    assert kept["bar"].tolist() == [1, 2]


def test_minimum_gap_is_inclusive():
    signals = np.array([(0, 1, 0, 100.0, 102.0), (0, 1, 0, 100.0, 101.75)], dtype=SIGNAL_DTYPE)
    ts = pd.Timestamp("2026-12-21 10:00", tz="America/New_York").value
    assert select_signals({"ts_ns": np.array([ts])}, signals, CONFIG)["top"].tolist() == [102.0]


def test_no_signals():
    empty = np.empty(0, dtype=SIGNAL_DTYPE)
    bars = {"ts_ns": np.empty(0, dtype=np.int64), "close": np.empty(0)}
    assert len(build_orders(bars, select_signals(bars, empty, CONFIG), CONFIG)) == 0
