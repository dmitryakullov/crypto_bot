# Fear & Greed Index and BTC

**Date:** 2026-11-27  **Data:** Crypto Fear & Greed Index (alternative.me), 2018-02-01 → 2026-11-27, 3218 days; BTC/USDT 1d Binance
**Scripts:** `docs/research/fear_greed_fetch.py` (download the index into `data/feargreed/fng.csv`, not in git), `docs/research/fear_greed.py` (calculations). Run from the project root.
**Status:** one-off study, not a strategy; not written to the backtest journal.

## The user's questions
1. If the index is extremely high ("greed") — is a reversal down coming soon? If it is extremely low ("fear") — is growth more likely?
2. If the index repeats the price — maybe it **leads** it?

## Data source
- **alternative.me** — `https://api.alternative.me/fng/?limit=0&format=json`: free, no key, one value per day (0 — extreme fear, 100 — extreme greed), timestamp 00:00 UTC, history from 2018-02-01, 2 gaps (the largest is 4 days).
- The methodology is closed (volatility, momentum/volume, social networks, BTC dominance, search queries); the history can be checked against only one source.
- An alternative is the CoinMarketCap index (needs an API key).

## 1. BTC return after different index values
Entry at the close of the day with this value. An "episode" is consecutive days in a group (the honest sample is episodes, not days: the 30/90-day windows overlap).

| Index | Episodes | After 30 days: mean / median / positive | After 90 days: median / positive |
|---|---|---|---|
| all days | — | +3.7% / +1.5% / 53% | +3.6% / 53% |
| 0–10 panic | 42 | +4.1% / +4.3% / 61% | +13.3% / 57% |
| 11–24 extreme fear | 150 | +3.0% / +1.7% / 57% | −5.9% / 43% |
| 76–89 extreme greed | 80 | +6.8% / +0.5% / 50% | +3.9% / 53% |
| 90–100 euphoria | 18 | +31.3% / +22.4% / 88% | +106.8% / 81% |

- **"Greed → reversal" is not confirmed**, rather the opposite: after euphoria BTC on average kept rising. But 67 of the 72 euphoria days are 2020–2021 (~14 episodes): euphoria went together with the bull market.
- **2023–2026 is different:** after 76–89 the median after 30 days is −2.6% (positive 39%), after 90 days 35% positive — the "reversal" works a little, but there are 32 episodes, and behavior changes from cycle to cycle.
- **"Fear → growth"** — only for deep panic (0–10); ordinary extreme fear (11–24) after 90 days is worse than an average day (fear lasts for months in bear markets 2018, 2022).
- The correlation of the index with BTC growth over the **past** 30 days is **+0.70**, with the **next** 30 days **+0.12** — the index mostly repeats the price, and the weak link with the future is "continuation", not reversal.

## 2. Does the index lead the price? — No, it lags by a day
Correlation of the index change (label D) with the BTC return of day D+k:

| k | meaning | correlation |
|---|---|---|
| −2 | price the day before yesterday → index today | −0.09 |
| **−1** | **price yesterday → index today** | **+0.58** |
| 0 | the same day | +0.02 |
| +1 | index today → price tomorrow | +0.01 |
| +2…+5 | → price in 2–5 days | −0.01…+0.03 |

- The value labeled "day D, 00:00 UTC" is computed from what the market did **yesterday** (day D−1). There is practically no link with the future.
- **Forecast of tomorrow's return** (linear model, training up to 2024-04, test after): past price only — sign guessed 50.0%; price + index — 49.2% (worse: fitting noise); index only — 49.1%. All at coin-flip level.
- **Practical conclusion about timing:** the value labeled D can be used from the start of day D — there is no look-ahead (in part 1 we were even more careful: "known by the end of the day").

## Conclusion
- The index is a **thermometer** of sentiment, not a forecast: it shows well what the market has already done, but not what it will do. Beyond the price itself it adds nothing on the daily scale.
- Our champion already follows the price trend — the index would most likely duplicate it.
- **We are not making a separate strategy on the index for now.** If needed — a feature for future ML or a "deep panic only" filter with the hypothesis in the passport before tests (sample ~42 episodes).

## Limitations
- Daily data only (the index updates once a day), BTC only, Binance only.
- One source of the index with a closed methodology; the methodology may have changed.
- The tables describe the past and are not a forecast or advice.
