"""Signal rules, a plain-loop reference, and the lookahead test."""

import os

import numpy as np
import pytest
from futures_data_store.query import get_bars, to_arrays

from fvg_signal_lab.detect import MINUTE_NS, find_fvgs
from fvg_signal_lab.signals import find_signals

SETUPS = ["fvg", "ifvg"]


def make_bars(high, low, close) -> dict[str, np.ndarray]:
    n = len(high)
    return {
        "ts_ns": np.arange(n, dtype=np.int64) * MINUTE_NS,
        "high": np.array(high, dtype=float),
        "low": np.array(low, dtype=float),
        "close": np.array(close, dtype=float),
        "session_date": np.full(n, 20261221, dtype=np.int32),
        "instrument_id": np.ones(n, dtype=np.int64),
    }


def random_bars(n: int, seed: int) -> dict[str, np.ndarray]:
    """A random walk on the tick grid, with missing minutes, a session change and a roll."""
    rng = np.random.default_rng(seed)
    close = 7000 + 0.25 * np.cumsum(rng.integers(-8, 9, n))
    open_ = np.concatenate([[7000.0], close[:-1]])
    bars = make_bars(
        np.maximum(open_, close) + 0.25 * rng.integers(0, 4, n),
        np.minimum(open_, close) - 0.25 * rng.integers(0, 4, n),
        close,
    )
    bars["ts_ns"] = np.cumsum(np.where(rng.random(n) < 0.03, 3, 1)).astype(np.int64) * MINUTE_NS
    bars["session_date"][n // 3:] += 1
    bars["instrument_id"][2 * n // 3:] += 1
    return bars


def from_gap(gaps, bar):
    return gaps[gaps["bar"] == bar]


# Bullish gap from 100 to 103 with candle 3 at bar 2, then the five candles worked by hand.
HIGH = [100, 104, 107, 106, 105, 103.5, 104.5, 104]
LOW = [98, 99, 103, 104, 102, 99, 101, 98]
CLOSE = [99, 103, 106, 105, 102.5, 101, 104, 99]


@pytest.mark.parametrize("setup, bar, side", [("fvg", 6, 1), ("ifvg", 7, -1)])
def test_worked_example(setup, bar, side):
    bars = make_bars(HIGH, LOW, CLOSE)
    signals = find_signals(bars, from_gap(find_fvgs(bars), 2), setup)
    assert signals.tolist() == [(bar, side, 2, 100.0, 103.0)]


@pytest.mark.parametrize("setup, bar, side", [("fvg", 6, -1), ("ifvg", 7, 1)])
def test_worked_example_mirrored(setup, bar, side):
    bars = make_bars(200 - np.array(LOW), 200 - np.array(HIGH), 200 - np.array(CLOSE))
    signals = find_signals(bars, from_gap(find_fvgs(bars), 2), setup)
    assert signals.tolist() == [(bar, side, 2, 97.0, 100.0)]


def test_a_close_past_the_far_edge_ends_the_fvg():
    close = CLOSE.copy()
    close[5] = 99  # bar 5 now closes below the bottom, before the close back out on bar 6
    bars = make_bars(HIGH, LOW, close)
    gap = from_gap(find_fvgs(bars), 2)
    assert len(find_signals(bars, gap, "fvg")) == 0
    assert find_signals(bars, gap, "ifvg")["bar"].tolist() == [5]


@pytest.mark.parametrize("setup, bar", [("fvg", 6), ("ifvg", 7)])
def test_signal_life_limit_is_inclusive(setup, bar):
    bars = make_bars(HIGH, LOW, CLOSE)
    gap = from_gap(find_fvgs(bars), 2)
    assert len(find_signals(bars, gap, setup, life_minutes=bar - 2)) == 1
    assert len(find_signals(bars, gap, setup, life_minutes=bar - 3)) == 0


def test_bad_arguments():
    bars = make_bars(HIGH, LOW, CLOSE)
    with pytest.raises(ValueError, match="setup"):
        find_signals(bars, find_fvgs(bars), "FVG")
    with pytest.raises(ValueError, match="life_minutes"):
        find_signals(bars, find_fvgs(bars), "fvg", life_minutes=0)


def reference_signals(bars, gaps, setup, life=20):
    """The README rules as a plain loop, one gap and one candle at a time."""
    result = []
    for g in gaps:
        bull, dipped = g["side"] == 1, False
        for j in range(g["bar"] + 1, len(bars["ts_ns"])):
            if (
                bars["ts_ns"][j] - bars["ts_ns"][g["bar"]] > life * MINUTE_NS
                or bars["session_date"][j] != bars["session_date"][g["bar"]]
                or bars["instrument_id"][j] != bars["instrument_id"][g["bar"]]
            ):
                break
            close = bars["close"][j]
            dipped |= bars["low"][j] < g["top"] if bull else bars["high"][j] > g["bottom"]
            if close < g["bottom"] if bull else close > g["top"]:
                if setup == "ifvg":
                    result.append((j, -g["side"], g["bar"], g["bottom"], g["top"]))
                break
            if setup == "fvg" and dipped and (close > g["top"] if bull else close < g["bottom"]):
                result.append((j, g["side"], g["bar"], g["bottom"], g["top"]))
                break
    return sorted(result, key=lambda s: (s[0], s[2]))


@pytest.mark.parametrize("setup", SETUPS)
def test_matches_the_plain_loop(setup):
    for seed in range(5):
        bars = random_bars(1500, seed)
        gaps = find_fvgs(bars)
        signals = find_signals(bars, gaps, setup)
        assert len(signals) > 50
        assert signals.tolist() == reference_signals(bars, gaps, setup)


def assert_no_lookahead(bars, setup, cuts):
    """Cutting the data after any bar must not change a gap or signal at or before that bar."""
    gaps = find_fvgs(bars)
    signals = find_signals(bars, gaps, setup)
    assert len(signals) > 0
    for n in cuts:
        cut = {key: values[:n] for key, values in bars.items()}
        cut_gaps = find_fvgs(cut)
        assert cut_gaps.tolist() == gaps[gaps["bar"] < n].tolist()
        assert find_signals(cut, cut_gaps, setup).tolist() == signals[signals["bar"] < n].tolist()


@pytest.mark.parametrize("setup", SETUPS)
def test_no_lookahead_on_random_bars(setup):
    bars = random_bars(600, seed=7)
    assert_no_lookahead(bars, setup, range(len(bars["ts_ns"]) + 1))


@pytest.mark.skipif(not os.environ.get("EDGE_LAB_DATA_DIR"), reason="EDGE_LAB_DATA_DIR is not set")
@pytest.mark.parametrize("setup", SETUPS)
def test_no_lookahead_on_real_bars(setup):
    """Every cut in one full day of ES globex bars."""
    bars = to_arrays(get_bars("ES", "2026-12-10", "2026-12-10", session="globex"))
    assert_no_lookahead(bars, setup, range(len(bars["ts_ns"]) + 1))
