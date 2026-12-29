# Hand labels

`hand_labels.csv` lists every 3-candle wick gap (1 tick or more) that I found by eye on ES 1-minute charts, before the detector was written. Candle 3 opens from 09:30 through 10:59 ET. Times are bar open times in New York.

Prices are written exactly as the chart showed them. The chart only offered ESH27, with older contracts shifted to line up with it, so some sessions need an offset before they are compared with the Databento bars:

| Sessions | Contract in the data | Chart price minus data price |
|---|---|---|
| 2026-12-09, 2026-12-10, 2026-12-11 | ESZ26 | 63.75 |
| 2026-12-21, 2026-12-22 | ESH27 | 0 |

How the offsets were checked: the 09:30 candle of each session, chart against data. Every high and low matched after the offset. Three other prices were 1 tick off: the December 11 open (higher on the chart), and the December 22 open and close (both lower on the chart). Gaps use only highs and lows, so these do not affect a label.

Every label has a time and a direction. Only the first 3 gaps of each session have prices, as a sample check of the gap edges.

If a label and the detector disagree, compare that candle's high and low in both sources first. A label is never changed just to make the test pass.
