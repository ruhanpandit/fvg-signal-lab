"""One position at a time, and a daily trade limit."""

import numpy as np

KEPT, OVERLAP, DAILY_LIMIT = "kept", "overlap", "daily_limit"


def position_status(
    trades: np.ndarray, session_date: np.ndarray, max_trades_per_day: int
) -> np.ndarray:
    """Return a status for each engine trade: kept, overlap or daily_limit.

    A plain loop, because each decision depends on which earlier trades were kept.
    It never looks at a trade's profit.
    """
    status = np.full(len(trades), KEPT, dtype="U11")
    last_exit = -1                # exit bar of the last kept trade
    taken: dict[int, int] = {}    # kept trades per session date

    # Entry order. If two trades enter on one bar, the older gap comes first.
    for k in np.lexsort((trades["order_index"], trades["entry_bar"])):
        entry_bar = trades["entry_bar"][k]
        day = int(session_date[entry_bar])
        # Entries fill at the open and exits later in the bar, so sharing a bar is an overlap.
        if entry_bar <= last_exit:
            status[k] = OVERLAP
        elif taken.get(day, 0) >= max_trades_per_day:
            status[k] = DAILY_LIMIT
        else:
            last_exit = trades["exit_bar"][k]
            taken[day] = taken.get(day, 0) + 1
    return status
