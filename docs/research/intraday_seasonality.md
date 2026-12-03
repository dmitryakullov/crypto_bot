# Crypto daily rhythm: volatility by UTC hour and day of week

**Date:** 2026-11-27  **Data:** Binance 1h, BTC/USDT and ETH/USDT, 2020-01-01 → 2026-11-27
**Script:** `docs/research/intraday_seasonality.py` (run from the project root, needs 1h candles)
**Status:** one-off study, not a strategy; not written to the backtest journal.

## Question
Are there hours of the day (UTC) when crypto is noticeably more or less volatile — for example during the US day or in Asia?

## How we counted
- Hour volatility = |ln(close/open)| in %, mean per hour ÷ mean over all hours (1.00 — the average hour).
- Volume = median volume in USDT per hour ÷ overall median.
- Stability: the same profile separately for 2020–22, 2023–24, 2025–26, and the correlation of profiles between them.
- Direction: mean return per hour and t-statistic (mean ÷ standard error).

## Results (BTC; ETH almost the same)

| UTC time | CET winter / CEST summer | Volatility | Volume | What is happening |
|---|---|---|---|---|
| **13–16** | 14–17 / 15–18 | **1.20–1.41** (peak at 14) | **1.5–1.8** | US exchange open, US economic data |
| 00–01 | 01–02 / 02–03 | 1.04–1.12 | ~1.0 | daily candle close, morning in Asia |
| 08 | 09 / 10 | 0.95 | 1.0 | Europe opens |
| **03–07** | 04–08 / 05–09 | **0.77–0.87** (minimum at 4) | 0.77–0.82 | the quietest time |

- **Days of the week (volatility / volume):** weekdays ~1.10 / ~1.17; **Saturday 0.70 / 0.60**, Sunday 0.82 / 0.66 (BTC; ETH 0.76/0.66 and 0.86/0.73).
- **Stability:** the correlation of profiles between periods is 0.64–0.93 — the rhythm holds. **The US influence is growing:** volatility at 14 UTC 1.25 (2020–22) → 1.58 (2023–24) → 1.65 (2025–26), probably because of US bitcoin ETFs. The spike at 00 UTC, on the contrary, has weakened (1.22 → 0.98).
- **Daylight saving time:** the US clocks change, so the "American" peak in UTC comes an hour earlier in summer than in winter; averaged over the year it is smeared across 13–16 UTC.

## Price direction by hour — almost random
- 21–22 UTC stand out (mean return +0.03…+0.045% per hour, t ≈ +2.2…+2.9) and 23 UTC (−0.026…−0.028%, t ≈ −1.5…−2.0).
- But 24 hours were tested: among 24 tests, 1–2 "significant" ones almost always appear by chance. And an average gain of +0.04% per hour is 5 times smaller than the fee for entry and exit (~0.2%).
- **Conclusion: you cannot make money on the "hour of the day" by direction.**

## What this means for the project
- **A separate "by hours" strategy — no:** it needs frequent trading, and fees would eat the gain (as with scalping, decision #11).
- **Almost no change for the 4h bot:** candles open at 0, 4, 8, 12, 16, 20 UTC, and the position is held for days.
- **May be useful:**
  - if stop-losses appear — remember that the sharpest moves come more often at 13–16 UTC on weekdays;
  - in future ML — "hour of the day" and "day of the week" features for volatility forecasting;
  - for the position-sizing layer — volatility is uneven across hours; when measured on 1h it is seasonality, not a "new market regime".

## Testing an idea: trade a sideways range during quiet hours on 15–30m (2026-11-27)
**The user's idea:** in quiet hours (03–07 UTC) the market is calmer — maybe on 15m/30m we can trade "edge to edge" of the range there?
**Script:** `docs/research/quiet_hours_range.py`. Binance 1h data from 2023-01 (we have no 15m candles, decision #11). Round-trip "buy — sell" costs 0.3% (fee 0.1%×2 + slippage 0.05%×2).

| | BTC hour range (median) | BTC hour net | ETH range | ETH net |
|---|---|---|---|---|
| quiet 03–06 UTC | 0.40% | 0.16% | 0.55% | 0.21% |
| noisy 13–16 UTC | 0.75% | 0.27% | 0.97% | 0.36% |
| the whole 03–07 UTC block (4 hours) | 0.83% | 0.31% | 1.14% | 0.43% |

- **Price reversion:** the correlation of an hour's return with the next hour in quiet hours is **−0.04** for BTC, −0.02 for ETH (the price goes back slightly more often — looks like a sideways market); in noisy hours +0.01 / +0.02 (the move slightly continues). The direction matches the idea.
- **But the effect is tiny:** after a 0.3% move the expected pullback in the next hour is ≈ 0.01% — about 25 times smaller than the 0.3% costs. To pay for a round trip in a quiet BTC hour you would have to buy almost at the low and sell almost at the high of the hour (range 0.40%), which is unrealistic. On 15–30m the range is even smaller and the costs are the same.
- **Conclusion: does not work on spot with a 0.1% fee.** It could work only with a fee several times lower (market making with limit orders, ~0.02% or less) — not our case. Switching to 15m/30m for this is not needed (decision #11 stands).
- **What remains of the idea:** the "quiet hours only" filter can be tried as a variant of a mean-reversion strategy on 1h/4h (large deviations of 3–5%, not ordinary swings) — marked in the journal and accepted only if it is better both on the test part and on other coins (#21).

## Limitations
- Binance only and BTC/ETH only; other coins and exchanges were not tested.
- Candle time is the hour's open time in UTC.
- Binance volume is ≈ 3 times Bybit's, but only the relative profile matters here.
