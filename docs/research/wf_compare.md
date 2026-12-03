# Walk-forward: the champion procedure against fixed parameters from stock indices

**Date:** 2026-11-27  **Script:** `docs/research/wf_compare.py` (the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation.

## Why
In `multi_market_training.md` the champion's fixed parameters on 2017–2023 turned out below the grid median, while the variant from 6 indices was above the champion by Sharpe but with a larger BTC drawdown. But the champion is a **procedure** (recalculating parameters every half year on the last 3 years, #22), not fixed numbers. To compare a procedure with fixed parameters honestly, we need the same "unseen" half-years — walk-forward.

## What we compare (BTC and ETH, 4h, Binance, fees from the config)
- **W — the champion procedure:** every `test_days`, pick the best by Sharpe over the past `train_days` from the grid `ema_cross_ma200` (36 variants), and trade with it for the next `test_days`.
- **W434 — the same procedure with the wide grid** of `spx_training.md` (only variants with the filter: 62 pairs × MA {50…300} = 372), for the main windows 1095/182 only.
- **Fixed parameters** (the same on all segments; fitted without crypto):
  - **F6 — from 6 indices, no filter: 5/150** (the choice of `multi_market_training.md`);
  - **F6f — from 6 indices, best with the filter: 60/125 + MA250** (3rd in the top 5 there, the best among variants with the filter);
  - **FS — S&P only: 60/200 + MA200** (`spx_training.md`).
- For reference: **FC — the champion's fixed parameters** (BTC 20/150 + MA150, ETH 10/150 + MA200; fitted on 2023–2026 — for the later segments this is overfitting) and **buy & hold**.
- Windows (as in #22 and #24, step 4b): **1095/182** (main), **730/91**, **1460/365**.
- Metrics — the stitched curve of the test segments (`bot/walkforward.py`): return, annualized return, drawdown, Sharpe.

## Criteria (set in advance)
1. **F6 is competitive with the procedure** if on BTC and ETH in all three windows Sharpe ≥ the procedure's Sharpe W − 0.05 **and** the drawdown is worse by no more than 5 pp.
2. **F6 is better than the procedure** if on BTC and ETH Sharpe is higher than W in at least 2 windows out of 3 **and** the drawdown is worse by no more than 5 pp in all windows.
3. The same separately for F6f and FS (in the report).
4. No decisions about the champion are made here; the result is an input for the recalculation of ~2027-05 (decisions #22, #24).

## Results (2026-11-28)
The first run crashed on a script error: the wide grid contained invalid combinations fast ≥ slow (the walk-forward module iterates over the full product of the grid). Fixed in the script: for W372 the half-year selection is the same, but only over the 372 valid variants, as written in the procedure. Cross-check: procedure W on the main windows gives BTC +748%, ETH +931% — as in decision #22.

Sharpe of the stitched test segments (drawdown in brackets):

| | BTC 1095/182 | BTC 730/91 | BTC 1460/365 | ETH 1095/182 | ETH 730/91 | ETH 1460/365 |
|---|---|---|---|---|---|---|
| buy & hold | 0.77 (−77%) | 0.75 (−77%) | 0.40 (−77%) | 0.71 (−81%) | 0.81 (−81%) | 0.20 (−81%) |
| **W — champion procedure (36)** | **1.18** (−39%) | **0.87** (−36%) | **0.79** (−32%) | **1.06** (−45%) | **1.16** (−42%) | **0.63** (−41%) |
| W372 — procedure, wide grid | 0.93 (−50%) | — | — | 0.92 (−49%) | — | — |
| F6 — 6 indices, 5/150 no filter | 1.00 (−50%) | 1.02 (−50%) | 0.64 (−50%) | **1.17** (−43%) | **1.34** (−43%) | **0.71** (−43%) |
| F6f — 6 indices, 60/125 + MA250 | **1.27** (−31%) | **1.12** (−31%) | **0.96** (−27%) | 0.94 (−50%) | 0.97 (−50%) | 0.48 (−50%) |
| FS — S&P only, 60/200 + MA200 | 1.18 (−47%) | 1.12 (−47%) | 0.91 (−26%) | 0.89 (−64%) | 0.95 (−64%) | 0.51 (−46%) |
| FC — champion fixed (overfitted for later years) | 1.09 (−43%) | 1.01 (−43%) | 0.99 (−22%) | 1.11 (−50%) | 1.15 (−50%) | 0.70 (−42%) |

**Criteria (set in advance):** F6, F6f and FS are **not competitive** with the procedure and **not better** than it (no set passes on both coins at once).

## Conclusions
1. **The champion procedure withstood the comparison:** no fixed set from stocks is better than it on BTC and ETH at the same time. None is worse than buy & hold — all beat it in all windows.
2. **But individually the fixed sets from stocks are strong:**
   - on **BTC** the set **F6f (60/125 + MA250, with the filter)** is better than the procedure in **all three** windows both by Sharpe (1.27 / 1.12 / 0.96 against 1.18 / 0.87 / 0.79) and by drawdown (−27…−31% against −32…−39%);
   - on **ETH** the set **F6 (5/150 no filter)** is better than the procedure in all three windows by Sharpe (1.17 / 1.34 / 0.71 against 1.06 / 1.16 / 0.63) with the same drawdown.
   Choosing "its own set for each coin" after seeing this table is overfitting; but the picture "BTC likes the filter, ETH does not" has already repeated in several studies.
3. **The wide grid in walk-forward is worse than the narrow one** (W372 against W36: BTC 0.93 against 1.18, ETH 0.92 against 1.06, larger drawdown). More variants means a higher chance of picking one that was randomly good in the past. At recalculation **do not widen the grid**.
4. **Recalculating every 3 months (730/91) is weaker for BTC** than the fixed sets (0.87 against 1.0–1.12): frequent recalculation adds noise.
5. **In practice:** the champion and the procedure do not change. Inputs for the recalculation of ~2027-05: (a) do not widen the grid; (b) consider a fixed robust set fitted on independent data as an alternative to frequent recalculation; (c) the question "MA filter for BTC, no filter for ETH" — test with a pre-registered hypothesis, not by this table.
