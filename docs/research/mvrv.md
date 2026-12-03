# Hypothesis: the on-chain indicator MVRV helps the champion exit near cycle tops

**Date:** 2026-11-28  **Script:** `docs/research/mvrv.py` (Coin Metrics Community data, cache `data/coinmetrics/`; the backtest journal is not written)
**Status:** hypothesis; procedure and criteria were written **before** the calculation.

## What MVRV is
MVRV = market capitalisation / "realised" capitalisation. Realised is the sum of all coins at the price at which each coin
last moved between wallets ("the average purchase price of all holders"). A high MVRV means holders are in big profit
(historically near tops), below 1 — on average at a loss (near the bottom). Source: the Coin Metrics Community API, `CapMVRVCur`, BTC, daily values
from 2010. A day's value is known after the end of the UTC day — we carry it to 4h candles as a daily candle (`align_daily`, no future).

## The main trap
The popular thresholds (**above 3.5 — overheated**, below 1 — bottom) were derived "by eye" from the 2011–2017 cycles. The indicator itself was published
in **October 2018** (Mahmudov, Puell). So **the honest segment is 2018-10-01 → end of data**: the thresholds were not fitted to it in advance.
The years before 2018 are for reference only (there the thresholds "know the answer").

## Variants
- **Main — an overheating filter for the champion:** the champion's signal × (BTC MVRV ≤ 3.5). When MVRV is above 3.5 — we exit to USDT and do not enter;
  when it is again ≤ 3.5 and the champion's signal is 1 — we enter. For ETH — the same **BTC** MVRV (as the MA filter looks at BTC).
- **For reference (no criteria):** a pure "value" strategy on MVRV — buy when MVRV < 1, sell when MVRV > 3.5 (BTC, from 2013 on Bitstamp and from 2017 on Binance).

## Checks (honest segment)
1. **Fixed parameters** of the champion (BTC 20/150 + MA150, ETH 10/150 + MA200), Binance 4h, 2018-10-01 → end: with and without the filter.
2. **Walk-forward of the champion's procedure** (1095/182, grid of 36 variants) with and without the filter (the filter is the same for all variants), BTC and ETH, trading from 2020-08.
3. We show **how many days** MVRV was above 3.5 on the honest segment — how much the result means at all depends on this.
For reference: Bitstamp 2013–2017 (the thresholds there are "in-sample").

## Criteria (set in advance)
The filter is **accepted as a candidate** only if all of these hold:
1. fixed parameters, 2018-10 → end: Sharpe with the filter is higher by at least 0.05 on **BTC and ETH**, drawdown no worse by more than 5 pp;
2. walk-forward: the same on BTC and ETH;
3. MVRV was above 3.5 on the honest segment in at least **two different episodes** (separated by more than 90 days) — otherwise the result rests on a single case
   and is recorded as "not enough data", not "accepted".
Otherwise — **rejected** or "not enough data". The 3.5 threshold is not changed after the result.

## Expectation (written in advance)
After 2018 MVRV seems to have risen above 3.5 only in early 2021 (at the 2021-11 peak and in 2024–2025 — below). So the filter will trigger
once — probably "not enough data"; and the exit in early 2021 may have missed the last upward push.

## Results (2026-11-28, after committing the procedure)
Check: "no filter" = the bot's champion. BTC MVRV: 2010-07 → 2026-11, now 1.13; the maximum after 2018-10 — 3.96.

**Episodes of MVRV > 3.5:** before 2018-10 (the thresholds come from here) — 2010–2011, 2013-03/04, 2013-11/12, 2017-06, 2017-12 (every cycle top).
**On the honest segment — only one:** 2021-01-06 → 2021-03-19 (25 days). At the 2021-11 peak and in 2024–2025 MVRV did not reach 3.5.

| Sharpe / drawdown / return | No filter | With the MVRV ≤ 3.5 filter | Buy & hold |
|---|---|---|---|
| BTC, fixed, 2018-10 → end | 1.16 / −44% / +1814% | 1.18 / −44% / +1786% | 0.75 / −77% |
| ETH, fixed | 1.13 / −50% / +2933% | 1.18 / −50% / +3279% | 0.70 / −81% |
| BTC, walk-forward (from 2020-08) | 1.18 / −39% / +751% | 1.23 / −36% / +828% | — |
| ETH, walk-forward | **1.07** / −45% / +935% | 0.98 / −45% / +653% | — |

For reference, the pure value strategy (buy at MVRV < 1, sell at > 3.5): Bitstamp from 2013 — 1.03 / −67%, **2 trades**;
Binance from 2017 — 0.93 / −67%, **1 trade**.

### Criteria (set in advance)
1. Fixed: Sharpe +0.05 on BTC and ETH — **no** (BTC +0.02, ETH +0.05). 2. Walk-forward — **no** (BTC +0.05, ETH −0.09).
3. Overheating episodes on the honest segment ≥ 2 — **no (1)**.
- **Outcome: rejected** (and in any case — not enough data: everything rests on a single episode of 2021).

## Conclusions
1. **MVRV "marked" the tops well before 2018 — but the thresholds were fitted to them.** After the indicator's publication the 3.5 threshold triggered once
   (early 2021), and the real tops of 2021-11 and 2025 passed at an MVRV of about 2.5–3 — the threshold **missed** them: the cycles are getting milder.
2. **One episode is not statistics:** on BTC the effect is slightly positive, on ETH in walk-forward — negative. This is exactly "not enough data".
3. **The pure value strategy is 1–2 trades in 9–13 years:** pretty on a chart, but impossible to test.
4. **In practice:** we do not add it to the bot. On-chain indicators with thresholds from past cycles are the same trap as the halving calendar (#44):
   few cycles, and the market changes.
