"""Choose which signals to trade, then set their stop, target and size."""

import numpy as np
import pandas as pd

from fvg_signal_lab.config import CONTRACTS, TICK_SIZE, StrategyConfig
from fvg_signal_lab.signals import SIGNAL_DTYPE

ORDER_DTYPE = np.dtype(SIGNAL_DTYPE.descr + [
    ("entry_ref", np.float64),  # signal close, used for sizing; the real fill is the next open
    ("stop", np.float64),
    ("target", np.float64),
    ("contracts", np.int32),    # 0 when a single contract would risk too much
])


def snap(price: np.ndarray, direction: np.ndarray) -> np.ndarray:
    """Round to the tick grid: up where direction is 1, down where it is -1."""
    # The inner round stops float noise from pushing an on-grid price to the next tick.
    ticks = np.round(direction * price / TICK_SIZE, 6)
    return direction * np.ceil(ticks) * TICK_SIZE


def select_signals(
    bars: dict[str, np.ndarray], signals: np.ndarray, config: StrategyConfig
) -> np.ndarray:
    """Keep signals inside the ET window whose gap is large enough."""
    opens = pd.to_datetime(bars["ts_ns"][signals["bar"]], utc=True).tz_convert("America/New_York")
    time = np.asarray(opens.strftime("%H:%M"), dtype=str)
    in_window = (time >= config.window_start) & (time < config.window_end)
    return signals[in_window & (signals["top"] - signals["bottom"] >= config.min_gap_points)]


def build_orders(
    bars: dict[str, np.ndarray], signals: np.ndarray, config: StrategyConfig
) -> np.ndarray:
    """Return one market order per signal. See Orders in the README."""
    orders = np.empty(len(signals), dtype=ORDER_DTYPE)
    for name in SIGNAL_DTYPE.names:
        orders[name] = signals[name]

    side = signals["side"]
    entry = bars["close"][signals["bar"]]
    far_edge = np.where(side == 1, signals["bottom"], signals["top"])
    stop = snap(far_edge - side * config.stop_buffer_ticks * TICK_SIZE, -side)
    risk_points = side * (entry - stop)
    risk_per_contract = risk_points * CONTRACTS[config.contract].dollars_per_point

    orders["entry_ref"] = entry
    orders["stop"] = stop
    orders["target"] = snap(entry + side * config.target_r * risk_points, side)
    orders["contracts"] = np.floor(np.round(config.risk_dollars / risk_per_contract, 6))
    return orders
