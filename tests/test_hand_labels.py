"""The detector must match gaps labeled by hand from charts. See tests/data/README.md."""

import os
from pathlib import Path

import pandas as pd
import pytest
from futures_data_store.query import get_bars, to_arrays

from fvg_signal_lab.detect import find_fvgs

LABELS = pd.read_csv(Path(__file__).parent / "data" / "hand_labels.csv")
# Chart price minus data price, for sessions where the chart shifted an older contract.
CHART_OFFSET = {"2026-12-09": 63.75, "2026-12-10": 63.75, "2026-12-11": 63.75}
# Gaps on the chart that are not in the data, because the two feeds differ by 1 tick.
FEED_DIFFERENCES = {("2026-12-11", "10:02", "bull")}

pytestmark = pytest.mark.skipif(
    not os.environ.get("EDGE_LAB_DATA_DIR"), reason="EDGE_LAB_DATA_DIR is not set"
)


def detect(session: str) -> dict[tuple[str, str], tuple[float, float]]:
    """Map (candle 3 open in ET, direction) to (bottom, top) for the 09:30 to 10:59 window."""
    bars = to_arrays(get_bars("ES", session, session, session="globex"))
    gaps = find_fvgs(bars)
    times = pd.to_datetime(bars["ts_ns"][gaps["bar"]], utc=True).tz_convert("America/New_York")
    return {
        (t, "bull" if g["side"] == 1 else "bear"): (float(g["bottom"]), float(g["top"]))
        for t, g in zip(times.strftime("%H:%M"), gaps, strict=True)
        if "09:30" <= t <= "10:59"
    }


@pytest.mark.parametrize("session", sorted(LABELS["session"].unique()))
def test_times_and_directions_match(session):
    labels = LABELS[LABELS["session"] == session]
    expected = set(zip(labels["candle3_open_et"], labels["direction"], strict=True))
    expected -= {(t, side) for day, t, side in FEED_DIFFERENCES if day == session}
    found = set(detect(session))
    assert sorted(found - expected) == [], "found by the detector, not labeled"
    assert sorted(expected - found) == [], "labeled, not found by the detector"


@pytest.mark.parametrize("session", sorted(LABELS["session"].unique()))
def test_sample_prices_match(session):
    found = detect(session)
    offset = CHART_OFFSET.get(session, 0.0)
    priced = LABELS[LABELS["session"] == session].dropna()
    assert len(priced) >= 3
    for row in priced.itertuples():
        expected = (row.bottom - offset, row.top - offset)
        assert found.get((row.candle3_open_et, row.direction)) == expected, row
