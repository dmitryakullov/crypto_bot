# Champion stress test: mirrored and time-reversed bitcoin

**Date:** 2026-11-27  **Data:** BTC/USDT 4h Binance from 2017-08-17
**Script:** `docs/research/mirror_test.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; does not change the champion.

## The user's idea
Flip the bitcoin chart (from future to past, or as a mirror), train on it and test on the normal one; or train on the normal and the flipped ones together.

## Why this is not an independent test
The flipped chart consists of **the very same moves** of BTC, just in a different order or with a different sign: a model trained on it has already "seen" all the crashes and rallies. So "trained on the flipped one → tested on the normal one" is not an honest test but a **stress test**: does the strategy depend on BTC's overall growth and on the shape of its moves. Flipping adds no new independent events.

## How we counted
- **Mirror (1/price):** every rise becomes a fall by the same percentage — like a short on the normal chart.
- **Time backwards:** the same returns in reverse order; the 2017–2026 rise turns into a fall, and the asymmetry changes: in real crypto **growth is long, crashes are fast**, in the reversed one — the opposite.
- Candles are built from closes (open = previous close); the MA filter uses the daily series transformed in the same way. The `ema_cross_ma200` grid (36 variants), fees as in the config.

## Results (whole period)
| Chart | Buy & hold | Median of 36 variants: Sharpe / return / drawdown | Champion 20/150 + MA150 |
|---|---|---|---|
| normal | +1290%, Sharpe 0.76, drawdown −84% | 0.96 / +1118% / −47% | 0.98 / +1314% / −44% |
| **mirror 1/price** | **−93%**, Sharpe −0.08, drawdown −98% | **0.39 / +101%** / −56% | 0.42 / **+129%** / −58% |
| **time backwards** | −93%, Sharpe −0.08, drawdown −98% | 0.03 / −40% / −72% | 0.11 / −24% / −69% |

The "better/worse" ordering of the variants matches the normal chart only by half (rank correlation +0.49 and +0.48). The best variant on the mirror is 3rd of 36 on the normal one, the best on "time backwards" is 14th.

## Conclusions
1. **The champion does not simply "ride BTC's growth".** On the mirrored chart the market as a whole fell 93%, and a strategy that can only buy earned about +100%: the real crashes became sharp rallies in the mirror — it caught them and sat out the long declines in USDT.
2. **The shape of the moves matters to the champion.** In reversed time (growth in short jerks, long declines) the strategy is around zero: it enters when the jerk is almost over. It works because in real markets **growth is slow and crashes are fast** — the same as in 99 years of stocks (`long_history.md`). If the market starts to "grow in jerks", the strategy will weaken — this is its risk.
3. **As training data the flipped charts give little:** the same events, and the ordering of variants matches only by half. For a simple rule with three parameters, training on "normal + mirrored" makes little sense; for a future ML model such "augmentation" may help avoid learning "the price always grows".

## Limitations
- BTC only; candles are built from closes (the strategy does not use candle wicks).
- The flipped series are not independent of the original.
