# Hypothesis: champion entry only at elevated relative volume

**Date:** 2026-11-28  **Script:** `docs/research/rel_volume.py` (the backtest journal is not written)
**Status:** the hypothesis, procedure and criteria were written **before** the calculation. Stage 1 of 2: the aggressive-buy share comes later,
it needs a loader change.

## Idea
"Volume confirms the trend": if the averages crossed at unusually high volume, many participants joined the move
and the trend is more likely to be real; a crossover in a sluggish market is more likely "chop". Unlike ADX (`adx_filter.md`, rejected),
volume is **new information**, it cannot be derived from prices.

Absolute volume is not comparable across years (market growth) and exchanges (Binance ≈ ×3 Bybit), so we use **relative** volume.

## Rule (textbook parameters, fixed before the calculation)
- **Relative volume (RVOL)** = volume over the last day (6 4h candles, including the current closed one) /
  (6 × the average volume of one candle over the previous 20 days = 120 candles before that day).
  A day, not a single candle — to remove the daily rhythm (volume is higher in US hours, `intraday_seasonality.md`).
  Closed candles 0..i only; while there is no average — entry is forbidden.
- **Main variant — "volume at entry", threshold 1.5:** base signal = champion (`ema_cross` × `ma_regime` on daily BTC).
  Enter only on a candle where the base signal is 1 **and** RVOL ≥ 1.5. If the signal is 1 and the volume is ordinary — wait until RVOL reaches
  1.5 (while the signal holds). Exit is as for the champion, volume does not affect the exit. Built the same way as "ADX at entry".
- **For reference (no criteria) — threshold 1.0:** enter only if activity is at least ordinary.

## Checks (the same as for ADX)
1. **Fixed champion parameters** (BTC 20/150 + MA150, ETH 10/150 + MA200), Binance 4h: full period,
   **P1 = 2017-08-17 → 2023-11-28**, test part. Plus trades: count, share of profitable, average profit and loss,
   number of small losses (smaller than −3%).
2. **Walk-forward of the champion procedure** (1095/182, Sharpe, grid fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250})
   without volume and with volume 1.5 (the threshold is not in the grid), BTC and ETH.
3. **Validation coins** (all 24): the same walk-forward.
4. **Bybit 2022-01-01 → end**, BTC and ETH, fixed parameters (RVOL from Bybit volume).

## Criteria (set in advance, as for ADX)
Volume is **accepted as a candidate** (move into `bot/` with tests, consider at the recalculation of ~2027-05) only if all at once:
1. walk-forward: Sharpe higher on **BTC and ETH** by at least 0.05, drawdown worse by no more than 5 pp;
2. P1: Sharpe higher on BTC and ETH;
3. validation coins: walk-forward Sharpe higher on at least 2/3 of the coins;
4. Bybit: Sharpe lower by no more than 0.05 on BTC and ETH.
Otherwise — **rejected**. The window (a day / 20 days) and the threshold 1.5 are not changed after the result. Even if accepted, the champion changes
only after confirmation on paper/demo (#24 item 6).

## Expectation (written in advance)
The chance is higher than for ADX (new information), but most likely the result is mixed: a threshold of 1.5 over a day does not occur that often,
and some entries will shift days later. If there is an effect, it should be visible in the trades: fewer small losses at the same
average profit.

## Limitations
- Crypto exchange volume is in places distorted by fake trades (especially 2017–2019 and small coins).
- In 2022–2023 Binance cancelled fees on BTC pairs: BTC/USDT volume then changed sharply not because of the market. The 20-day RVOL
  adapts to this, but false "spikes" are possible at the transitions.
- In the live bot RVOL can be computed from Bybit candles (volume is there), a second exchange is not needed.

## Results (2026-11-28, after the procedure's commit)
Cross-check: the "no volume" variant gives exactly the same curve as the champion bot.

### 1. Fixed parameters, Binance 4h: Sharpe / drawdown
| | Full period | P1 2017–2023 | Test part | Trades (full period) |
|---|---|---|---|---|
| BTC no volume | 0.98 / −44% | 0.94 / −44% | 0.84 / −22% | 68, profitable 29%, small losses 21 |
| BTC volume ≥ 1.5 | **1.06** / −47% | **1.04** / −47% | **0.87** / −23% | 43, profitable 40%, small losses 11 |
| BTC volume ≥ 1.0 (reference) | 1.05 / −52% | 1.04 / −52% | 0.76 / −22% | 59, profitable 39% |
| ETH no volume | **1.06** / −50% | **1.09** / −50% | 0.86 / −38% | 66, profitable 30%, small losses 19 |
| ETH volume ≥ 1.5 | 0.99 / −47% | 0.78 / −47% | **1.51 / −28%** | 37, profitable 43%, small losses 5 |
| ETH volume ≥ 1.0 (reference) | 1.13 / −46% | 1.10 / −46% | 1.07 / −33% | 54, profitable 37% |

### 4. Bybit 2022 → 2026, fixed parameters
BTC: 1.01 / −22% without volume → 0.97 / −27% with volume. ETH: 0.85 / −38% → **1.24 / −24%**.

### 2–3. Walk-forward of the champion procedure (1095/182): Sharpe / drawdown, no volume → volume ≥ 1.5
| Coin | Without | With volume | | Coin | Without | With volume |
|---|---|---|---|---|---|---|
| **BTC** | 1.18 / −39% | **1.22 / −33%** | | ZEC | 0.87 / −73% | 0.92 / −61% |
| **ETH** | 1.06 / −45% | **1.08 / −43%** | | DASH | 0.18 / −65% | 0.61 / −61% |
| BNB | 1.37 / −51% | 1.28 / −45% | | PAXG | 0.86 / −16% | 0.88 / −13% |
| XRP | 0.77 / −45% | 0.82 / −38% | | DOGE | 0.80 / −56% | 0.80 / −55% |
| LTC | 0.28 / −80% | 0.37 / −55% | | AVAX | 1.02 / −63% | 1.16 / −36% |
| ADA | 0.63 / −55% | 0.66 / −51% | | DOT | 0.34 / −65% | 0.73 / −55% |
| TRX | 0.31 / −60% | 0.65 / −50% | | ATOM | −0.06 / −59% | 0.18 / −49% |
| XLM | 0.52 / −59% | 0.82 / −44% | | NEAR | 1.21 / −76% | 1.73 / −57% |
| ETC | −0.31 / −81% | −0.23 / −76% | | ALGO | 0.22 / −69% | 0.84 / −62% |
| SOL | 1.35 / −33% | 1.43 / −33% | | FIL | −0.05 / −86% | 0.22 / −75% |
| LINK | 0.34 / −61% | 0.60 / −44% | | EOS | 0.01 / −78% | −0.08 / −77% |
| UNI | 0.50 / −72% | 0.82 / −56% | | NEO | 0.44 / −71% | 0.54 / −70% |
| XMR | 0.32 / −23% | −0.01 / −17% | | XTZ | −0.13 / −69% | 0.17 / −56% |

### Criteria (set in advance)
1. Walk-forward better on BTC and ETH by at least 0.05 — **no**: BTC +0.04 (1.18 → 1.22), ETH +0.02 (1.06 → 1.08); the drawdown is smaller on both.
2. P1 better on BTC and ETH — **no**: BTC better (0.94 → 1.04), ETH noticeably worse (1.09 → 0.78).
3. Validation coins: better on **20 of 24** — **yes**.
4. Bybit not worse on BTC and ETH — **yes** (BTC −0.04, ETH +0.39).
- **Result by the protocol: rejected** (1 and 2 not met). The threshold and window are not changed.

## Conclusions
1. **This is not a "zero" as with ADX, but a weak yet broad effect.** In walk-forward volume improved Sharpe on 20 of 24 validation coins
   and on BTC and ETH, and **reduced the drawdown almost everywhere** (on 23 of 24 validation coins, the same for SOL; BTC −39% → −33%).
   The mechanism is visible in the trades: two to four times fewer small losing trades (BTC 21 → 11, ETH 19 → 5), the profitable share 29–30% → 40–43%,
   the average profit is almost the same.
2. **But on the main coins the gain is small and unstable:** in walk-forward +0.02…+0.04 (below the 0.05 threshold), and on ETH 2017–2023 it is
   much worse (entries came late in the bull surges of 2017 and 2020–2021). Therefore by our rules — rejected.
3. **Why volume is better than ADX:** ADX on validation coins — 13 of 24 (a coin flip), volume — 20 of 24. This agrees with the idea that volume is
   new information, while ADX is a retelling of the same price. But the validation coins are strongly tied to each other and are tested on the same years,
   so "20 of 24" is not 24 independent confirmations.
4. **Threshold 1.0 (reference) — no robust effect** (BTC and ETH on Bybit are worse).
5. **In practice:** we do not add it to the bot now. It can be honestly rechecked only on new data — for example, at the recalculation of
   ~2027-05 compare "with volume" and "without" on candles that do not exist now (2026-11 → 2027-05), with the same threshold and criteria.
