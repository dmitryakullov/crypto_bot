# BTC↔ETH rotation by relative strength (`rotation`)

**Status:** **rejected** (decision #40, 2026-11-27): the 90-day window failed the screening (on the test part not better than B&H BTC on 2 of 3 timeframes), loses to the champion on all metrics. The 30-day window with an exit to USDT is an idea for later, only via walk-forward.
**Code:** `bot/rotation.py` (a separate two-coin backtester), command `python -m bot rotation`
**Created:** 2026-11-27  **Updated:** 2026-11-27

## Idea and hypothesis
A strategy of a "different type" from decision #21: not "in the market or not", but **which of two coins to hold**.
We hold the one that grew more over the last `lookback_days` days.

**Hypothesis (written before the tests):** the ETH/BTC ratio moves in long multi-month trends
(2017–2019 BTC stronger, 2020–2021 ETH stronger, 2022–2026 BTC again — see the calculation made when setting the task).
Relative momentum catches most of these trends.
1. **Pure rotation** (always in BTC or ETH) beats buy & hold BTC, buy & hold ETH and the 50/50 portfolio in return and Sharpe — on the whole history and on the test part.
2. **Rotation with an exit to USDT** (we hold the leader only if it has grown itself over the same window — "dual momentum") gives a noticeably smaller drawdown than the pure one with a comparable Sharpe; by drawdown it is close to the champion.
3. There are few leader changes (expected: units–tens per year on 1d), so fees do not decide; going through USDT (two fees) weakens but does not break the result.

**Hypothesis failure:** the result rests on 2021 alone (by years — a plus only there); or on the test part (where the leader is almost always BTC) rotation is worse than buy & hold BTC; or on "BTC↔other coin" pairs (step 2c) rotation is not better than buy & hold BTC; or a sharp peak in `lookback_days`.

**Known weakness:** since 2017 there have been only three changes of the long-term leader — like the halving filter (#19), the sample is small. A result on 3 cycles means little statistically.

## Rules
- **Momentum** of a coin at candle i: close_i / close_{i−L} − 1, where L = `lookback_days` in candles of the timeframe (over candles 0..i, no future).
- **Leader** — the coin with the larger momentum; on a tie — the one we hold now (if in cash — the first, BTC).
- **Pure rotation** (`cash_filter: false`): always hold the leader.
- **With an exit to USDT** (`cash_filter: true`): hold the leader only if its momentum > 0; otherwise USDT.
- Until momentum is computed (L candles of warm-up) — USDT.
- **Execution:** decision on the closed candle i, trade at the open of candle i+1. 100% of capital (decision #16).
- **Switching BTC↔ETH** — one trade through the ETH/BTC pair (`direct_switch: true`): one fee `fee_rate` and one slippage `slippage_rate`, rate = open ETH / open BTC (a synthetic cross from the USDT pairs). The `--via-usdt` flag is a stress: sell and buy through USDT, two fees and two slippages.
- Entry from USDT and exit to USDT — as usual, through the USDT pair.
- **A trade** (a row in trades) is the holding period of one coin; switching BTC→ETH closes the BTC trade and opens an ETH trade.
- **Comparison:** the B&H column in the journal is buy & hold of the **first coin (BTC)**; the output additionally shows buy & hold of the second coin and 50/50.
- **Candles of the two coins** are aligned on common open times; the momentum window is counted in candles. If the coins have different gaps (Binance 2017–2019 on 4h/1h), the window stretches a little in time; on 1d there are no gaps; the command warns about gaps. For validation coins with a late start the common period begins at the start of the later coin (B&H is computed over the same period).
- **Backtest only.** The live bot cannot do rotation: the variants live in a separate config section `rotations`, and they cannot be referenced from `runtime.bots`.

## Parameters
| Parameter | Default value | Meaning | What was tried |
|---|---|---|---|
| `assets` | BTC/USDT, ETH/USDT | two coins; the first is the "base" (its B&H is in the journal) | in step 2c — BTC↔14 other coins |
| `lookback_days` | 90 | strength comparison window, days (≈3 months — a common textbook choice for momentum) | 30, 60, 90, 180 (only for a sensitivity check, not tuning) |
| `cash_filter` | false / true | exit to USDT if the leader itself falls | both |
| `direct_switch` | true | switching coins in one trade through ETH/BTC | `--via-usdt` as a stress |

Variants in the config (`rotations`, all `enabled: false`): `rotation_90` (pure), `rotation_90_cash` (with an exit to USDT); for sensitivity — `rotation_{30,60,180}` and `rotation_{30,60,180}_cash`.

## Results
Full numbers are in `results/backtests.csv` (coin `BTC+ETH`). Only the main points here: the **test part** (from 2024-02-14/15), source binance, fees from the config. The table shows returns; Sharpe is in parentheses for B&H BTC and 50/50.

| Variant | TF | Return | B&H BTC | B&H ETH | 50/50 | Drawdown (B&H BTC -53…-56%) | Sharpe (B&H BTC / 50/50) | Trades |
|---|---|---|---|---|---|---|---|---|
| rotation_90 | 1h | -22.6% | +18.0% | -39.5% | -7.0% | -71.4% | 0.09 (0.36 / 0.20) | 181 |
| rotation_90 | 4h | -4.3% | +17.0% | -39.1% | -7.2% | -68.1% | 0.23 (0.35 / 0.20) | 80 |
| rotation_90 | 1d | +16.7% | +21.9% | -36.0% | -3.0% | -64.7% | 0.37 (0.38 / 0.23) | 34 |
| rotation_90_cash | 1h | -22.5% | +18.0% | -39.5% | -7.0% | -60.1% | -0.02 (0.36 / 0.20) | 198 |
| rotation_90_cash | 4h | +9.5% | +17.0% | -39.1% | -7.2% | -55.7% | 0.28 (0.35 / 0.20) | 91 |
| rotation_90_cash | 1d | +38.1% | +21.9% | -36.0% | -3.0% | -52.3% | 0.48 (0.38 / 0.23) | 38 |

BTC↔ETH switches over the whole period (1d / 4h / 1h): rotation_90 — 130 / 298 / 602; rotation_90_cash — 71 / 157 / 346 (that is, ~14 and ~8 per year on 1d).
Whole period (1d): rotation_90 +391% / Sharpe 0.61 / drawdown -91% (B&H BTC +1319% / 0.77 / -83%; 50/50 Sharpe 0.71); rotation_90_cash +633% / 0.67 / -75%. Time (whole period): pure BTC 57% / ETH 40%; cash BTC 30% / ETH 30% / USDT 40%. On the test part the leader is almost always BTC (68%), so the rotation effect there is small.

**By year, 1d, rotation / B&H BTC.**
rotation_90: 2017 +89/+221, 2018 -83/-73, 2019 +54/+94, 2020 +387/+302, 2021 +220/+60, 2022 -78/-64, 2023 +132/+156, 2024 +62/+121, 2025 +27/-6, 2026 -39/-31 (better only in 2020, 2021, 2025).
rotation_90_cash: 2017 +89/+221, 2018 -54/-73, 2019 +118/+94, 2020 +53/+302, 2021 +89/+60, 2022 -47/-64, 2023 +69/+156, 2024 +53/+121, 2025 +49/-6, 2026 -35/-31 (better in 2018, 2019, 2021, 2022, 2025).

### Step 2: another date and Bybit (test part; Sharpe of rotation / B&H BTC / 50/50)
| Variant | TF | Run | Return / B&H BTC | Sharpe |
|---|---|---|---|---|
| rotation_90 | 4h | from 2018-01-01 | -21.9% / -13.9% | 0.08 / 0.10 / -0.05 |
| rotation_90 | 1d | from 2018-01-01 | -12.4% / -13.3% | 0.17 / 0.11 / -0.04 |
| rotation_90_cash | 4h | from 2018-01-01 | -10.7% / -13.9% | 0.08 / 0.10 / -0.05 |
| rotation_90_cash | 1d | from 2018-01-01 | +3.7% / -13.3% | 0.23 / 0.11 / -0.04 |
| rotation_90 | 4h | Bybit from 2022 | -33.2% / -41.6% | -0.28 / -0.70 / -0.54 |
| rotation_90 | 1d | Bybit from 2022 | -27.3% / -41.9% | -0.12 / -0.68 / -0.51 |
| rotation_90_cash | 4h | Bybit from 2022 | -15.0% / -41.6% | -0.09 / -0.70 / -0.54 |
| rotation_90_cash | 1d | Bybit from 2022 | -3.3% / -41.9% | 0.15 / -0.68 / -0.51 |

Check on Bybit data: the test part there is short (from 2025-06, a falling market), so rotation is "better" than B&H BTC and 50/50 by Sharpe only because both coins were falling; pure rotation is negative at the same time. Over the whole period since 2022 the pure one is worse than B&H BTC (4h -23%, 1d -18% against B&H BTC +33% / +31%); cash — 4h -0.6%, 1d +35.6% (on the level of B&H BTC, Sharpe 0.35 versus 0.36). Test part from 2018: the Sharpe of the pure rotation is not better than B&H BTC, cash 1d is better (0.23 versus 0.11).

### Step 2b: stress (test part, Sharpe)
Fee ×2 and slippage ×3 gave the same result (both add 0.1% per trade).
| Variant | TF | base | fee ×2 | delay 1 | via USDT | all together (return) |
|---|---|---|---|---|---|---|
| rotation_90 | 1d | 0.37 | 0.35 | 0.39 | 0.34 | 0.27 (-0.1%) |
| rotation_90 | 4h | 0.23 | 0.18 | 0.32 | 0.15 | 0.02 (-30.4%) |
| rotation_90_cash | 1d | 0.48 | 0.44 | 0.29 | 0.45 | 0.14 (-8.3%) |
| rotation_90_cash | 4h | 0.28 | 0.18 | 0.47 | 0.20 | 0.07 (-14.3%) |
Whole period, all together: rotation_90 1d +44% (Sharpe 0.43), 4h -38% (0.30); rotation_90_cash 1d +228% (0.52), 4h +87% (0.42). A 1-candle delay acts in different directions (on 4h cash is better, +34.7%; on 1d worse, +10.3%) — that is noise. Conclusion: the stress weakens but does not break; the pure rotation on 4h suffers most.

### Step 2c: other pairs (BTC↔coin, 1d, 14 Binance coins; Sharpe of rotation versus B&H BTC and 50/50 on the pair's common period)
| Variant | Test part: better than B&H BTC | Test part: better than 50/50 | Whole period: better than B&H BTC | Whole period: better than 50/50 |
|---|---|---|---|---|
| rotation_90 | 5 of 14 (XRP, XLM, ZEC, DASH, PAXG) | 6 of 14 (same + ADA) | 5 of 14 (BNB, ADA, SOL, ZEC, PAXG) | 5 of 14 (ADA, ETC, SOL, ZEC, PAXG) |
| rotation_90_cash | 6 of 14 (BNB, XRP, XLM, UNI, ZEC, PAXG) | 6 of 14 (XRP, ADA, XLM, UNI, ZEC, PAXG) | 5 of 14 (BNB, ADA, SOL, ZEC, PAXG) | 5 of 14 (ADA, ETC, SOL, ZEC, PAXG) |
Many "wins" come from one-off surges (ZEC, SOL) or a small difference (XLM). On LTC, TRX, ETC, LINK, XMR rotation is clearly worse than B&H BTC on the test part.

### Sensitivity to the window (test part, Sharpe; B&H BTC 1d 0.38 / 4h 0.35; 50/50 1d 0.23 / 4h 0.20)
| Window, days | pure 1d | pure 4h | cash 1d | cash 4h | cash 1d drawdown | cash 4h drawdown |
|---|---|---|---|---|---|---|
| 30 | 0.43 | 0.47 | 0.91 | 0.77 | -38.3% | -44.6% |
| 60 | 0.42 | 0.37 | 0.52 | 0.58 | -45.7% | -43.4% |
| 90 | 0.37 | 0.23 | 0.48 | 0.28 | -52.3% | -55.7% |
| 180 | 0.21 | 0.14 | 0.47 | 0.51 | -42.8% | -44.4% |
Whole period, Sharpe on 1d (B&H BTC 0.77): pure 30/60/90/180 = 0.89 / 0.76 / 0.61 / 0.63; cash = 0.98 / 0.90 / 0.67 / 0.71.
Conclusion: there is no sharp peak. For the cash variant on 1d all windows 30–180 give Sharpe 0.47–0.91 versus B&H BTC 0.38 (on 4h the 90 window is a failure, 0.28 versus 0.35). For pure rotation the result worsens monotonically as the window grows: 30/60 are better than B&H BTC, 90/180 are not. The 30 window is the best, but this is visible only on the same test part, so it cannot be used for selection. The 30 window has many switches (250 on 1d, 536 on 4h over the whole period for the pure one).

### Comparison with the champion (4h; the champion's parameters were chosen on 2023–2026, so its test part is in-sample)
| | Test part: return | Drawdown | Sharpe | Whole period: Sharpe | Drawdown |
|---|---|---|---|---|---|
| champion_btc_4h | +71.7% | -22.2% | 0.84 | 0.98 | -44.2% |
| champion_eth_4h | +97.0% | -38.4% | 0.86 | 1.06 | -49.5% |
| rotation_90_cash 4h | +9.5% | -55.7% | 0.28 | 0.66 | -79.3% |
| rotation_90_cash 1d | +38.1% | -52.3% | 0.48 | 0.67 | -75.0% |
| rotation_60_cash 4h | +52.8% | -43.4% | 0.58 | 0.97 | -74.1% |
| rotation_30_cash 4h | +92.0% | -44.6% | 0.77 | 1.00 | -78.5% |
By drawdown (whole period -74…-79% versus -44…-50%) rotation with USDT is clearly worse than the champion: the exit to USDT triggers on 90-day momentum, not on the trend. An honest comparison needs walk-forward, which does not exist for rotation.

## Conclusions
**Screening: failed (90-day window).** Criterion: on the test part Sharpe better than B&H BTC and better than 50/50 on 2 of 3 timeframes. rotation_90: better than B&H BTC on none (1d 0.37 versus 0.38, 4h 0.23 versus 0.35, 1h 0.09 versus 0.36). rotation_90_cash: better than B&H BTC and 50/50 only on 1d (0.48), on 4h (0.28 versus 0.35) and 1h (-0.02) worse than B&H BTC, i.e. 1 of 3. 2021: for pure 90 by years the win is only in 2020, 2021, 2025 (without 2021 worse than B&H BTC in 7 years of 10), over the whole period Sharpe 0.61 versus 0.77; cash-90 has only 0.67 versus 0.77, winning in the bear years 2018, 2022 thanks to USDT.

Short windows (30/60) with an exit to USDT gave the best numbers (test Sharpe 0.52–0.91, drawdown -38…-46%), but the window was "chosen" after looking at the same test part; formally they did not go through the screening. This is an idea to continue with, but not proof.

**By hypothesis points:**
1. Pure rotation beats B&H BTC, B&H ETH and 50/50 — **not confirmed** for the 90 window: it beats B&H ETH and 50/50 on 1d and 4h (test part), but does not beat B&H BTC on any TF and loses over the whole period (+391% versus +1319% on 1d). For windows 30 and 60 — partly (whole period Sharpe 0.89 / 0.76 versus 0.77).
2. The variant with USDT: smaller drawdown with a comparable Sharpe, close to the champion — **partly**: the drawdown is smaller than the pure one (-75% versus -91% on 1d), Sharpe is higher than the pure one, but far from the champion (-75% versus -44…-50%, Sharpe 0.67 versus 0.98–1.06).
3. Few switches, via-USDT weakens but does not break — **partly**: ~14 switches a year on 1d (130 in 9 years), ~33 on 4h; going through USDT costs moderately (1d test: 0.37→0.34, 0.48→0.45), but all stresses together break the pure 90 on 4h (-38% over the whole period).

**By failure criteria:**
- Only the year 2021 — **partly**: for pure 90 the win is concentrated in 2020–2021 and 2025; cash 90 wins in 5 years of 10.
- Worse than B&H BTC on the test part — **confirmed** (pure 90 on all TFs, cash 90 on 4h and 1h).
- On the 2c pairs not better than B&H BTC — **confirmed**: better only on 5–6 of 14.
- A sharp peak in the window — **no**: there is no peak, but the pure rotation worsens monotonically as the window grows, and cash-90 on 4h is a local hole.

## What to try next
- Do not develop pure rotation (always in the market): drawdowns of -90% and not better than B&H BTC.
- If continuing: the variant with USDT and a short window (30–60 days) — check on random windows and significance (code is needed for rotation), choose the window only on the train part or walk-forward.
- Rotation as a layer over the champion (the champion decides whether to be in the market, rotation — which coin) is a separate idea and a separate decision.
- Compare with 50/50, not only with B&H BTC: on the test part the leader is almost always BTC.

## Change history
- 2026-11-27: created, hypothesis written before the tests.
- 2026-11-27: check by steps 1, 2, 2b, 2c, sensitivity to the window (30/60/180; `rotation_{30,60,180}` and `rotation_{30,60,180}_cash` added to the config, `enabled: false`). Screening verdict — failed for the 90 window. Windows, significance and walk-forward were not run (there is no code for rotation).
- 2026-11-27: decision #40 — rejected; the 30-day window + USDT is left as an idea for walk-forward; the two-coin backtester stays.
