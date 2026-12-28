"""Pin the parts of the Week 1 and Week 2 packages that this repo relies on."""

import os

import numpy as np
import pandas as pd
import pytest
from backtest_engine import ExitReason, run_engine
from futures_data_store.query import get_bars, to_arrays


def test_store_arrays_feed_the_engine():
    """Synthetic bars go through to_arrays() and straight into run_engine()."""
    bars = pd.DataFrame({
        "ts": pd.date_range("2023-10-03 13:30", periods=4, freq="min", tz="UTC"),
        "open": [100.0, 101.0, 102.0, 103.0],
        "high": [101.0, 102.0, 106.0, 104.0],
        "low": [99.0, 100.0, 101.0, 102.0],
        "close": [101.0, 102.0, 103.0, 103.0],
        "volume": [10, 10, 10, 10],
        "instrument_id": [1, 1, 1, 1],
    })
    a = to_arrays(bars)
    trades = run_engine(
        a["open"], a["high"], a["low"], a["close"], a["session_date"], a["instrument_id"],
        np.array([0], dtype=np.int64),   # signal_bar
        np.array([1], dtype=np.int32),   # side: buy
        np.array([0], dtype=np.int32),   # entry_type: market
        np.array([0.0]),                 # entry_price: ignored for market orders
        np.array([98.0]),                # stop
        np.array([105.0]),               # target
        np.array([1], dtype=np.int32),   # contracts
        0.25, 5.0, 0.62,                 # tick size, dollars per point, commission
    )

    assert len(trades) == 1
    trade = trades[0]
    assert trade["order_index"] == 0
    assert trade["entry_bar"] == 1        # signal on bar 0 fills on bar 1, never bar 0
    assert trade["entry_price"] == 101.25  # next open plus 1 tick
    assert trade["exit_bar"] == 2
    assert trade["exit_reason"] == ExitReason.TARGET


@pytest.mark.skipif(not os.environ.get("EDGE_LAB_DATA_DIR"), reason="EDGE_LAB_DATA_DIR is not set")
def test_globex_bars_cover_the_open_without_missing_minutes():
    """A gap across 9:30 needs the 9:28 and 9:29 bars, which session='rth' drops."""
    a = to_arrays(get_bars("ES", "2023-10-03", "2023-10-03", session="globex"))
    start = pd.Timestamp("2023-10-03 09:28", tz="America/New_York").value
    end = pd.Timestamp("2023-10-03 11:00", tz="America/New_York").value
    window = a["ts_ns"][(a["ts_ns"] >= start) & (a["ts_ns"] < end)]

    assert len(window) == 92
    assert (np.diff(window) == 60_000_000_000).all()
