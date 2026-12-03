# Long in a bull market, short in a bear market: champion + short future

**Date:** 2026-11-29  **Script:** `docs/research/long_short.py` (the backtest journal is not written)
**Status:** procedure and criteria were written **before** the calculation. This is a study on history (decision #51): no orders, the bot does not change.

## Idea (the user)
Right now in a bear market the champion sits in USDT and earns nothing. Question: if in a bear market we hold a **short** on a perpetual
future, will it earn more on the fall than it loses on sharp bounces? And what happens with leverage?

## Rules (nothing is fitted — the champion's parameters)
Signals are computed on a closed 4h candle, the trade is at the next candle's open (as in the backtest).
- **Bull** = champion signal 1 (fast EMA above slow **and** daily BTC above its average) → hold the coin.
- **Bear** = fast EMA below slow **and** daily BTC below its average (both "down") → hold a **short**.
- Everything else (the signals disagree, or the averages are not computed yet) → USDT.
- The champion's parameters: BTC 20/150 + MA150, ETH 10/150 + MA200; the filter is on BTC (as in the bot).

## Variants
| Variant | Bull | Bear | Role |
|---|---|---|---|
| **A. Champion** | spot 100% | USDT | baseline for comparison |
| **B. Long/short 1x** | spot 100% | short future 1x | **main hypothesis** |
| C. Always in the market 1x | spot 100% | short 1x **whenever the champion is out of the market** | observation |
| D. Long/short 2x | future long 2x | short 2x | observation ("just to see") |
| E. Long/short 3x | future long 3x | short 3x | observation |

## Execution model (our own function in the script, `bot/backtest.py` is not touched)
- **Spot:** fee 0.1%, slippage 0.05% (as in the backtest). Check: variant A must match the champion's `run_backtest`.
- **Future (USDT, perpetual):** fee 0.055% (Bybit taker), slippage 0.05%. The position is opened for the whole capital:
  size = leverage × capital at entry, the number of coins does not change afterwards (as in reality, no adding).
- **Funding:** real Binance history, every 8 hours: at a positive rate the long pays and the short receives; at a negative rate — the opposite.
  Amount = quantity × candle open price × rate.
- **Liquidation** (isolated margin = the whole capital): if by the candle's high (for a short) or low (for a long) the capital falls to
  the maintenance margin of 0.5% of size — the position is liquidated, **capital = 0, the strategy is over**. The future's price = Binance spot price
  (futures have their own "wicks" — this is optimistic).
- Not accounted for: transfers between accounts (Bybit has a unified account), exchange risk, yield on USDT, ADL.

## Checks
1. **Period with real funding** (BTC from 2019-09-10, ETH from 2019-11-27, to the end of the data), Binance 4h, the champion's fixed parameters:
   Sharpe, drawdown, return, breakdown by year; separately — **shorts only**: how many trades, share of winners, total result, worst trade.
2. **Robustness:** the champion's whole grid (fast {10,20,30} × slow {50,100,150} × MA {100,150,200,250} = 36), the same period: in how many
   sets B beats A by Sharpe.
3. **Bybit from 2022-01-01** (Bybit candles, Binance funding): A against B.
4. **Estimate 2017-08 → 2019-09** (without real funding: a rate of 0.01% per 8 hours, "neutral" on Binance and Bybit) — the 2018 bear market.
   For information only, not part of the criteria.

## Criteria for variant B (set in advance)
B is a **candidate** (a reason to think about futures further) only if all of these hold:
1. Check 1: B's Sharpe is higher than A's by at least **0.05** on **BTC and ETH**, drawdown no worse by more than **5 pp**;
2. Check 2: B beats A by Sharpe in at least **24 of 36** sets on BTC **and** on ETH;
3. Check 3 (Bybit): B's Sharpe is no lower than A's on BTC and ETH;
4. The shorts on their own are in profit (total result of shorts > 0) on BTC and ETH in check 1.
Variants C, D, E are observation only, no criteria. Thresholds are not changed after the result.

**Important:** the champion's parameters were selected on 2023–2026 (decision #22), so check 1 is partly "in-sample"; check 2 (the whole grid) softens this.

## Expectation (written before the calculation)
Most likely a **mixed or negative** result: crypto grows on average, and in bear markets there are sharp bounces of +30–50% on which
a trend short loses. A short may help in the long 2022 bear market but hurt in 2019–2020 (the COVID crash and fast reversal).
With 2–3x leverage we expect a much larger drawdown and possibly liquidations.

## Results (2026-11-29, after committing the procedure)
Check: variant A matched the bot's champion to the cent.

### Check 1: from the start of funding (BTC 2019-09, ETH 2019-11), Binance 4h. Sharpe / drawdown / return
| Variant | BTC | ETH |
|---|---|---|
| A. Champion | **1.02** / −43% / +769% | 1.21 / **−50%** / +2299% |
| B. Long/short 1x | 0.93 / **−36%** / +919% | **1.27** / −64% / +5414% |
| C. Always in the market 1x | 0.84 / −61% / +693% | 0.98 / −70% / +1682% |
| D. Long/short 2x | 0.76 / −70% / +709% | 1.15 / −88% / +9926% |
| E. Long/short 3x | 0.77 / **−86%** / +387% | 1.18 / **−96%** / +10414% |
| buy & hold | 0.71 / −77% / +491% | 0.84 / −81% / +1053% |

**Shorts only (variant B):** BTC — 54 shorts, 26% winners, together +17%, best +47%, worst −10%;
ETH — 49 shorts, 37% winners, together +130%. The short received funding (BTC ≈ +30% of starting capital over 7 years).
With 2–3x leverage **the long pays funding** in a bull market — this is the main expense. There were no liquidations:
the trend short closes before the price rises 33–100%.

**By year (return, %), BTC:**
| | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| A. Champion | −4 | +131 | +24 | −7 | +65 | +102 | −7 | +9 |
| B. Long/short 1x | −2 | +138 | +35 | **+13** | +42 | +68 | −8 | **+30** |
| E. 3x | −14 | +155 | −35 | −5 | +68 | +101 | −37 | +70 |

**ETH:**
| | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| A. Champion | +0 | +196 | +181 | +0 | +32 | +31 | +58 | +6 |
| B. Long/short 1x | +13 | +232 | +93 | **+73** | +27 | +35 | +63 | **+57** |
| E. 3x | +38 | +554 | **−51** | +205 | +36 | +19 | +86 | +162 |

### Check 2: the whole grid (36 sets)
- BTC: B beats A by Sharpe in **0 of 36** (median −0.23, from −0.42 to −0.04).
- ETH: B is better in **24 of 36** (median +0.04, from −0.08 to +0.22). No liquidations.

### Check 3: Bybit from 2022
- BTC: A 1.01 / −22% / +215%, B 0.85 / −35% / +236%.
- ETH: A 0.85 / −38% / +200%, B **1.09 / −37% / +585%**.

### Check 4 (estimate 2017-08 → 2019-09, rate 0.01%, not a criterion)
BTC: A 0.85 / −34%, B 0.90 / −51%; ETH: A 0.47 / −35%, B 1.33 / −48%. Shorts earned in 2018 (BTC +20%, ETH +166%),
but the drawdown grew.

### Criteria (set in advance)
1. Sharpe +0.05 and drawdown ±5 pp on BTC and ETH — **no** (BTC −0.09; ETH +0.06, but drawdown −64% against −50%).
2. Grid ≥ 24 of 36 on BTC and ETH — **no** (BTC 0 of 36, ETH 24).
3. Bybit: Sharpe no lower on BTC and ETH — **no** (BTC 0.85 against 1.01).
4. Shorts in profit on BTC and ETH — yes.
**Outcome: rejected.**

## Conclusions
1. **On BTC the short does not help — in none of the 36 sets.** The shorts are slightly in profit in total (+17% over 7 years), but 3 of 4 shorts lose:
   in bull years (2023–2024) short pullbacks switch on the short, and it loses on the reversal upward. The short earns only in a long bear
   market (2022 +13% against −7%, 2026 +30% against +9%). The extra return is smaller than the extra swings, so Sharpe is lower.
2. **On ETH the short earned well** (+130% on shorts, higher Sharpe on both Binance and Bybit), but this is a result found **after** the calculation:
   ETH has been weaker than BTC for years since 2022 (decision #40), so shorting ETH is a bet on what has already happened. The drawdown is also larger
   (−64% against −50%). "Short only ETH" can be tested only as a new pre-registered hypothesis, preferably on future data.
3. **"Always in the market" (C) is the worst apart from leverage:** a short at every moment when the champion is out of the market catches all the bounces — drawdown −61…−70%.
   The "both signals down" rule (B) filters out some of the bad shorts.
4. **2–3x leverage increases return on ETH, but the drawdown is −88…−96%** — almost wiping out the account along the way. On BTC with 3x the return is even lower
   than without leverage (+387% against +769%): losses in drawdowns are not recovered, and a leveraged long pays funding. The year 2021 with 3x: BTC −35%, ETH −51%.
   There were no liquidations, but only because the model uses the spot price; futures have their own "wicks".
5. **We change nothing for the bot:** the champion stays spot; futures are not needed in the bot (#51).

## Addendum: the champion with a long on a 1x future instead of spot (2026-11-29, measurement, script `long_futures.py`)
The user's question: if we hold the same position with a future (lower fee), do we gain? The signals are the same, no shorts, from the start of funding.
| Sharpe / drawdown / return | BTC | ETH |
|---|---|---|
| Spot (champion) | **1.02 / −43% / +769%** | **1.21 / −50% / +2299%** |
| Future 1x, taker 0.055% | 0.79 / −50% / +388% | 0.99 / −54% / +1129% |
| Future 1x, maker 0.02% | 0.80 / −50% / +409% | 1.00 / −54% / +1180% |

- **The fee saving is tiny:** ≈ 7–8 trades a year × 2 × (0.1% − 0.055%) ≈ 0.7% a year.
- **The funding paid by the long is large:** BTC **+21% per year**, ETH **+28% per year** of the position over the time the champion is in the market
  (41% and 39% of the time). This is twice the average funding (11–14%, `funding.md`): a trend strategy holds the long precisely in a bull market,
  when the price of a long is highest. The strongest year is 2021: BTC +24% on spot against −6% on the future.
- Even limit orders (maker) change almost nothing. **Outcome: a long on spot is better than a future by about a factor of two in return.**
