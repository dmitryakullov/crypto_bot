# Fitting on 6 stock indices at once, one test on crypto

**Date:** 2026-11-27  **Script:** `docs/research/multi_market_training.py` (stages `train` and `test`)
**Status:** the procedure was written **before** the calculations and before the test on crypto (pre-registration).

## Why
Fitting on one market tunes the parameters to its history: in `spx_training.md` the best variant for the S&P 1928–1979 turned out to be 373rd of 434 on 1980–2026. A variant that is good on **six markets at once** from different countries and crises should better capture the general pattern "trends exist". The main novelty is an **honest comparison with the champion on 2017–2023**: nobody has seen those years — neither the champion (fitted on 2023-11 → 2026-11) nor the fit on stocks.

## Data
Yahoo Finance, 1d, all available history (`data/yahoo/1d/`, `docs/research/long_history_fetch.py`):

| Index | From | Days |
|---|---|---|
| S&P 500 | 1927-12-30 | 24 845 |
| Nasdaq Composite | 1971-02-05 | 14 071 |
| Nikkei 225 | 1965-01-05 | 15 214 |
| DAX | 1987-12-30 | 9 842 |
| FTSE 100 | 1984-01-03 | 10 840 |
| Hang Seng | 1986-12-31 | 9 849 |

## Procedure (fixed in advance)

### Stage 1 — train: only the 6 indices
- The rule is as for the champion: `ema_cross` + the `ma_regime` filter on the average of **the index itself**. We do not take the channel breakout (it is unstable in `spx_training.md`).
- The grid is the same as in `spx_training.md` (rule A): fast {5, 10, 15, 20, 30, 40, 50, 60} × slow {50, 75, 100, 125, 150, 200, 250, 300} (fast < slow) × filter {none, 50, 100, 150, 200, 250, 300 days} = 434 variants.
- Fee 0.1% + slippage 0.05%; Sharpe — over each index's actual trading days, over its whole history.
- **A variant's score = mean Sharpe over the 6 indices**, then plateau smoothing (the mean with neighbours ±1 step; "no filter" is its own group). The variant with the best smoothed mean is chosen.
- Additionally in the report: the chosen variant's Sharpe on each index, the worst index, a comparison with each one's buy & hold.
- **Check within stocks (diagnostic, does not affect the choice):** the groups are set in advance — **I: S&P 500, Nikkei, FTSE**; **II: Nasdaq, DAX, Hang Seng**. The plateau fit on I → rank on II among the 434 variants (by mean Sharpe), and vice versa.
- The choice is written to `docs/research/multi_market_selection.json` and **committed before stage 2**.

### Stage 2 — test: one run on crypto
- Transfer "in candles": 1 index day = 1 crypto 4h candle for fast/slow; the filter is the daily **BTC** MA with the same number of days.
- Crypto segments (Binance 4h):
  - **P1: 2017-08-17 → 2023-11-27 — the main one**, an honest comparison with the champion (nobody has seen it);
  - the test part (from 2024-02) and the whole period — for comparison with past results (on them the champion is at an advantage).
- Coins: BTC, ETH; 14 validation coins (on P1 — those with data).
- Comparison: buy & hold; the champion (BTC 20/150 + MA150, ETH 10/150 + MA200, on validation coins — the BTC parameters); the S&P-only variant (60/200 + MA200, `spx_training.md`); the median of the whole grid on crypto ("blind choice").
- **Criteria (set in advance), on the P1 segment:**
  1. **The transfer works:** on BTC and ETH Sharpe is higher than buy & hold **and** not below the grid median; on validation coins Sharpe is higher than buy & hold on at least 2/3 of the coins with data on P1.
  2. **No worse than the champion on the honest segment:** on BTC and ETH Sharpe ≥ the champion's.
  3. **Better than the champion:** on BTC and ETH Sharpe above the champion's **and** the drawdown on P1 no worse by more than 5 pp. Even then the champion does not change immediately (decisions #22, #24).
  4. **No adjustment after looking at the results on crypto.**

## Stage 1 (train) results — recorded before the test on crypto

| Index | B&H Sharpe | B&H drawdown | Median of 434 variants | Better than B&H |
|---|---|---|---|---|
| S&P 500 (1927–2026) | 0.42 | −86% | 0.48 | 321 |
| Nasdaq (1971–2026) | 0.59 | −78% | 0.72 | **429** |
| Nikkei (1965–2026) | 0.41 | −82% | 0.46 | 366 |
| DAX (1987–2026) | 0.49 | −73% | 0.40 | 134 |
| FTSE (1984–2026) | 0.41 | −53% | 0.13 | **0** |
| Hang Seng (1986–2026) | 0.34 | −65% | 0.32 | 105 |

The idea works on markets with big crashes and long trends (Nasdaq, Nikkei, S&P) and **does not work on the FTSE** (no variant beats buy & hold), and works weakly on the DAX and Hang Seng.

**Top 5 by smoothed mean Sharpe:**
| Variant | Smoothed | Mean | S&P | Nasdaq | Nikkei | DAX | FTSE | HSI |
|---|---|---|---|---|---|---|---|---|
| **5/150 no filter** (chosen) | 0.469 | 0.464 | 0.53 | 0.74 | 0.54 | 0.49 | 0.22 | 0.27 |
| 5/200 no filter | 0.466 | 0.480 | 0.50 | 0.71 | 0.48 | 0.55 | 0.26 | 0.37 |
| 60/125 + MA250 | 0.466 | 0.478 | 0.53 | 0.70 | 0.48 | 0.56 | 0.25 | 0.35 |
| 10/150 no filter | 0.465 | 0.465 | 0.48 | 0.66 | 0.53 | 0.56 | 0.28 | 0.28 |
| 10/200 no filter | 0.464 | 0.482 | 0.49 | 0.71 | 0.53 | 0.49 | 0.31 | 0.37 |
The plateau is flat. **5/150 with no MA filter** was chosen — it differs from the champion by the absence of the filter.

**The chosen variant against buy & hold:** the drawdown is smaller on 5 indices of 6 (S&P −48% against −86%, Nikkei −36% against −82%, Nasdaq −57% against −78%, DAX −39% against −73%, HSI −48% against −65%; FTSE −57% against −53%); Sharpe is higher on the S&P, Nasdaq, Nikkei, equal on the DAX, lower on the FTSE and HSI; the annual return is lower than buy & hold everywhere except the Nikkei.

**Check within stocks:** the fit on group I (S&P, Nikkei, FTSE) → 15/200 no filter, on group II **87th of 434**; the fit on group II (Nasdaq, DAX, HSI) → 60/125 + MA250, on group I **18th**. The transfer between markets is clearly better than between eras within the S&P (373rd in `spx_training.md`).

The choice: `docs/research/multi_market_selection.json`.

## Stage 2 (test) results — one run, 2026-11-27, after commit cc8e3f4
Crypto 4h, Binance. The choice from the 6 indices: **5/150 with no MA filter**. The rank is among the 434 grid variants on this coin and segment.

### P1: 2017-08 → 2023-11 — the main, honest segment (nobody has seen it)
| | BTC: Sharpe / return / drawdown (rank) | ETH: Sharpe / return / drawdown (rank) |
|---|---|---|
| buy & hold | 0.83 / — / −84% | 0.79 / — / −94% |
| grid median | 1.06 | 1.05 |
| **from 6 indices 5/150** | **1.21** / +1923% / **−69%** (78) | **1.38** / +6854% / −53% (58) |
| champion 20/150 + MA150 (ETH 10/150 + MA200) | 0.94 / +505% / −44% (367) | 1.09 / +1130% / −50% (184) |
| S&P only 60/200 + MA200 | 1.05 / +701% / −48% (234) | 0.96 / +801% / −64% (342) |

### Test part (from 2024-02) — the champion at an advantage
| | BTC: Sharpe / return / drawdown (rank) | ETH: Sharpe / return / drawdown (rank) |
|---|---|---|
| buy & hold | 0.35 / — / −55% | 0.05 / — / −68% |
| from 6 indices | 0.58 / +43% / −31% (328) | 0.87 / +112% / −42% (18) |
| champion | 0.84 / +72% / −22% (39) | 0.86 / +97% / −38% (23) |
| S&P only | 0.73 / +60% / −26% (175) | 0.62 / +56% / −46% (160) |

Whole period: from 6 indices BTC 1.11 / −69%, ETH 1.27 / −53%; champion BTC 0.98 / −44%, ETH 1.06 / −50%.

**14 validation coins, P1, Sharpe > buy & hold:** from 6 indices — **10 of 14**, champion — 8, S&P only — 5.

### Criteria (set in advance), P1 segment
1. **The transfer works — YES** (BTC and ETH above buy & hold and the grid median; 10 of 14 coins ≥ 2/3).
2. **No worse than the champion on the honest segment — YES** (BTC 1.21 against 0.94, ETH 1.38 against 1.09).
3. **Better than the champion — no:** the drawdown on BTC is −69% against −44% — worse by 25 pp (threshold 5 pp).

## Conclusions
1. **A fit on 6 markets at once gave parameters that on the honest 2017–2023 segment are better than the champion by Sharpe** (on both coins) and better than buy & hold on 10 of 14 validation coins. This is the first variant fitted without crypto that is on a par with and ahead of the champion by Sharpe.
2. **But at the cost of drawdown:** with no MA filter it holds the coin in a bear market too — on BTC the drawdown is −69% against the champion's −44% (buy & hold −84%). The champion's main merit — protection from big falls — is weaker in this variant.
3. **On 2024–2026 it is worse than the champion on BTC** (0.58 against 0.84), on ETH — on a par. Different segments give a different "winner": the MA filter costs Sharpe in the strong 2017–2021 rise and saves in a bear market.
4. **An important observation about the champion:** with the fixed parameters of 2023–2026, on the 2017–2023 segment it is below the grid median (BTC 367th of 434, ETH 184th). Parameters of "the last 3 years" are average on other years. The honest estimate of the champion's procedure is walk-forward (recalculation every six months, #22), not fixed parameters.
5. **A fit on several markets is clearly better than a fit on the S&P alone** (BTC 1.21 against 1.05, ETH 1.38 against 0.96 on P1; 10 against 5 coins) — the general pattern matters more than the quirks of a single market.
6. **In practice:** we do not change the champion (criterion 3 not met, decisions #22, #24). A strong candidate for comparison at the ~2027-05 recalculation: the champion procedure's walk-forward against the fixed "from 6 indices" parameters — with and without the filter.
