# Futures funding: an "overheating" filter for the champion and how much "spot + short futures" earns

**Date:** 2026-11-28  **Scripts:** `docs/research/funding_fetch.py` (data), `docs/research/funding.py` (calculation; the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation. The bot does not trade futures (#3); funding here is only data.

## What funding is
With perpetual futures every 8 hours one side pays the other "funding" so that the futures price stays near spot.
Positive — leveraged buyers pay (there are more of them, the market is "overheated with optimism"), negative — sellers pay (panic).
Data: Binance USDT-M, BTC from 2019-09-10, ETH from 2019-11-27, the rate of each payment; no gaps.
We count the **sum of funding per day** (it does not depend on whether there are 3 payments a day or more) — it is known after the end of the UTC day; we carry it over to 4h candles
as a daily candle (`align_daily`, no future).

## Part A — hypothesis: an overheating filter
**Idea:** when the leveraged crowd is all in buys and pays a lot for it, the market is vulnerable (cascading liquidations). Do not hold the coin in such periods.
- **Rule (threshold from practice, nothing is tuned):** "overheating" — the mean daily funding over the last 7 days **> 0.15% per day**
  (= 0.05% per 8 hours, 5 times above the usual 0.01%, ≈ 55% per year). Champion signal × (no overheating). Funding is of **the coin itself**.
- **Checks:** (1) the champion's fixed parameters, Binance 4h, from the start of funding to the end; (2) walk-forward of the champion's procedure
  (1095/182, grid 36, the filter is the same for all variants), BTC and ETH, trading from 2020-08; (3) how many overheating episodes there are (separated by more than 90 days).
- **Criteria (set in advance):** the filter is **accepted as a candidate** only if all at once:
  1. fixed parameters: Sharpe with the filter is higher by at least 0.05 on **BTC and ETH**, drawdown is not worse by more than 5 pp;
  2. walk-forward: the same on BTC and ETH;
  3. at least **3** overheating episodes (otherwise — "not enough data").
  We do not change the threshold after the result.
- **Expectation:** most likely rejected: overheating happens at the height of a bull market (2021), and exiting then is more likely to cut profit than to save from a crash.

## Part B — measurement: "spot + short futures" (idea #30, no trading)
Buy the coin on spot and sell the same amount of perpetual futures: it hardly depends on the price, the income is funding (positive — we receive,
negative — we pay). We count, **without fees**: income for each calendar year (sum of funding, % of the position), the share of days with negative funding,
the worst 30 days in a row. Separately — a rough estimate of fees (entry and exit once a year: spot 0.1% + futures 0.055% on each side ≈ 0.3% a year).
Not included: liquidation risk of the short leg on a sharp rise (a reserve of money on the futures account is needed), exchange risk, the USDT yield. We make no decisions —
this is input for a future decision on #30.

## Results (2026-11-28, after the commit of the procedure)
Check: "no filter" = the bot's champion.

### Part B: "spot + short futures", income from funding without fees (% of the position per year)
| Year | BTC | ETH |
|---|---|---|
| 2019 (from September / November) | +2.3% | +0.8% |
| 2020 | +17.2% | +27.5% |
| 2021 | **+30.6%** | **+37.5%** |
| 2022 | +4.2% | +0.8% |
| 2023 | +7.9% | +8.3% |
| 2024 | +12.0% | +13.0% |
| 2025 | +5.1% | +4.9% |
| 2026 (through November 28) | +3.1% | +2.0% |
| On average | +11.4% per year | +13.5% per year |

Days with negative funding — 12%; the worst 30 days in a row — −1.3% (BTC) and −1.8% (ETH). Fees ≈ 0.3% a year (entry and exit once a year).

### Part A: overheating filter (7 days > 0.15% per day)
Overheating episodes: BTC and ETH — 4 each: 2020-02, 2020-07/08, **2020-11 → 2021-05** (the longest, 75–96 days), 2024-03 (2–4 days).
| Sharpe / drawdown / return | Fixed, from the start of funding | Walk-forward, from 2020-08 |
|---|---|---|
| BTC no filter | 1.02 / −43% / +765% | 1.18 / −39% / +751% |
| BTC with filter | **1.08 / −30%** / +662% | **1.27 / −28%** / +655% |
| ETH no filter | **1.21** / −50% / +2299% | **1.07** / −45% / +935% |
| ETH with filter | 0.92 / −47% / +613% | 0.79 / −47% / +303% |

### Part A criteria (set in advance)
1. Fixed: better on BTC and ETH — **no** (BTC +0.06, ETH −0.29). 2. Walk-forward — **no** (BTC +0.09, ETH −0.28).
3. Episodes ≥ 3 — yes (4 each). - **Result: rejected.**

## Conclusions
1. **The overheating filter is the same as MVRV: everything is decided by one bull market, 2020–2021.** Three episodes of four are in 2020–2021, the fourth is 2–4 days.
   On BTC exiting on overheating reduced the drawdown (−39% → −28%), on ETH it cut the growth of 2021 (return in walk-forward +935% → +303%).
   The BTC and ETH results go in different directions — by our rules this is not an effect.
2. **"Spot + short futures" earned on average 11–14% per year, but the income falls fast:** 2020–2021 — 17–38% a year, since 2022 — 1–13%,
   in 2025–2026 — only 2–5%. A lot of money came into this trade (funds, ETFs), and the price of leverage shrank. Now this is income at the level of
   stablecoin interest, but with extra risks (liquidation of the short leg on a sharp rise, exchange risk) and complexity (two accounts, moving money).
3. **For idea #30 (for later):** funding arbitrage is profitable mostly in bull years, when demand for leverage is large; in calm years it hardly
   differs from interest on USDT. Negative funding is rare (12% of days) and shallow (the worst 30 days −1.3…−1.8%).
