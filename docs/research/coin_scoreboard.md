# On which coins the strategy is consistently worse or better than buy & hold

**Date:** 2026-11-28  **Data:** Binance 4h, 24 validation coins (`validation_symbols`, decisions #24, #31, #32, #45)
**Script:** `docs/research/coin_scoreboard.py` (run from the project root; the backtest journal is not written)
**Status:** a summary of the studies; trading is still only BTC and ETH (#4).

## 7 checks (✓ — the strategy's Sharpe is above buy & hold; in the 7th — Sharpe on the mirror chart > 0)
1. Champion (20/150 + MA150 on BTC), full period. 2. The same on 2017-08 → 2023-11. 3. The same on 2024–2026.
4. Walk-forward of the champion's procedure (1095/182). 5. Parameters from S&P (60/200 + MA200), 2024–2026.
6. Parameters from 6 indices (5/150 without a filter), 2017–2023. 7. Mirror chart (1/coin price, filter on the mirrored BTC).

## Results
| Coin | History | 1 | 2 | 3 | 4 | 5 | 6 | 7 | Total | Sharpe full: str. / B&H | 2024–26: str. / B&H | WF | Corr. with BTC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TRX | 2018-06 → | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | **1/7** | 0.48 / 0.67 | 0.14 / 0.95 | 0.31 | 0.56 |
| PAXG | 2020-08 → | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | **1/7** | 0.25 / 0.62 | 0.59 / 0.78 | 0.86 | 0.16 |
| XMR | 2019-03 → 2024-02 | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ | ✓ | **2/7** | 0.37 / 0.64 | −0.74 / 0.02 | 0.32 | 0.68 |
| DASH | 2019-03 → | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ | 3/7 | 0.29 / 0.41 | 0.60 / 0.73 | 0.18 | 0.58 |
| LTC | 2017-12 → | ✓ | ✓ | ✗ | ✗ | ✗ | ✓ | ✓ | 4/7 | 0.31 / 0.24 | −0.07 / 0.04 | 0.28 | 0.75 |
| BNB | 2017-11 → | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | 5/7 | 1.02 / 1.17 | 0.33 / 0.32 | 1.37 | 0.64 |
| LINK | 2019-01 → | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | 5/7 | 0.78 / 0.87 | 0.36 / 0.25 | 0.34 | 0.62 |
| UNI | 2020-09 → | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | 5/7 | 0.73 / 0.58 | 0.47 / −0.10 | 0.50 | 0.55 |
| ATOM | 2019-04 → | ✓ | ✗ | ✓ | ✓ | ✓ | ✗ | ✓ | 5/7 | 0.55 / 0.36 | 0.44 / −0.32 | −0.06 | 0.58 |
| ETC | 2018-06 → | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | 6/7 | 0.44 / 0.36 | −0.35 / −0.41 | −0.31 | 0.66 |
| ZEC | 2019-03 → | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | 6/7 | 1.00 / 0.86 | 1.70 / 1.67 | 0.87 | 0.57 |
| FIL | 2020-10 → | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | 6/7 | 0.62 / 0.27 | −0.08 / −0.74 | −0.05 | 0.55 |
| XRP | 2018-05 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 0.73 / 0.55 | 1.28 / 0.70 | 0.77 | 0.59 |
| ADA | 2018-04 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 1.09 / 0.43 | 0.20 / −0.04 | 0.63 | 0.69 |
| XLM | 2018-05 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 0.81 / 0.39 | 1.04 / 0.53 | 0.52 | 0.60 |
| SOL | 2020-08 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 1.64 / 1.02 | 0.47 / −0.43 | 1.35 | 0.58 |
| **DOGE** | 2019-07 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 1.16 / 0.84 | 0.86 / 0.16 | 0.80 | **0.38** |
| AVAX | 2020-09 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 1.17 / 0.66 | 0.35 / −0.69 | 1.02 | 0.60 |
| DOT | 2020-08 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 0.92 / 0.33 | −0.01 / −1.07 | 0.34 | 0.64 |
| NEAR | 2020-10 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 1.19 / 0.72 | 1.17 / 0.23 | 1.21 | 0.57 |
| ALGO | 2019-06 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 0.67 / 0.13 | 0.62 / 0.31 | 0.22 | 0.60 |
| EOS | 2018-05 → 2025-05 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 0.18 / 0.12 | 0.45 / 0.27 | 0.01 | 0.69 |
| NEO | 2017-11 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 0.59 / 0.23 | −0.08 / −0.51 | 0.44 | 0.67 |
| XTZ | 2019-09 → | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 7/7 | 0.48 / 0.30 | 0.46 / −0.11 | −0.13 | 0.62 |

For comparison: BTC — walk-forward Sharpe 1.18, ETH — 1.06.

## Conclusions
1. **Consistently worse than buy & hold — TRX and PAXG (1 of 7), XMR (2 of 7), weakly — DASH.** TRX and gold grew smoothly and calmly, without big crashes — there is nothing to protect from, and exits from the market cost money. XMR was delisted from Binance in 2024-02.
2. **"Better than buy & hold" ≠ "makes money".** On coins that fell heavily since 2021 (DOT, NEO, EOS, XTZ, FIL, ATOM, ETC, LTC), the strategy beats buy & hold by sitting out the fall in USDT, but itself earns almost nothing: walk-forward Sharpe around zero or lower (XTZ −0.13, ATOM −0.06, FIL −0.05, ETC −0.31, EOS 0.01).
3. **Where the strategy is both better than buy & hold and earns on its own** (walk-forward Sharpe ≥ ~0.8): **BNB 1.37, SOL 1.35, NEAR 1.21, AVAX 1.02, ZEC 0.87, DOGE 0.80** (and XRP 0.77) — "swing" coins with big rallies and crashes.
4. **DOGE (experiment, #45):** 7 of 7, walk-forward 0.80, the least tied to BTC (correlation 0.38). But memecoins still must not be traded (#4): the result rests on a few hype rallies, and their repeatability is in question.
5. **All 24 coins passed the mirror test** — on all of them the strategy catches trends rather than just "riding the growth".
6. **Correlation with BTC does not explain the bad behavior** (TRX 0.56 — same as SOL 0.58; XMR 0.68). What explains it is the **character of the movement**: smooth growth without crashes — bad; a long fall without rallies — "better than the market, but in the red"; "swings" — good.

## For the idea "demo bot on several coins" (#45, for later)
Candidates from this summary: SOL, NEAR, AVAX, XRP, BNB (BNB is Binance's exchange token, it trades on Bybit, but is tied to one company). Do not take: TRX, XMR, DASH, LTC, ETC and the coins from point 2. The decision is separate, with a change to #4 and a smaller `max_position_pct`.

## Limitations
- All coins are strongly tied to BTC (except PAXG and partly DOGE) — the checks are not independent.
- Many newer coins have history from 2020 — 2017–2019 is not in it.
- The champion's parameters were chosen on BTC 2023–2026; check 3 for all coins is the same segment.
