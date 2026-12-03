# Hypothesis: "grid voting" is no worse than the champion's procedure and simpler

**Date:** 2026-11-28  **Script:** `docs/research/grid_vote.py` (the backtest journal is not written)
**Status:** hypothesis; procedure and criteria were written **before** the calculation.

## Idea
Every six months the champion's procedure picks **one** set out of 36 (fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250})
by Sharpe over the last 3 years. The choice is noisy: neighbouring sets are almost equal (#22), and the winner may simply be lucky.
**Voting:** compute the signals of all 36 sets and hold the coin when **more than half** are "for" (19 of 36 or more).
Nothing is fitted or recomputed, so there is no selection noise and no need for a recalculation every six months. The live bot can do this:
the signal is still 0/1, and the same function runs in the backtest and live.

There is no expectation of a Sharpe gain. The goal is **no worse** with less dependence on the choice of parameters. The grid was fixed in #22; we have not
looked at the voting results on it.

## Variants
- **Main — majority:** signal 1 if at least 19 of 36 sets have signal 1 (each set is `ema_cross` × `ma_regime` on daily BTC).
- **For reference (no criteria) — vote share as position size:** the share of capital = the share of sets that are "for" (0..1), rebalanced when it deviates
  by more than 10 pp (like the `sizing` layer, #35). The live bot cannot do this.

## What we compare with
- **The champion's procedure in walk-forward** (1095/182, selection by Sharpe) — over its trading period (BTC and ETH ≈ 2020-08 → end); this is an honest
  estimate of the current procedure. Voting needs no training, so it can be computed over any segment.
- **The champion's fixed parameters** (BTC 20/150 + MA150, ETH 10/150 + MA200) — on P1 = 2017-08-17 → 2023-11-28 (before the segment they were selected on),
  on Bybit 2022–2026 and on Bitstamp BTC/USD 2013-01 → 2017-08 (the MA filter uses daily BTC of the same exchange).
- Validation coins (24): voting against the walk-forward procedure over each coin's trading period.

## Criteria (set in advance)
Voting is **accepted as a candidate** (to be considered at the ~2027-05 recalculation instead of picking one set) only if all of these hold:
1. BTC and ETH, walk-forward period: voting Sharpe ≥ procedure Sharpe − 0.05 **and** drawdown no worse by more than 5 pp;
2. validation coins: voting Sharpe ≥ procedure Sharpe − 0.05 on at least 2/3 of the coins;
3. P1: voting Sharpe ≥ fixed champion Sharpe − 0.05 on BTC and ETH;
4. Bybit 2022–2026: the same on BTC and ETH;
5. Bitstamp 2013–2017: the same on BTC.
If 1 and 2 hold with a margin of +0.05, mark it "better than the procedure". The "more than half" threshold is not changed after the result.

## Expectation (written in advance)
Most likely "no worse" (the grid is flat — almost all 36 sets beat buy & hold), with a similar drawdown. Probably slightly fewer trades:
a majority changes its mind less often than a single set.

## Results (2026-11-28, after committing the procedure)
Check: the calculation from the champion's signal gives exactly the same curve as the champion bot.

### BTC and ETH
| | Walk-forward period (from 2020-08): procedure | Voting 19/36 | Vote share (reference) | Buy & hold |
|---|---|---|---|---|
| BTC | **1.18 / −39%** | 1.09 / −46% | 1.09 / −40% | 0.77 / −77% |
| ETH | **1.07** / −45% | 1.03 / −45% | 0.97 / −44% | 0.71 / −81% |

- P1 2017–2023, Sharpe: BTC — champion 0.94, **voting 1.12**; ETH — **champion 1.09**, voting 1.03.
- Whole period: trades BTC 68 → 64, ETH 66 → 75; time in position 36% → 32% and 32% → 31%.
- Bybit 2022–2026: BTC 1.01 / −22% → 0.99 / −37%; ETH **0.85** → 0.63.
- Bitstamp 2013–2017: 1.78 / −76% → 1.79 / −79% (vote share — 1.96 / −76%).

### Validation coins (each coin's walk-forward period): Sharpe procedure → voting
No worse (−0.05) on **22 of 24**, better by 0.05+ on **15 of 24**: FIL −0.05 → 0.41, XTZ −0.13 → 0.23, DOT 0.34 → 0.66, DASH 0.17 → 0.40,
XLM 0.52 → 0.73, NEO 0.45 → 0.65, ZEC 0.87 → 1.05 (drawdown −73% → −47%), ALGO, PAXG, ADA, TRX, AVAX, NEAR, LINK, LTC.
Worse — XMR (0.32 → −0.30) and ETC (−0.31 → −0.53).

### Criteria (set in advance)
1. BTC and ETH no worse than the procedure — **no** (BTC: Sharpe −0.09, drawdown −39% → −46%).
2. Validation coins — **yes** (22 of 24).
3. P1 no worse than the fixed champion — **no** (BTC better, 0.94 → 1.12; ETH −0.06, 1.09 → 1.03 — just past the threshold).
4. Bybit — **no** (ETH 0.85 → 0.63).
5. Bitstamp — **yes**.
- **Outcome by the protocol: rejected.**

**Protocol flaw (noticed after the calculation; does not change the outcome):** in criterion 4 the champion's fixed parameters were selected on 2023-11 → 2026-11 —
almost the same segment as Bybit 2022–2026. There, the comparison "parameters fitted on this segment against voting" is bound to favour the champion.
The fair comparisons are criteria 1, 2, 3 and 5.

## Conclusions
1. **On BTC and ETH the selection procedure is slightly better than voting** (walk-forward BTC 1.18 against 1.09, ETH 1.07 against 1.03), so there is
   nothing to replace it with — rejected by the protocol.
2. **On the other coins voting is clearly better than picking one set:** 15 of 24 — higher by 0.05+, only 2 — worse. On altcoins
   the "best over 3 years" selection is noisy: the winner is often random, while a majority of the 36 sets is wrong less often.
3. A possible reason for the difference: the grid and the procedure itself were tuned around BTC and ETH (#22), so the procedure is "at home" on them.
   This is a hypothesis, not tested.
4. **In practice:** for the current bot (BTC + ETH) we change nothing. If the bot ever trades other coins, voting
   looks more reliable than picking one set (but coin baskets are not needed for now, #47).
