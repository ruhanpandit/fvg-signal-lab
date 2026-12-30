"""Turn FVGs into entry signals. See Definitions 5 to 8 in the README."""

from typing import Literal

import numpy as np

from fvg_signal_lab.detect import MINUTE_NS

Setup = Literal["fvg", "ifvg"]

SIGNAL_DTYPE = np.dtype([
    ("bar", np.int64),       # signal candle; an order can first fill on the next bar
    ("side", np.int32),      # trade direction: 1 buy, -1 sell
    ("gap_bar", np.int64),   # candle 3 of the gap
    ("bottom", np.float64),
    ("top", np.float64),
])


def find_signals(
    bars: dict[str, np.ndarray], gaps: np.ndarray, setup: Setup, life_minutes: int = 20
) -> np.ndarray:
    """Return at most one signal per gap, in signal-bar order.

    "fvg": price trades into the gap, then a candle closes back out the way it came.
    "ifvg": a candle closes beyond the far edge, which is a trade against the gap.
    """
    if setup not in ("fvg", "ifvg"):
        raise ValueError(f"setup must be 'fvg' or 'ifvg', got {setup!r}")
    if life_minutes < 1:
        raise ValueError(f"life_minutes must be at least 1, got {life_minutes}")
    if len(gaps) == 0:
        return np.empty(0, dtype=SIGNAL_DTYPE)

    ts, session, contract = bars["ts_ns"], bars["session_date"], bars["instrument_id"]

    # One row per gap, one column per bar after candle 3.
    start = gaps["bar"][:, None]
    after = start + np.arange(1, life_minutes + 1)
    in_data = after < len(ts)
    after = np.minimum(after, len(ts) - 1)
    alive = (
        in_data
        & (ts[after] - ts[start] <= life_minutes * MINUTE_NS)
        & (session[after] == session[start])
        & (contract[after] == contract[start])
    )

    bull = gaps["side"][:, None] == 1
    bottom, top = gaps["bottom"][:, None], gaps["top"][:, None]
    low, high, close = bars["low"][after], bars["high"][after], bars["close"][after]

    dips = np.where(bull, low < top, high > bottom)
    out = np.where(bull, close > top, close < bottom)
    broken = alive & np.where(bull, close < bottom, close > top)

    if setup == "ifvg":
        hit = broken
        side = -gaps["side"]
    else:
        dipped = np.logical_or.accumulate(dips, axis=1)
        dead = np.logical_or.accumulate(broken, axis=1)
        hit = alive & dipped & out & ~dead
        side = gaps["side"]

    found = np.flatnonzero(hit.any(axis=1))
    signals = np.empty(len(found), dtype=SIGNAL_DTYPE)
    signals["bar"] = after[found, hit[found].argmax(axis=1)]  # argmax: first True in the row
    signals["side"] = side[found]
    signals["gap_bar"] = gaps["bar"][found]
    signals["bottom"] = gaps["bottom"][found]
    signals["top"] = gaps["top"][found]
    return signals[np.argsort(signals["bar"], kind="stable")]
