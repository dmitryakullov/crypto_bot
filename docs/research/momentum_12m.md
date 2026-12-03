# Hypothesis: 12-month momentum ("hold if the price is higher than a year ago") is no worse than the champion

**Date:** 2026-11-28  **Script:** `docs/research/momentum_12m.py` (the backtest journal is not written)
**Status:** hypothesis; procedure and criteria were written **before** the calculation. The last untested item from #21.

## Idea
"Momentum by return over a period" (time-series momentum; Moskowitz, Ooi, Pedersen, 2012): hold the asset if its return over the last
12 months is positive, otherwise stay in cash. One number instead of two averages, a filter and a recalculation every six months. Question: does
this simple rule give the same as the whole champion? If so, the rule is simpler and needs no fitting.

## Rule (textbook, nothing is fitted)
- **Main variant:** at each day's close: if the coin's daily close is above the close 365 days ago — hold, otherwise USDT.
  The day's decision is carried to the 4h candles without look-ahead (`align_daily`), the trade is on the next candle. The coin is its own filter
  (no BTC filter).
- **For reference (no criteria):** (a) a decision once a month (on the first day of the month), as in the studies; (b) momentum on BTC for all coins
  (hold the coin if **BTC** is higher than a year ago).
- Fee 0.1% + slippage 0.05%.

## What we compare with (as for grid voting, `grid_vote.md`, without its flaw)
1. **BTC and ETH:** against the champion's walk-forward procedure (1095/182) over its trading period (≈ 2020-08 → end).
2. **P1 = 2017-08-17 → 2023-11-28:** against the fixed champion (BTC 20/150 + MA150, ETH 10/150 + MA200).
3. **24 validation coins:** against the walk-forward procedure over each coin's trading period.
4. **Bitstamp BTC/USD 2014-01 → 2017-08** (from 2014: the first momentum needs a year of history from 2013-01): against the fixed champion.
5. **Step 5a (#39):** correlation of daily returns with the champion and a 50/50 blend over the walk-forward period of BTC and ETH.
- Bybit 2022–2026 — for reference only (the champion's parameters were selected on almost the same segment — a comparison in its favour).

## Criteria (set in advance)
Momentum is **no worse than the champion** (a candidate for a "simple replacement", to consider at the ~2027-05 recalculation) only if all of these hold:
1. BTC and ETH, walk-forward period: Sharpe ≥ procedure Sharpe − 0.05 **and** drawdown no worse by more than 5 pp;
2. P1: the same against the fixed champion, BTC and ETH;
3. validation coins: Sharpe ≥ procedure − 0.05 on at least 2/3 of the coins;
4. Bitstamp 2014–2017: Sharpe ≥ champion − 0.05.
**Blend candidate (#39):** Sharpe > 0 and correlation with the champion < 0.3, and the 50/50 blend beats the champion alone by Sharpe — on BTC and ETH.

## Expectation (written in advance)
Most likely worse by drawdown: the one-year rule is slow — it exits only when the price falls below its level of a year ago, i.e. after
a large part of the decline. By Sharpe it may be close. It is probably strongly related to the champion (both are trend), and will not suit a blend.

## Results (2026-11-28, after committing the procedure)
Signal check: the decision on a 4h candle is taken from the last **closed** daily candle (no look-ahead) — matches.

### BTC and ETH: Sharpe / drawdown
| | Walk-forward period (from 2020-08): champion's procedure | 12-month momentum | Once a month (reference) | Buy & hold |
|---|---|---|---|---|
| BTC | **1.18 / −39%** | 1.07 / −54% | 1.04 / −54% | 0.77 / −77% |
| ETH | **1.07 / −45%** | 0.93 / −60% | 0.79 / −60% | 0.71 / −81% |

- P1 2017–2023: BTC — champion **0.94 / −44%**, momentum 0.80 / −67%; ETH — **1.09 / −50%** against 0.69 / −71%.
- Trades over the whole period: BTC 68 → 13, ETH 66 → 27; time in position 36% → 56% and 32% → 47%.
- Bitstamp 2014–2017: champion **1.44 / −50%**, momentum 1.15 / −70%, buy & hold 1.06 / −82%.
- Bybit 2022–2026 (reference): BTC 1.01 → 0.95, ETH 0.85 → 0.43.
- **Step 5a:** correlation with the champion **0.67** (BTC and ETH); the 50/50 blend — Sharpe 1.22 against 1.16 (BTC) and 1.06 against 1.03 (ETH): the gain is small,
  and the correlation is far above the 0.3 threshold.

### Validation coins (each coin's walk-forward period)
Momentum is no worse than the procedure (−0.05) on only **8 of 24** (better — ZEC, PAXG, TRX, DASH, ETC, LTC; noticeably worse — SOL, NEAR, AVAX, DOT, ADA, XLM, EOS, XTZ).
For reference: momentum **on BTC** for altcoins is better than momentum on the coin itself almost everywhere (like the MA filter, `filter_per_coin.md`).

### Criteria (set in advance)
1. Walk-forward BTC and ETH no worse — **no** (Sharpe −0.11 and −0.14, drawdown 15 pp deeper).
2. P1 — **no**. 3. Validation coins — **no** (8 of 24). 4. Bitstamp — **no** (1.15 against 1.44).
- **Outcome: 12-month momentum is worse than the champion.** Blend candidate (#39) — **no** (correlation 0.67).

## Conclusions
1. **One number does not replace the champion.** 12-month momentum is better than buy & hold (BTC 1.07 against 0.77), but worse than the champion everywhere — especially by drawdown
   (−54…−71% against −39…−50%), as expected: the rule exits only when the price is below its level of a year ago, i.e. after a large part of the decline.
2. **The champion is "the same trend, but faster and more careful":** the 4h averages and the MA filter on BTC take it out of the market earlier. A correlation of 0.67 means the same idea
   at a different speed, so the blend gives almost nothing.
3. **#21 is fully worked through:** volatility-based sizing (#36), mean reversion (#37), rotation (#40), 12-month momentum — no strategy of a "different type"
   beats the champion or is suitable for a blend. The champion stays.
