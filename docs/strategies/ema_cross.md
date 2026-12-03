# EMA crossover (`ema_cross`)

**Status:** testing
**Code:** `bot/strategy/ema_cross.py`
**Created:** 2026-11-27  **Updated:** 2026-11-27

## Idea and hypothesis
BTC and ETH have long trends; rises and falls last for months. If we hold the coin only when the short moving average is above the long one, we can skip most bear markets and still catch most of the growth.

## Rules
- **Entry:** EMA(close, fast) rose above EMA(close, slow).
- **Exit:** EMA(fast) fell below EMA(slow).
- **Position size:** 100% of capital (decision #16).
- The first `slow` candles are warm-up, no trades. The signal is computed on the closed candle, the trade happens at the next candle's open.

## Parameters
| Parameter | Default | Meaning | What was tried |
|---|---|---|---|
| `fast` | 20 | period of the fast EMA (in candles) | only 20 |
| `slow` | 50 | period of the slow EMA (in candles) | only 50 |

The parameters are "textbook" ones, not tuned. So the train part does not give an advantage yet.

## Results (first series, 2026-11-27, commit 45836bb-dirty)
Test part. Format: strategy / buy & hold (strategy's max drawdown).

| Data | BTC 1h | BTC 4h | BTC 1d | ETH 1h | ETH 4h | ETH 1d |
|---|---|---|---|---|---|---|
| Binance from 2017-08 (test from 2024-02) | ❌ −38% / +18% | ✅ +34% / +17% (−32%) | ✅ +27% / +22% (−41%) | ❌ −61% / −40% | ✅ −15% / −39% (−55%) | ✅ +47% / −36% (−46%) |
| Binance from 2018-01 | ❌ −44% / −12% | ✅ +8% / −14% (−30%) | ✅ −9% / −13% (−40%) | ❌ −68% / −52% | ✅ −36% / −53% (−52%) | ✅ +8% / −53% (−41%) |
| Bybit from 2022-01 | ✅ −41% / −43% | ✅ −10% / −43% (−30%) | ✅ −17% / −42% (−33%) | ❌ −44% / −33% | ✅ −7% / −33% (−52%) | ✅ +60% / −32% (−36%) |

Whole period on Binance (2017-08 → 2026-11), 1d: BTC +3336% versus B&H +1319%, ETH +3560% versus +460%. But these numbers were mostly earned in the train part, so we draw no conclusions from them.

By year (Binance, BTC 4h, strategy / B&H): 2018 −28% / −73%, 2022 −44% / −64%, 2023 +88% / +156%, 2024 +57% / +121%, 2026 +14% / −31%.

### Random 1-year windows (200 windows, full Binance history)
| | BTC 4h | BTC 1d | ETH 4h | ETH 1d |
|---|---|---|---|---|
| Beat B&H in share of windows | 40% | 60% | 52% | 56% |
| Windows in profit | 62% | 70% | 59% | 70% |
| Median return (B&H) | +40% (+40%) | +38% (+40%) | +14% (+7%) | +32% (+10%) |
| Worst window (B&H) | −56% (−78%) | −59% (−76%) | −56% (−86%) | −54% (−85%) |
| Median drawdown (B&H) | −34% (−53%) | −29% (−52%) | −40% (−63%) | −42% (−62%) |

On **yearly** segments the strategy beats B&H in only 40–60% of cases. Its stable advantage is **smaller drawdowns and better worst years**, not return. The variant with a regime filter: see `regime_filters.md`.

## Conclusions
- **On 4h and 1d** the strategy beat buy & hold on the test part in **all 12 cases**: both coins, both timeframes, three data sets (Binance from 2017, Binance from 2018, Bybit). This is the most stable result of the first series.
- **On 1h it does not work:** 700+ trades over the period, about 27% profitable, fees and noise eat the profit. It falls almost everywhere.
- The main source of the advantage is **staying out of bear markets** (2018, 2022, 2026): the drawdown is noticeably smaller than buy & hold's (−30…−55% versus −53…−69% on the test part).
- **In strong bull years the strategy lags** (2020, 2023, 2024): it enters late and exits on corrections. That is normal for trend following.
- "✅" often means "lost less than the market", not "earned". In absolute numbers on the 2024–2026 test part BTC 4h is +34%, ETH 1d +47%, but many cells are negative.
- Drawdowns are still large (−30…−55%). For real money this is hard; the improvement stage needs risk control.

## What to try next
- Tune `fast`/`slow` on the train part with walk-forward verification (stage 4).
- Random 1-year windows: in what share of windows the strategy beats B&H (stage 4).
- A filter against "whipsaw" in a sideways market (for example, a minimum difference between the EMAs).
- A BTC+ETH portfolio at the same time.

## Change history
- 2026-11-27: created, first series of runs (36 runs: 12 on Binance from 2017, 12 on Binance from 2018, 12 on Bybit from 2022; 18 of them are this strategy).
