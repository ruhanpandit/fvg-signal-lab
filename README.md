# fvg-signal-lab

Turns fair value gap (FVG) and inverse FVG (IFVG) trading rules into tested signals, YAML strategy configs and backtest runs.

## Install

Needs Python 3.11+ and a C++20 compiler (MSVC on Windows, GCC on Linux), because the backtest engine compiles on install.

```
python -m pip install -e ".[dev]"
```

Real-data tests need `EDGE_LAB_DATA_DIR` to point at a futures-data-store data folder. They skip without it.

## Definitions

Bars are one-minute bars, stamped with their open time. Candles 1, 2 and 3 are bars `i-2`, `i-1` and `i`.

| # | Term | Rule | Why |
|---|---|---|---|
| 1 | Bullish FVG | TODO | TODO |
| 2 | Bearish FVG | TODO | TODO |
| 3 | Minimum gap size | TODO | TODO |
| 4 | Valid candle triple | TODO | TODO |
| 5 | Session window | TODO | TODO |
| 6 | CE | TODO | TODO |
| 7 | Invalidation | TODO | TODO |
| 8 | IFVG | TODO | TODO |
| 9 | Order expiry | TODO | TODO |
