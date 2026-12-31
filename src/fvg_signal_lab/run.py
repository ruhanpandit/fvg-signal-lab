"""Run one strategy config from bars to saved results."""

import hashlib
import json
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from backtest_engine import ExitReason, run_engine
from futures_data_store.query import get_bars, to_arrays

from fvg_signal_lab.config import CONTRACTS, TICK_SIZE, StrategyConfig
from fvg_signal_lab.detect import find_fvgs
from fvg_signal_lab.orders import build_orders, in_window
from fvg_signal_lab.position import KEPT, position_status
from fvg_signal_lab.signals import find_signals

TOO_WIDE, NOT_FILLED = "stop_too_wide", "not_filled"
PACKAGES = ("fvg-signal-lab", "backtest-engine-cpp", "futures-data-store")


@dataclass(frozen=True)
class RunResult:
    setups: pd.DataFrame  # every setup, with a status that says what happened to it
    trades: pd.DataFrame  # kept trades only


def config_hash(config: StrategyConfig) -> str:
    """Hash the validated settings, so key order, comments and 2 vs 2.0 do not matter."""
    text = json.dumps(asdict(config), sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def run_on_bars(bars: dict[str, np.ndarray], config: StrategyConfig) -> RunResult:
    gaps = find_fvgs(bars)
    # Size first: most gaps are tiny, and this makes the signal search about 14 times faster.
    gaps = gaps[gaps["top"] - gaps["bottom"] >= config.min_gap_points]
    signals = find_signals(bars, gaps, config.setup, config.signal_life_minutes)
    orders = build_orders(bars, in_window(bars, signals, config), config)

    sized = np.flatnonzero(orders["contracts"] > 0)
    sent = orders[sized]
    trades = run_engine(
        bars["open"], bars["high"], bars["low"], bars["close"],
        bars["session_date"], bars["instrument_id"],
        np.ascontiguousarray(sent["bar"]),
        np.ascontiguousarray(sent["side"]),
        np.zeros(len(sent), dtype=np.int32),  # market orders
        np.zeros(len(sent)),                  # entry_price is unused for market orders
        np.ascontiguousarray(sent["stop"]),
        np.ascontiguousarray(sent["target"]),
        np.ascontiguousarray(sent["contracts"]),
        TICK_SIZE, CONTRACTS[config.contract].dollars_per_point, config.commission_per_side,
    )
    trade_status = position_status(trades, bars["session_date"], config.max_trades_per_day)

    row = sized[trades["order_index"]]  # engine trade -> row in orders
    status = np.where(orders["contracts"] > 0, NOT_FILLED, TOO_WIDE).astype("U13")
    status[row] = trade_status

    et = pd.to_datetime(bars["ts_ns"], utc=True).tz_convert("America/New_York")
    setups = pd.DataFrame({
        "session_date": bars["session_date"][orders["bar"]],
        "signal_candle_et": et[orders["bar"]],
        "gap_candle3_et": et[orders["gap_bar"]],
        "side": np.where(orders["side"] == 1, "buy", "sell"),
        "gap_bottom": orders["bottom"],
        "gap_top": orders["top"],
        "gap_ce": (orders["bottom"] + orders["top"]) / 2,
        "signal_close": orders["entry_ref"],
        "stop": orders["stop"],
        "target": orders["target"],
        "contracts": orders["contracts"],
        "status": status,
    })
    setups.index.name = "setup"

    kept = trade_status == KEPT
    done = trades[kept]
    results = pd.DataFrame({
        "entry_candle_et": et[done["entry_bar"]],
        "exit_candle_et": et[done["exit_bar"]],
        "entry_price": done["entry_price"],
        "exit_price": done["exit_price"],
        "exit_reason": [ExitReason(r).name.lower() for r in done["exit_reason"]],
        "pnl": done["pnl"],
    }, index=pd.Index(row[kept], name="setup"))
    columns = ["session_date", "side", "stop", "target", "contracts"]
    return RunResult(setups, setups[columns].join(results, how="inner"))


def run(config: StrategyConfig, runs_dir: Path) -> tuple[Path, RunResult]:
    """Load bars, run the config and write runs_dir/<config hash>/."""
    bars_df = get_bars(
        CONTRACTS[config.contract].data_symbol,
        config.start_date.isoformat(), config.end_date.isoformat(), session="globex",
    )
    if bars_df.empty:
        raise ValueError(f"no bars between {config.start_date} and {config.end_date}")
    bars = to_arrays(bars_df)
    result = run_on_bars(bars, config)

    folder = runs_dir / config_hash(config)
    folder.mkdir(parents=True, exist_ok=True)
    meta_path = folder / "meta.json"
    meta_path.unlink(missing_ok=True)
    (folder / "config.yaml").write_text(
        yaml.safe_dump(asdict(config), sort_keys=False), encoding="utf-8", newline="\n"
    )
    result.setups.to_csv(folder / "setups.csv", lineterminator="\n")
    result.trades.to_csv(folder / "trades.csv", lineterminator="\n")
    first, last = pd.to_datetime(bars["ts_ns"][[0, -1]], utc=True)
    meta = {
        "config_hash": config_hash(config),
        "versions": {name: version(name) for name in PACKAGES},
        "first_bar_utc": first.isoformat(),
        "last_bar_utc": last.isoformat(),
        "bars": len(bars["ts_ns"]),
    }
    # Written last: a folder with meta.json is a finished run.
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
    return folder, result
