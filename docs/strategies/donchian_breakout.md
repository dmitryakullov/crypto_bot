# Donchian channel breakout (`donchian_breakout`)

**Status:** testing
**Code:** `bot/strategy/donchian_breakout.py`
**Created:** 2026-11-27  **Updated:** 2026-11-27

## Idea and hypothesis
If the price closes above the maximum of the last N candles, a new uptrend has begun and it is worth chasing. We exit when the price breaks the minimum of a shorter period: the trend is broken. A classic of the "turtle" traders.

## Rules
- **Entry:** close above the maximum high of the previous `entry_period` candles (the current one is not included).
- **Exit:** close below the minimum low of the previous `exit_period` candles.
- The state is kept between signals.
- **Position size:** 100% of capital (decision #16). The signal is computed on the closed candle, the trade happens at the next candle's open.

## Parameters
| Parameter | Default | Meaning | What was tried |
|---|---|---|---|
| `entry_period` | 20 | entry channel, in candles | only 20 |
| `exit_period` | 10 | exit channel, in candles | only 10 |

## Results (first series, 2026-11-27, commit 45836bb-dirty)
Test part. Format: strategy / buy & hold (strategy's max drawdown).

| Data | BTC 1h | BTC 4h | BTC 1d | ETH 1h | ETH 4h | ETH 1d |
|---|---|---|---|---|---|---|
| Binance from 2017-08 | ❌ −56% / +18% | ❌ −25% / +17% | ✅ +29% / +22% (−38%) | ❌ −53% / −40% | ✅ −34% / −39% (−59%) | ❌ −43% / −36% |
| Binance from 2018-01 | ❌ −60% / −12% | ❌ −33% / −14% | ✅ +4% / −13% (−38%) | ❌ −55% / −52% | ✅ −45% / −53% (−54%) | ✅ −52% / −53% (−57%) |
| Bybit from 2022-01 | ❌ −49% / −43% | ✅ −39% / −43% (−45%) | ✅ −22% / −42% (−38%) | ✅ +1% / −33% (−43%) | ✅ −5% / −33% (−40%) | ❌ −45% / −32% |

Whole period on Binance, 1d: BTC +2928% versus B&H +1319% (drawdown −54% versus −83%), ETH +1169% versus +460%.

## Conclusions
- **Only BTC 1d works consistently:** it beat B&H on the test part on all three data sets, drawdown about −38%.
- On **1h** it loses everywhere (1000+ trades, fees). On **4h and ETH** the results are inconsistent: sometimes better, sometimes worse than the market.
- Compared with `ema_cross` it is weaker almost everywhere, except BTC 1d, where they are close.
- The 20/10 parameters were designed for daily candles; on 4h and 1h these are windows that are too short (20 hours is noise).

## What to try next
- Scale the periods to the timeframe (for example, 20 days = 120 4h candles).
- Parameter tuning with walk-forward (stage 4).
- For now this is the second candidate, the main one is `ema_cross`.

## Change history
- 2026-11-27: created, first series of runs.
