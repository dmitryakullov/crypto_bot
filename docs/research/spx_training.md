# Fitting a strategy on 99 years of the S&P 500, one test on crypto

**Date:** 2026-11-27  **Script:** `docs/research/spx_training.py` (stages `train` and `test`)
**Status:** the procedure was written **before** the test on crypto (pre-registration).

## Why
Currently the champion's parameters are both fitted and evaluated on the same crypto of 2017–2026. Here the S&P 500 (1928–2026, ~25 thousand days) is the **training** data, crypto is the **test** data that the fit has not seen. Earlier (`long_history.md`) the best of 36 S&P variants in candles almost matched the champion; now — a wide fit and two rules.

## Procedure (fixed before the test on crypto)

### Stage 1 — train: S&P 500 only
- Data: Yahoo `^GSPC`, 1d, 1928-01-01 → 2026-11-27 (`data/yahoo/1d/SPX-USD.csv`). Fee 0.1% + slippage 0.05% (as in the config). Metrics — by real trading days.
- **Rule A — `ema_cross` + `ma_regime` filter on the S&P's own average:** fast ∈ {5, 10, 15, 20, 30, 40, 50, 60} × slow ∈ {50, 75, 100, 125, 150, 200, 250, 300} (fast < slow) × filter ∈ {none, 50, 100, 150, 200, 250, 300 days}.
- **Rule B — `donchian_breakout` + the same filter:** entry ∈ {20, 40, 55, 100, 150, 200} × exit ∈ {10, 20, 30, 50, 100} (exit < entry) × filter ∈ {none, 100, 200}.
- **Selection — by plateau, not by peak:** for each variant the Sharpe is averaged with its grid neighbours (±1 step in each parameter, within the same filter group "none / present"); the variant with the best smoothed Sharpe over 1928–2026 is chosen. Separately — the best variant of each rule; on crypto **both** are tested, the "main" one is the rule with the higher smoothed Sharpe.
- **Diagnostics inside the S&P** (does not affect the choice): plateau fit on 1928–1979 → rank on 1980–2026 among all variants.
- The choice is written to `docs/research/spx_training_selection.json` and **committed before stage 2**.

### Stage 2 — test: one run on crypto
- **Transfer "in candles":** 1 S&P day = 1 crypto 4h candle for the signal periods (fast/slow, entry/exit); the filter is the daily MA of **BTC** with the same number of **days** (as for the champion).
- Coins: BTC, ETH (4h, Binance from 2017-08-17) and 14 validation coins (`validation_symbols`, 4h).
- Comparison: buy & hold; champion (BTC 20/150 + MA150, ETH 10/150 + MA200; on validation coins — BTC parameters); **median of the whole rule grid on crypto** ("blind pick").
- **Criteria (set in advance):**
  1. **The transfer works** if on BTC and ETH the test-part Sharpe is higher than buy & hold **and** not lower than the grid median, **and** on validation coins the test-part Sharpe is higher than buy & hold on at least 9 of 14 (XMR's test part covers its own years, data until 2024-02).
  2. **Better than the champion** if on BTC **and** ETH the test-part Sharpe is higher than the champion's, **and** the full-period drawdown is worse by no more than 5 pp. Even then the champion does not change right away: this is a reason to discuss a recalculation (decisions #22, #24 — confirmation in paper/demo).
  3. Otherwise — we record it as is; **no adjustments after looking at the results on crypto**.

## Stage 1 results (train) — recorded before the test on crypto
S&P 500 1928-01-03 → 2026-11-27 (24 844 days). Buy & hold: Sharpe 0.42, +6.3% annualized, drawdown −86% (1928–1979: 0.27; 1980–2026: 0.60).

**Rule A (`ema_cross` + filter):** 434 variants, Sharpe 0.29–0.57 (median 0.48), **better than buy & hold — 321 of 434**.
| Top 5 by plateau | Smoothed Sharpe | Sharpe | Annualized | Drawdown | In position | Trades |
|---|---|---|---|---|---|---|
| **60/200 + MA200** (chosen) | 0.540 | 0.55 | +5.7% | −35% | 63% | 218 |
| 5/200 + MA200 | 0.539 | 0.55 | +5.9% | −47% | 66% | 257 |
| 15/200 + MA200 | 0.539 | 0.54 | +5.8% | −46% | 65% | 232 |
| 10/200 + MA200 | 0.538 | 0.55 | +5.9% | −45% | 65% | 239 |
| 60/250 + MA200 | 0.537 | 0.53 | +5.3% | −36% | 62% | 224 |
The highest peak is 15/150 + MA200 (Sharpe 0.57). The plateau is very flat: the top five are almost equal, the choice among them is almost random; what they all share is **a slow average around 200 and the MA200 filter**.

**Rule B (`donchian_breakout` + filter):** 66 variants, Sharpe 0.02–0.45 (median 0.33), better than buy & hold — only 5. Chosen **200/100 without a filter** (smoothed 0.409, Sharpe 0.44, drawdown −48%). **The main rule is A.**

**Diagnostics inside the S&P (a warning sign):** the plateau on 1928–1979 for rule A is 5/50 + MA50; on 1980–2026 it is **373rd of 434** (Sharpe 0.32 against a median of 0.57). The best parameters of one era transfer poorly to another even inside the S&P. For rule B the transfer between eras is better (22nd place of 66).

Choice: `docs/research/spx_training_selection.json`.

## Stage 2 results (test) — one run, 2026-11-27, after commit 0bf7a38
Crypto 4h, Binance from 2017-08-17. The rank is among all variants of the same rule on this coin.

| | Sharpe full period (rank) | Drawdown | Sharpe test part (rank) |
|---|---|---|---|
| BTC: buy & hold | 0.76 | −84% | 0.35 |
| BTC: champion 20/150 + MA150 | 0.98 | −44% | 0.84 |
| **BTC: A from S&P 60/200 + MA200** | **1.03** (213/434, median 1.02) | −48% | **0.73** (175/434, median 0.69) |
| BTC: B from S&P 200/100 | 0.97 (26/66) | −64% | 0.07 (60/66) |
| ETH: buy & hold | 0.64 | −94% | 0.05 |
| ETH: champion 10/150 + MA200 | 1.06 | −50% | 0.86 |
| **ETH: A from S&P 60/200 + MA200** | **0.90** (289/434, median 0.95) | −64% | **0.62** (160/434, median 0.54) |
| ETH: B from S&P 200/100 | 1.07 (8/66) | −49% | 0.95 (12/66) |

**14 validation coins (test part, Sharpe > buy & hold):** rule A — **10 of 14**, rule B — 11 of 14, champion — 9 of 14.

**Criteria (set in advance):**
- Rule A (main): **1) the transfer works — YES**; 2) better than the champion — no.
- Rule B: 1) the transfer works — no (on BTC test 0.07 < buy & hold 0.35); 2) better than the champion — no.

## Conclusions
1. **Parameters fitted on stocks alone work on crypto:** rule A on BTC and ETH is better than buy & hold on the test part (0.73 and 0.62 against 0.35 and 0.05), the full-period drawdown is −48…−64% against −84…−94%, and on validation coins it is better than buy & hold on 10 of 14. This is an honest test on data the fit has not seen.
2. **But not better than a "blind pick" on crypto itself:** rule A is around the grid median (full period 213th and 289th of 434, the test part slightly above the median). On crypto almost any parameters of this idea work, so fitting on the S&P adds little — it is the **idea** that works, not the exact numbers.
3. **It loses to the champion** (BTC 0.73 against 0.84, ETH 0.62 against 0.86 on the test part). Caveat: the comparison in favour of the champion is unfair — its parameters were fitted on 2023–2026, and the 2024–2026 test part lies almost entirely inside that window.
4. **Channel breakout (B)** is unstable: on ETH better than the champion (0.95), on BTC almost zero (0.07) — the spread is large, it cannot be relied upon.
5. **The wide fit on the S&P did not find better parameters:** on the S&P itself the plateau is flat, and the best parameters of one era work poorly in another (stage 1 diagnostics).
6. **In practice:** we do not change the champion. The S&P variant **60/200 + MA200** is an independent "spare" parameter set, not fitted to crypto; at the champion recalculation (~2027-05) compare with it.
