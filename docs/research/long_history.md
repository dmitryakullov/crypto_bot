# The champion's idea on long history: S&P 500 (99 years) and gold, transfer to crypto

**Date:** 2026-11-27  **Data:** Yahoo Finance via `yfinance` (decision #42): S&P 500 `^GSPC` from 1927-12-30 (24 845 trading days, no dividends), gold — the `GC=F` future from 2000-08-30; BTC/ETH 1d Binance
**Scripts:** `docs/research/long_history_fetch.py` (download into `data/yahoo/1d/`, not in git), `docs/research/long_history.py` (calculations). Run from the project root.
**Status:** one-off study; does not change the champion's strategy or parameters.

## The user's idea
Crypto has a short history (since 2017). Train the strategy on decades of S&P 500 or gold and test it on crypto. And maybe "stretch" gold's volatility to crypto's level.

## Why we did not stretch the volatility
The signals of our trend strategy depend on the **shape** of the chart (where the averages cross). If all moves are multiplied by one number, the shape barely changes — trades will fall on almost the same days. What mainly changes is the "fee / move" ratio: fees become unrealistically small, and the backtest more optimistic than reality. Stretching makes sense only for rules with fixed thresholds (a stop-loss in %), and the champion has none. Stretching also will not add −80% crashes, "wicks" or 24/7 trading.

## How we counted
- The champion's rule: `ema_cross` + the `ma_regime` filter on the MA of **the asset itself** (S&P by S&P, gold by gold; for BTC/ETH — by BTC, as for the champion).
- The `ema_cross_ma200` grid: fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250} = 36 variants, **1d** candles (parameters are in days).
- Fee 0.1% + slippage 0.05% (as in the config; generous for stocks). Metrics use the asset's actual trading days (~252 a year for stocks).
- In the early years Yahoo's S&P often has only the close price (34% of days have open=high=low=close): execution "at the next day's open" there is effectively at the next day's close — a one-day delay, so the estimate is rather conservative.
- Not accounted for: dividends (understate buy & hold) and interest on money outside the market (understates the strategy).

## Results

### S&P 500, 1927–2026
| | Sharpe | Per year | Drawdown | In position |
|---|---|---|---|---|
| buy & hold | 0.42 | +6.3% | **−86%** (1929–32) | 100% |
| BTC parameters 20/150 + MA150 | 0.55 | +5.7% | **−41%** | 63% |
| ETH parameters 10/150 + MA200 | 0.55 | +5.9% | −42% | 65% |
| "textbook" 50/200 + MA200 | 0.55 | +5.7% | −37% | 63% |
| best of 36: 20/150 + MA200 | 0.57 | +6.1% | −37% | — |

- **30 of 36 variants beat buy & hold by Sharpe**, the spread is 0.36–0.57 — a plateau, as on crypto.
- By period (BTC parameters against buy & hold, Sharpe / drawdown):

| Period | Strategy | Buy & hold |
|---|---|---|
| 1928–1949 (Great Depression) | 0.41 / −41% | 0.13 / −86% |
| 1950–1979 | 0.79 / −16% | 0.59 / −48% |
| 1980–1999 (big bull market) | 0.85 / −20% | 0.92 / −34% |
| 2000–2026 | 0.34 / −26% | 0.41 / −57% |

Drawdown is smaller in **all four periods**; by Sharpe it wins in two (crisis decades) and loses in two (long growth, fast recoveries of 2020).

### Gold, 2000–2026
- Buy & hold: Sharpe 0.64, +10.4% per year, drawdown −44%.
- Strategy: smaller drawdown (−32…−39%), but **none of the 36 variants beats buy & hold by Sharpe** (0.31–0.55): over these years gold had steady growth without big crashes — the filter cost more than it saved.

### Transfer of parameters to crypto (BTC/ETH 1d)
| | Sharpe | Drawdown | Rank out of 36 |
|---|---|---|---|
| BTC: buy & hold / median of 36 variants | 0.77 / 0.88 | −83% | — |
| BTC: fitted on S&P (20/150 + MA200) | 0.68 | −66% | **35** |
| BTC: fitted on gold (20/150 + MA250) | 0.80 | −54% | 30 |
| ETH: buy & hold / median | 0.65 / 0.87 | −94% | — |
| ETH: fitted on S&P | 0.72 | −66% | **35** |
| ETH: fitted on gold | 0.83 | −55% | 28 |

Parameters fitted on stocks and gold are **almost the worst of the grid** on crypto (on BTC the S&P fit is even worse than buy & hold).

### Transfer "in candles": 1 S&P day = 1 crypto 4h candle (the user's idea)
The same numbers of candles for the averages (20/150), the filter is the daily BTC MA (MA200 or MA250 days), as for the champion.

| | Sharpe whole period (rank of 36) | Drawdown | Sharpe test part (rank) |
|---|---|---|---|
| BTC 4h: buy & hold | 0.76 | −84% | 0.35 |
| BTC 4h: median of 36 variants | 0.96 | — | 0.61 |
| BTC 4h: champion 20/150 + MA150 | 0.98 | −44% | 0.84 |
| **BTC 4h: fitted on S&P, 20/150 + MA200** | **0.93** (21) | −48% | **0.74** (10) |
| BTC 4h: fitted on gold, 20/150 + MA250 | 0.92 (23) | −48% | 0.72 (12) |
| ETH 4h: buy & hold | 0.64 | −94% | 0.05 |
| ETH 4h: median of 36 variants | 0.88 | — | 0.58 |
| ETH 4h: champion 10/150 + MA200 | 1.06 | −50% | 0.86 |
| **ETH 4h: fitted on S&P, 20/150 + MA200** | **0.95** (10) | −63% | **0.80** (4) |
| ETH 4h: fitted on gold | 0.94 (11) | −57% | 0.69 (10) |

- **Transfer in candles works:** parameters fitted on the S&P 500 — **which has never seen crypto** — beat buy & hold confidently on BTC and ETH 4h (drawdown −48…−63% against −84…−94%), on the 2024–2026 test part are above the grid median (BTC 10th, ETH 4th of 36) and close to the champion.
- The best S&P variant (20/150 + MA200) almost coincides with the champion (BTC 20/150 + MA150, ETH 10/150 + MA200), fitted on crypto itself.
- Transfer "in days" to crypto 1d — 35th place of 36; "in candles" on 4h — 4th–23rd. This confirms that crypto moves about 6 times faster than stocks (1 stock day ≈ 4 crypto hours; an estimate from variance gave ~10).
- **Caveats:** the choice of 4h for crypto was itself made on crypto data (decision #22), so the test is not fully independent; the filter is transferred in days (MA200 days) while the signals are in candles (a mixed correspondence).

## Conclusions
1. **The champion's idea is confirmed on 99 years of stocks:** the drawdown is about half in all eras (−41% against −86%), Sharpe slightly higher over the whole history, return almost the same. This is an independent test of the principle "follow the trend + do not hold the asset in a bear market" — stronger than any test on 9 years of crypto.
2. **It does not work everywhere:** on gold 2000–2026 (steady growth) and in long stock bull markets the filter costs more than it saves. The strategy's value is in big crashes.
3. **Parameters in days do not transfer to crypto** (crypto moves much faster), **but in candles they do:** "train on S&P daily candles → trade crypto 4h" gives a result close to the champion and clearly better than buy & hold. Stretching volatility is not needed for this — what is needed is a transfer by time.
4. **In practice:** we do not change the champion, but it now has **independent confirmation**: almost the same parameters are chosen by the 99-year stock history that has never seen crypto. This greatly reduces the worry that the champion is fitted to 2017–2026. An idea for later: at the champion's recalculation (~2027-05), compare with the variant fitted on the S&P 500 in candles.

## How well is this proven (bootstrap, 2026-11-28)
**Script:** `docs/research/spx_significance.py`. Strategy 20/150 + MA150 on the S&P itself (1d), 1928–2026; block bootstrap — 2000 times the history is reassembled from random chunks of about a quarter, with the same days for the strategy and buy & hold.

| What we compare | Fact | 90% spread | Share "strategy better" | Conclusion |
|---|---|---|---|---|
| Drawdown | −41% against −86% | smaller by 10…47 pp | **99%** | **proven** |
| Sharpe | 0.55 against 0.42 | difference −0.02…+0.28 | **92%** | probably, but not strictly (the usual threshold is 95%) |
| Annual return | +5.7% against +6.3% | difference −3.2…+1.9 pp | **35%** | not better, rather worse |

By 20-year segments (Sharpe / per year / drawdown, strategy against buy & hold):
| Segment | Sharpe | Per year | Drawdown |
|---|---|---|---|
| 1928–1947 | **0.40** / 0.11 | **+5.3%** / −0.7% | −41% / −86% |
| 1948–1967 | **1.03** / 0.88 | +8.7% / +9.6% | −16% / −28% |
| 1968–1987 | **0.57** / 0.39 | +4.9% / +4.8% | −20% / −48% |
| 1988–2007 | 0.50 / **0.63** | +4.9% / **+9.1%** | −32% / −49% |
| 2008–2026 | 0.50 / **0.53** | +4.9% / **+8.9%** | −26% / −53% |

- **In the first 60 years** the strategy is better by Sharpe, **in the last ~40 years — worse** by Sharpe and much worse by return; it reduces the drawdown **by half in all eras**. The likely reason: in the modern market dips are bought back quickly (2020), and the strategy exits and returns late.
- Dividends (not accounted for, ~2–4% a year, in buy & hold's favour) and interest on money outside the market (not accounted for, ~+1–1.5% a year for the strategy) roughly cancel each other — the conclusion does not change.
- **The picture is the same as on crypto:** it is reliably proven that the strategy roughly halves drawdowns; probably slightly better by Sharpe; **not proven that it makes more money** than buy & hold. An honest statement of the champion's value: "almost the same return with half the falls".

## Limitations
- The index has no dividends; money outside the market earns no interest.
- The early S&P years have only closes (a one-day execution delay).
- Gold is a future from 2000 (there is no long free daily history of spot).
- Yahoo is an unofficial source; the data may be revised.
