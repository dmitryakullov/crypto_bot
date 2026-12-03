# Leverage by market calmness: volatility-based position size up to 2x on top of the champion

**Date:** 2026-11-29  **Script:** `docs/research/vol_leverage.py` (the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation. A study on history (#51), the bot does not change.

## Idea
This is how funds usually take leverage: hold **equal risk**, not an equal amount. In a quiet market the position is larger (up to 2x),
in a turbulent one it is smaller than 1x. Without leverage (`vol_target`, #35–36) the layer reduced drawdown, but also return; with leverage in quiet periods the return can
come back at the same drawdown.

## Rule (parameters from #35, nothing is fitted)
- The "hold" signal is the champion (BTC 20/150 + MA150, ETH 10/150 + MA200, BTC filter), 4h, Binance.
- Share of capital in the position when the signal is 1: **w = min(Lmax, 40% / 30-day volatility)** (annualized, from daily returns,
  past closed days only). Rebalancing when the share has moved away from the target by more than **0.10**.
- **Execution:** the part up to 1x is spot (0.1% + 0.05%); the part above 1x is a perpetual futures long (0.055% + 0.05%), for which we pay
  **funding** from the real history. Collateral is the whole account (Bybit unified account); **liquidation** if by the candle low the equity falls below
  the maintenance margin of 0.5% of the futures notional → equity 0.
- Variants: **A** — champion (w = 1); **B** — volatility-based without leverage (Lmax = 1, as #36, for comparison); **C** — volatility-based
  with leverage up to **2x** (Lmax = 2) — **the main hypothesis**; D — with leverage up to 3x (observation).

## Checks
1. BTC and ETH from the start of funding (2019-09 / 2019-11) to the end: Sharpe, drawdown, return, average share in the position, time with leverage > 1x,
   funding; breakdown by year.
2. The whole champion grid (36 sets), the same period: in how many C is better than A by Sharpe.
3. Validation coins (23 with funding history), BTC champion parameters: C against A.

## Criteria for C (set in advance)
C is a **candidate** only if all at once:
1. Check 1: Sharpe of C is higher than A by at least **0.05** on **BTC and ETH**, drawdown is worse by no more than **5 pp**;
2. Check 2: C is better than A by Sharpe in at least **24 of 36** sets on BTC and on ETH;
3. Check 3: Sharpe of C is higher than A on at least **2/3** of the validation coins.
B and D are observation. Thresholds are not changed after the result.

## Expectation (written before the calculation)
Most likely **rejected**: BTC volatility is almost always above 40% annualized, so leverage will switch on rarely and exactly in quiet bull
periods, when funding is high (21–28% annualized for a long, `long_short.md`). Sharpe is probably around the champion, drawdown larger.

## Results (2026-11-29, after the procedure's commit)
Cross-check: A matched the bot's champion.

### Check 1: from the start of funding, Sharpe / drawdown / return
| Variant | BTC (from 2019-09) | ETH (from 2019-11) | Average share in the position BTC / ETH | Time with leverage BTC / ETH |
|---|---|---|---|---|
| A. Champion | 1.02 / −43% / **+769%** | 1.21 / −50% / **+2299%** | 1.00 / 1.00 | 0% / 0% |
| B. Volatility-based ≤ 1x | 1.11 / **−25%** / +479% | 1.29 / **−28%** / +753% | 0.78 / 0.61 | 0% / 0% |
| C. Volatility-based ≤ 2x | **1.15 / −25%** / +595% | **1.30 / −28%** / +801% | 0.83 / 0.61 | **10% / 2%** |
| D. ≤ 3x | = C | = C | | |

D matched C: for the share to exceed 2x, volatility has to be below 20% annualized, and BTC and ETH never had that.
Funding paid for leverage is only +7% (BTC) and +1% (ETH) of the starting capital over 7 years: leverage switched on rarely. No liquidations.

By year, BTC (A → C): 2020 +131 → +116, 2021 +24 → +14, 2023 +65 → +57, 2024 +102 → +106, 2025 −7 → −10.
ETH: 2020 +196 → +119, **2021 +181 → +61**, 2024 +31 → +46.

### Check 2: grid of 36 sets
C is better than A by Sharpe: BTC **36 of 36** (median +0.14), ETH **31 of 36** (median +0.04); the drawdown of C is smaller on average by 14–15 pp.

### Check 3: validation coins (23)
Sharpe of C is higher than A on **13 of 23**. The drawdown is smaller almost everywhere (usually −60…−80% → −30…−45%), while the return is usually several times smaller
(SOL +53 416% → +1 266%, ADA +6 585% → +671%).

### Criteria (set in advance)
1. Sharpe +0.05 and drawdown ±5 pp on BTC and ETH — **yes** (BTC +0.13, ETH +0.09; drawdown −25% and −28%).
2. Grid ≥ 24 of 36 — **yes** (36 and 31).
3. Validation coins ≥ 2/3 — **no** (13 of 23, 16 needed).
**Result: rejected** (criterion 3).

## Conclusions
1. **Leverage barely takes part.** Crypto is rarely calm: the share above 1x was only 10% of the time for BTC and 2% for ETH. The whole effect of C is
   **reducing the position in a turbulent market** (variant B), not leverage in a quiet one. The addition of leverage to B: BTC Sharpe 1.11 → 1.15, return +479% → +595%;
   ETH almost nothing.
2. **The main effect is a smaller drawdown at the cost of return:** −43…−50% → −25…−28%, but the return is 1.3–3 times smaller (ETH 2021: +181% → +61%).
   This is the same conclusion as in #36 (`vol_target.md`). New here: over the period from 2019 the Sharpe of B is higher than the champion on BTC and ETH by 0.08–0.09
   (in #36 on walk-forward — ±0.05), that is, volatility-based sizing gives a slightly better risk/return, not just "hold less money".
   But on validation coins it is fifty-fifty, so there is no general pattern.
3. **"Leverage when the market is calm" is useless for crypto:** there are almost no calm periods. Leverage would make sense only with a target above 40%
   (that is already fitting to history, #36), and therefore also with larger drawdowns.
4. We change nothing for the bot.
