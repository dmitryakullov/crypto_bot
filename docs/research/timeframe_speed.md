# Timeframe or speed? The champion on 1h, 2h and 4h

**Date:** 2026-11-27  **Data:** Binance 1h, 4h (2h built from 1h), BTC and ETH from 2017-08-17
**Script:** `docs/research/timeframe_speed.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; does not change the champion.

## The user's questions
- Can we trade on 30m/15m, if fees do not pay off, — with leverage?
- Does it make sense to download 2h candles?

## Leverage does not solve the fee problem
A fee is a percentage of the trade size: with leverage ×N it is also ×N. Leverage multiplies profit, loss and fees equally; if fees eat the gain without leverage, with leverage the losses only come faster (plus funding and liquidation risk). Only a **lower fee rate** helps (for example, limit orders on futures) — that is the idea of #30.

## Method
- Champion parameters (#22): BTC 20/150 + MA150, ETH 10/150 + MA200 (averages in 4h candles, the filter is the daily MA of BTC).
- On 2h and 1h — two variants: **the same number of candles** (the strategy is 2 / 4 times faster in time) and **the same speed in time** (×2 candles on 2h, ×4 on 1h).
- 2h candles: two hourly ones → one (open of the first, close of the second, max/min, sum of volumes), full ones only.
- Each variant with the usual fees (0.1% + 0.05%) and without them.

## Results (with the usual fees; without fees — in the script output)
| Coin | Candles | Parameters | Trades | Sharpe, full period | Test part: Sharpe / return |
|---|---|---|---|---|---|
| BTC | 4h | 20/150 (champion) | 68 | 0.98 | 0.84 / +72% |
| BTC | 2h | 20/150 (same candles) | 109 | 0.99 | 0.50 / +31% |
| BTC | 2h | 40/300 (same speed) | 68 | 0.98 | 0.88 / +77% |
| BTC | 1h | 20/150 (same candles) | 214 | 0.92 | 0.37 / +19% |
| BTC | 1h | 80/600 (same speed) | 65 | 1.02 | 0.93 / +85% |
| ETH | 4h | 10/150 (champion) | 66 | 1.06 | 0.86 / +97% |
| ETH | 2h | 10/150 | 149 | 0.92 | 0.46 / +32% |
| ETH | 2h | 20/300 | 69 | 1.03 | 0.85 / +96% |
| ETH | 1h | 10/150 | 314 | 0.65 | 0.06 / −11% |
| ETH | 1h | 40/600 | 68 | 1.04 | 0.90 / +106% |

## Conclusions
1. **What matters is not the timeframe but the strategy's speed in time.** With recalculated parameters (the same length of averages in time) 1h, 2h and 4h give almost the same thing: the same number of trades (65–69), close Sharpe and return.
2. **"On small candles fees eat the gain" is true only for parameters that are too fast** (the same candle counts): there are 2–5 times more trades, and on the test part the result falls to the buy & hold level and below. Without fees they have a "raw" gain (BTC 1h 20/150 — Sharpe 1.13), but costs eat it.
3. **Small candles with recalculated parameters are slightly better on the test part** (BTC: 0.84 → 0.88 on 2h → 0.93 on 1h — the bot reacts to a reversal earlier), but the difference is within noise; for ETH on 2h/1h the drawdown is larger (−54…−58% against −50%).
4. **One more confirmation of the champion's robustness:** on three timeframes at the same speed the result is almost identical — overfitting to a specific chart does not behave like that.
5. **In practice:** we do not download 2h (and they can be built from 1h if needed); 30m/15m are not needed — with recalculated parameters it is the same strategy with the same trades, only more data and more sensitivity to "spikes"; we do not use leverage (#3). We stay on 4h.

## Limitations
- Only BTC/ETH, Binance data; on Bybit candle wicks sometimes differ, on small candles this is more noticeable.
- "Same speed" means recalculating the length of the averages; the filter (daily MA) is the same in all variants.
