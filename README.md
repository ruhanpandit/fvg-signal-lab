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

The **far edge** is the side price reaches last: the bottom of a bullish gap, the top of a bearish one.

| # | Term | Rule | Why |
|---|---|---|---|
| 1 | Bullish FVG | `low[i] > high[i-2]`. Bottom is `high[i-2]`, top is `low[i]`. Equal prices are not a gap. | Price moved up so fast that the wicks of candles 1 and 3 left untraded space between them. |
| 2 | Bearish FVG | `high[i] < low[i-2]`. Bottom is `high[i]`, top is `low[i-2]`. Equal prices are not a gap. | Mirror image of rule 1. |
| 3 | Valid candle triple | Three consecutive minutes, in the same session and the same contract. | A missing minute, an overnight break or a contract roll can leave a price jump that is not an FVG. |
| 4 | Minimum gap size | The detector finds every gap of 1 tick or more. A strategy trades only gaps of at least 2.00 ES points (8 ticks). | I only trade gaps I can see without checking prices. Keeping size out of the detector lets it be tested and tuned separately. |
| 5 | FVG entry signal | After candle 3, price trades at least 1 tick into the gap, then a candle closes back out on the side it came from: above the top (bullish, buy) or below the bottom (bearish, sell). One candle can do both. Enter at market on the next candle. | The close shows the gap held. Waiting for it gives up some price for confirmation. |
| 6 | Invalidation | A candle closes beyond the far edge. A wick beyond it does not count. | A wick can be a brief spike that is rejected. A close shows price was accepted on the other side. |
| 7 | IFVG entry signal | The close that invalidates a gap is the signal, in the opposite direction: a failed bullish gap is a sell, a failed bearish gap is a buy. Enter at market on the next candle, without waiting for a retest. | The gap failed, so the move against it is the trade. The stop sits past the other side of the gap, so a return into it does not end the trade. |
| 8 | Signal life | The signal candle must be 1 to 20 minutes after candle 3. Each gap gives at most one trade per setup type. | My trades are short, so an older one-minute gap is stale. One trade per gap avoids repeated losses on the same idea. |
| 9 | Session window | The signal candle opens from 09:30 through 10:59 ET. Its gap may have formed earlier. | I trade the New York open. A gap from 09:15 is still valid at 09:31. |
| 10 | CE | The midpoint, `(top + bottom) / 2`. Reported, not used for entry. | I enter on closes, not on limit orders at a level. The midpoint can fall between ticks. |

No signal uses a bar after its own close, and its order can first fill on the next bar.

## Orders

| Step | Rule | Why |
|---|---|---|
| Stop | `stop_buffer_ticks` past the far edge for the trade: below the gap for a buy, above it for a sell. Rounded away from entry. | The stop is never inside the gap. Rounding toward entry would shrink the risk without saying so. |
| Risk | Signal close to stop | The size must be chosen before the next bar opens, so the fill is not known yet. |
| Target | `target_r` times the risk. Rounded away from entry. | It is harder to reach, and never pays less than the R asked for. |
| Contracts | As many as fit in `risk_dollars`, rounded down. Zero means no trade. | The dollar risk is a limit. Slippage and commission can still push a loss slightly past it. |

### Where this differs from my trading

- **Targets are a fixed multiple of risk.** Live, I pick a chart level between 1R and 2R. The configs use 1.5R.
- **Stops are 2 ticks past the far edge.** Live, I use the next swing point beyond that edge.
- **Higher-timeframe gaps are left out.** I also use 1-hour and 4-hour gaps from overnight. They need their own lifespan, so this version covers one-minute gaps only.
- **Displacement is not a filter.** A strong candle 2 makes me trust a gap more, but I do not rule out a trade without one.
