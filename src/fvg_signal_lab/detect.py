"""Find fair value gaps (FVGs) in one-minute bars. See Definitions in the README."""

import numpy as np

MINUTE_NS = 60_000_000_000

FVG_DTYPE = np.dtype([
    ("bar", np.int64),       # index of candle 3; the gap is known at this bar's close
    ("side", np.int32),      # 1 bullish, -1 bearish
    ("bottom", np.float64),
    ("top", np.float64),
])


def find_fvgs(bars: dict[str, np.ndarray]) -> np.ndarray:
    """Return every FVG of 1 tick or more, in bar order.

    `bars` is the output of futures_data_store.query.to_arrays(). Size and time-of-day
    rules belong to the strategy, so they are not applied here.
    """
    high, low = bars["high"], bars["low"]
    ts, session, contract = bars["ts_ns"], bars["session_date"], bars["instrument_id"]

    # Position k compares candle 1 (bar k) with candle 3 (bar k + 2).
    # Timestamps are unique and sorted, so 2 minutes apart means no minute is missing.
    valid = (
        (ts[2:] - ts[:-2] == 2 * MINUTE_NS)
        & (session[2:] == session[:-2])
        & (contract[2:] == contract[:-2])
    )
    bull = valid & (low[2:] > high[:-2])
    bear = valid & (high[2:] < low[:-2])

    i = np.flatnonzero(bull | bear) + 2
    is_bull = bull[i - 2]

    gaps = np.empty(len(i), dtype=FVG_DTYPE)
    gaps["bar"] = i
    gaps["side"] = np.where(is_bull, 1, -1)
    gaps["bottom"] = np.where(is_bull, high[i - 2], high[i])
    gaps["top"] = np.where(is_bull, low[i], low[i - 2])
    return gaps
