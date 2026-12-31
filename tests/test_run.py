"""Position layer, config hash, run folder and command line."""

import json
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from futures_data_store.query import get_bars, to_arrays

from fvg_signal_lab import run as run_module
from fvg_signal_lab.cli import main
from fvg_signal_lab.config import load_config
from fvg_signal_lab.position import position_status
from fvg_signal_lab.run import config_hash, run_on_bars

CONFIG_PATH = Path(__file__).parents[1] / "configs" / "mes_fvg.yaml"
CONFIG = load_config(CONFIG_PATH)
TRADE_DTYPE = [("order_index", np.int64), ("entry_bar", np.int64), ("exit_bar", np.int64)]


def statuses(trades, limit, days=None):
    session = np.zeros(200, dtype=np.int32) if days is None else days
    return position_status(np.array(trades, dtype=TRADE_DTYPE), session, limit).tolist()


# Minutes after 9:30, from the example worked by hand.
A, B, C, D = (0, 5, 20), (1, 11, 14), (2, 20, 28), (3, 35, 50)


def test_worked_example():
    assert statuses([A, B, C, D], limit=9) == ["kept", "overlap", "overlap", "kept"]
    assert statuses([A, B, C, D], limit=1) == ["kept", "overlap", "overlap", "daily_limit"]


def test_status_follows_the_trade_when_rows_are_not_in_entry_order():
    assert statuses([D, C, B, A], limit=9) == ["kept", "overlap", "overlap", "kept"]


def test_daily_limit_resets_on_a_new_session():
    days = np.repeat([1, 2], 100).astype(np.int32)
    assert statuses([(0, 5, 6), (1, 50, 51), (2, 105, 106)], 1, days) == [
        "kept", "daily_limit", "kept"]


def make_bars(ohlc, start="2024-01-10 09:30"):
    o, h, l, c = np.array(ohlc, dtype=float).T.copy()
    n = len(o)
    first = pd.Timestamp(start, tz="America/New_York").value
    return {
        "ts_ns": first + np.arange(n, dtype=np.int64) * 60_000_000_000,
        "open": o, "high": h, "low": l, "close": c,
        "session_date": np.full(n, 20240110, dtype=np.int32),
        "instrument_id": np.ones(n, dtype=np.int64),
    }


# Bullish gap 7000 to 7004 on bar 2; bar 3 dips in and closes at 7005.25.
WINNER = [
    (6998, 7000, 6997, 6999), (6999, 7005, 6999, 7004.5), (7004.5, 7008, 7004, 7007),
    (7007, 7007, 7002, 7005.25), (7005.25, 7006, 7003, 7005), (7005, 7015, 7004, 7014),
    (7014, 7014, 7010, 7012),
]


def test_one_trade_from_bars_to_pnl():
    result = run_on_bars(make_bars(WINNER), CONFIG)
    assert result.setups["status"].tolist() == ["kept"]
    trade = result.trades.iloc[0]
    assert trade["entry_candle_et"] == pd.Timestamp("2024-01-10 09:34", tz="America/New_York")
    assert trade["entry_price"] == 7005.50  # next open plus 1 tick
    assert (trade["stop"], trade["target"], trade["contracts"]) == (6999.50, 7014.0, 6)
    assert trade["exit_reason"] == "target"
    assert trade["pnl"] == pytest.approx(8.5 * 5 * 6 - 2 * 0.62 * 6)


def test_unfilled_and_oversized_setups_are_still_recorded():
    not_filled = run_on_bars(make_bars(WINNER[:4]), CONFIG)
    too_wide = run_on_bars(make_bars(WINNER), replace(CONFIG, risk_dollars=20.0))
    assert not_filled.setups["status"].tolist() == ["not_filled"]
    assert too_wide.setups["status"].tolist() == ["stop_too_wide"]
    assert len(not_filled.trades) == len(too_wide.trades) == 0


def test_order_index_survives_a_skipped_order(monkeypatch):
    """The engine numbers only the orders it was sent, so rows must map back to setups."""
    real = run_module.build_orders

    def with_oversized_first(*args):
        orders = np.repeat(real(*args), 2)
        orders["contracts"][0] = 0
        return orders

    monkeypatch.setattr(run_module, "build_orders", with_oversized_first)
    result = run_on_bars(make_bars(WINNER), CONFIG)
    assert result.setups["status"].tolist() == ["stop_too_wide", "kept"]
    assert result.trades.index.tolist() == [1]


def test_hash_ignores_layout_but_not_values(tmp_path):
    lines = CONFIG_PATH.read_text(encoding="utf-8").splitlines()
    settings = [line.split("#")[0].rstrip() for line in lines if ":" in line.split("#")[0]]
    path = tmp_path / "shuffled.yaml"
    path.write_text("\n".join(reversed(settings)).replace("points: 2.0", "points: 2"))
    assert config_hash(load_config(path)) == config_hash(CONFIG)
    assert config_hash(replace(CONFIG, target_r=2.0)) != config_hash(CONFIG)


def test_hash_is_stable():
    """Week 7 caches by this value, so a change here must be deliberate."""
    assert config_hash(CONFIG) == "917733ad72fb"


def test_cli_reports_a_bad_config(tmp_path, capsys):
    path = tmp_path / "bad.yaml"
    path.write_text(CONFIG_PATH.read_text(encoding="utf-8").replace("MES ", "SPY "))
    assert main(["run", str(path), "--runs-dir", str(tmp_path)]) == 1
    assert "contract: expected one of ES, MES, NQ, MNQ, got 'SPY'" in capsys.readouterr().err
    assert main(["run", str(tmp_path / "missing.yaml")]) == 1


needs_data = pytest.mark.skipif(
    not os.environ.get("EDGE_LAB_DATA_DIR"), reason="EDGE_LAB_DATA_DIR is not set"
)


@needs_data
def test_cli_run_folder_can_be_rerun(tmp_path):
    path = tmp_path / "one_month.yaml"
    path.write_text(
        CONFIG_PATH.read_text(encoding="utf-8")
        .replace("2019-01-01", "2024-10-01").replace("2024-12-30", "2024-10-31")
    )
    assert main(["run", str(path), "--runs-dir", str(tmp_path / "a")]) == 0
    (folder,) = (tmp_path / "a").iterdir()
    assert sorted(p.name for p in folder.iterdir()) == [
        "config.yaml", "meta.json", "setups.csv", "trades.csv"]
    assert json.loads((folder / "meta.json").read_text())["config_hash"] == folder.name

    assert main(["run", str(folder / "config.yaml"), "--runs-dir", str(tmp_path / "b")]) == 0
    for name in ("config.yaml", "meta.json", "setups.csv", "trades.csv"):
        assert (tmp_path / "b" / folder.name / name).read_bytes() == (folder / name).read_bytes()


@needs_data
@pytest.mark.parametrize("setup", ["fvg", "ifvg"])
def test_kept_trades_obey_the_rules_on_real_bars(setup):
    config = replace(CONFIG, setup=setup, max_trades_per_day=2)
    bars = to_arrays(get_bars("ES", "2024-01-01", "2024-12-30", session="globex"))
    trades = run_on_bars(bars, config).trades
    assert len(trades) > 50
    assert trades.groupby("session_date").size().max() <= 2
    entry, exit_ = trades["entry_candle_et"], trades["exit_candle_et"]
    assert (entry.iloc[1:].to_numpy() > exit_.iloc[:-1].to_numpy()).all()
    assert entry.dt.strftime("%H:%M").between("09:31", "11:00").all()
