"""Detector rules on small synthetic bars."""

import numpy as np
import pytest

from fvg_signal_lab.detect import MINUTE_NS, find_fvgs


def make_bars(high: list[float], low: list[float]) -> dict[str, np.ndarray]:
    n = len(high)
    return {
        "ts_ns": np.arange(n, dtype=np.int64) * MINUTE_NS,
        "high": np.array(high),
        "low": np.array(low),
        "session_date": np.full(n, 20261221, dtype=np.int32),
        "instrument_id": np.ones(n, dtype=np.int64),
    }


def test_bullish_gaps():
    gaps = find_fvgs(make_bars(high=[10, 12, 15, 16], low=[8, 9, 11, 13]))
    assert gaps.tolist() == [(2, 1, 10.0, 11.0), (3, 1, 12.0, 13.0)]


def test_bearish_gap():
    gaps = find_fvgs(make_bars(high=[16, 15, 11], low=[13, 10, 9]))
    assert gaps.tolist() == [(2, -1, 11.0, 13.0)]


def test_one_tick_is_a_gap_but_touching_is_not():
    assert len(find_fvgs(make_bars(high=[10, 12, 15], low=[8, 9, 10.25]))) == 1
    assert len(find_fvgs(make_bars(high=[10, 12, 15], low=[8, 9, 10]))) == 0
    assert len(find_fvgs(make_bars(high=[16, 15, 13], low=[13, 10, 9]))) == 0


@pytest.mark.parametrize("key, value", [
    ("ts_ns", 3 * MINUTE_NS),       # a minute is missing
    ("session_date", 20261222),
    ("instrument_id", 2),
])
def test_candles_must_be_consecutive_in_one_session_and_contract(key, value):
    bars = make_bars(high=[10, 12, 15], low=[8, 9, 11])
    assert len(find_fvgs(bars)) == 1
    bars[key][2] = value
    assert len(find_fvgs(bars)) == 0


@pytest.mark.parametrize("n", [0, 1, 2])
def test_too_few_bars(n):
    assert len(find_fvgs(make_bars(high=[10.0] * n, low=[9.0] * n))) == 0
