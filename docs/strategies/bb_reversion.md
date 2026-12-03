# Mean reversion with Bollinger bands (`bb_reversion`)

**Status:** **rejected** (decision #37, 2026-11-27): failed step 1 (screening), there is no "raw" effect on 4h even without fees
**Code:** `bot/strategy/bb_reversion.py`
**Created:** 2026-11-27  **Updated:** 2026-11-27

## Idea and hypothesis
A strategy of a "different type" from decision #21: it does not follow the trend, but buys **dips** — when the price has gone
too far down from its moving average — and sells when the price has returned to the average.

**Hypothesis (written before the tests):** after a sharp deviation downward the price more often partly returns than
keeps falling (crowd overreaction, liquidations, stop-loss "dust"). Especially in a bull market,
where dips are bought quickly.
1. The strategy earns at moments when the champion (trend) is out of the market or losing — it **errs at different moments** than `ema_cross`. Expectation: the correlation of daily returns with the champion is clearly below 1, and in sideways markets (2019, 2023) it is better than the champion.
2. The variant **with the `ma_regime` filter** (daily BTC above MA200) is better than the plain one: in a bear market dips more often continue ("falling knife").
3. The share of profitable trades is high (expected 55–70%), trades are short; the average loss is larger than the average profit — normal for such a strategy.
4. Time in position is small (expected 10–30%), so the return is lower than buy & hold; what matters is Sharpe and drawdown.

**Hypothesis failure:** on the test part Sharpe is lower than buy & hold almost everywhere; or double fees eat the profit (too frequent short trades); or the strategy works only on 1h but not on 4h/1d (more likely luck); or on the validation coins the result is worse than on BTC/ETH.

## Rules
- **Average:** SMA over `period` candles of closing prices; **bands:** average ± `num_std` × standard deviation of closes over the same `period` candles (ddof=0, as in Bollinger; over candles 0..i, no future).
- If the window has a NaN in the price (a hole in the data), we are out of position; after the hole a new entry signal is needed.
- **Entry:** the candle closes below the lower band, no position → buy at the next candle's open.
- **Exit:** the candle closes at or above the average, there is a position → sell at the next candle's open.
- The state is kept between signals. There is no stop-loss (in the plain variant this is the main risk — see hypothesis 2).
- **Position size:** 100% of capital (decision #16).
- Until the bands are computed (the first `period` candles) we are out of position.

## Parameters
| Parameter | Default value | Meaning | What was tried |
|---|---|---|---|
| `period` | 20 | window of the average and deviation, candles (Bollinger classic) | — |
| `num_std` | 2.0 | band width in standard deviations (classic) | — |

Variants in the config (both `enabled: false`):
- `bb_reversion` — plain;
- `bb_reversion_ma200` — with the `ma_regime` filter (BTC > MA200d), like the champion.

The variant "enter only in quiet hours 03–07 UTC" (`docs/research/intraday_seasonality.md`) is **not** tested yet, to avoid multiplying variants (#21).

## Results
Full numbers are in `results/backtests.csv`. Only the main points here: the **test part** (from 2024-02), Binance, fees from the config. Variant: plain / MA200 (`bb_reversion_ma200`).

| Variant | Coin | TF | Return | B&H | Drawdown | B&H dd. | Sharpe | B&H Sharpe | Trades | Profit. | In pos. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| plain | BTC | 1h | -80.8% | +18.0% | -83.3% | -55.7% | -1.94 | 0.36 | 468 | 56% | 28% |
| plain | BTC | 4h | -32.8% | +17.0% | -42.1% | -54.8% | -0.38 | 0.35 | 113 | 61% | 27% |
| plain | BTC | 1d | -9.7% | +21.9% | -42.6% | -53.0% | -0.01 | 0.38 | 18 | 72% | 25% |
| plain | ETH | 1h | -79.2% | -39.5% | -83.7% | -69.1% | -1.21 | 0.05 | 472 | 62% | 27% |
| plain | ETH | 4h | -63.8% | -39.1% | -69.5% | -68.0% | -0.70 | 0.05 | 107 | 61% | 27% |
| plain | ETH | 1d | -54.0% | -36.0% | -66.7% | -67.6% | -0.46 | 0.10 | 17 | 53% | 34% |
| MA200 | BTC | 1h | -53.2% | +18.0% | -57.0% | -55.7% | -1.21 | 0.36 | 294 | 55% | 16% |
| MA200 | BTC | 4h | -15.4% | +17.0% | -22.9% | -54.8% | -0.23 | 0.35 | 73 | 58% | 14% |
| MA200 | BTC | 1d | +21.5% | +21.9% | -20.7% | -53.0% | 0.61 | 0.38 | 12 | 83% | 9% |
| MA200 | ETH | 1h | -56.0% | -39.5% | -62.6% | -69.1% | -0.83 | 0.05 | 289 | 61% | 16% |
| MA200 | ETH | 4h | -28.7% | -39.1% | -42.7% | -68.0% | -0.29 | 0.05 | 69 | 55% | 14% |
| MA200 | ETH | 1d | +4.6% | -36.0% | -34.2% | -67.6% | 0.19 | 0.10 | 18 | 50% | 15% |

**Screening (step 1):** by Sharpe only 2 cells out of 12 are above B&H (MA200 on 1d: BTC and ETH, both with 12-18 trades). The other 10 are worse. Steps 2, 3, 3b were not done; diagnostics were done.

**Diagnostics (test part, Binance):**
- Fee (MA200, test-part Sharpe; B&H Sharpe in parentheses): BTC 1d: fee x0 0.68 / x1 0.61 / x2 0.54 (0.38); ETH 1d: 0.24 / 0.19 / 0.13 (0.10); BTC 4h: 0.05 / -0.23 / -0.51 (0.35); ETH 4h: -0.12 / -0.29 / -0.47 (0.05). Plain 4h without fees: BTC -15.8% (Sharpe -0.08), ETH -55.1% (-0.51). That is, **there is no "raw" effect on 4h even without fees**; on 1d the plus is small and holds at x2 (BTC 18.6%, ETH +0.9%), but that is 12-18 trades.
- Other coins, 4h, 14 coins (test part): plain — beat B&H by return on 7, by Sharpe on 3, smaller drawdown on 14; median return -22.4%, median Sharpe -0.03. MA200 — by return 7, by Sharpe 5, smaller drawdown on 14; median return -8.6%, Sharpe 0.03. "Beating" by return is almost always where the coin itself fell (SOL, UNI, ETC, ADA, LTC, XMR, LINK), i.e. it is the "less time in the market" effect, not mean reversion. On rising coins (XRP, TRX, ZEC, DASH, PAXG) the strategy loses heavily.
- Trades (trades.csv, whole period, not only the test part): share of profitable 59-65%, average duration 7-15 candles (median 5-14); but the average loss is 2-3 times the average profit: BTC 4h plain +2.4% / -5.1%, ETH 4h +2.9% / -7.0%, BTC 1d MA200 +5.7% / -11.6%. Worst trade: 4h BTC -30.8%, ETH -46.6%, BTC 1d -38.4%. Trades worse than -10%: 1h 1-3%, 4h 2-9%, 1d 13-23% (on 1d the knife falls deep and long).
## Conclusions
Verdict: **does not work** as a standalone strategy; the idea with the filter is partly alive only as a drawdown reduction.
- **The failure criterion "Sharpe below B&H almost everywhere" — confirmed:** 10 of 12 cells are worse than B&H. The best two cells (MA200, 1d) give Sharpe 0.61 / 0.19 on 12-18 trades — too few for a conclusion.
- **The criterion "double fees eat the profit" — partly:** on 4h and 1h immediately (on 4h it is negative even at zero fees, ~110 trades/test part); on 1d x2 survives.
- **"Works only on 1h but not on 4h/1d" — no**, on the contrary: on 1h it is the worst (Sharpe -1.2…-1.9), the best on 1d.
- **"On the validation coins worse than on BTC/ETH" — no/ambiguous:** on 14 coins the medians are near zero, slightly better than on ETH; but beating B&H by Sharpe is only 3-5 of 14.
- **Hypothesis 1 (errs at different moments, sideways markets 2019 and 2023):** partly. 2023: plain BTC 1d +44.4% (B&H +155.6%), MA200 BTC 1d +38.7%; 2019: BTC 1d plain +10.8%, MA200 -11.7% against B&H +94%; ETH 4h 2019 plain -32% (B&H -1.7%). So in the 2023 sideways market there is a plus, but B&H and the champion still beat it; the correlation with the champion was not computed (screening).
- **Hypothesis 2 (filter better than plain):** confirmed. MA200 is better than plain in all 6 pairs (coin x TF) on the test part both by drawdown and by Sharpe. BTC 1d drawdown -20.7% versus -42.6%. But this is mostly due to time out of the market (in position 9-16% versus 25-34%).
- **Hypothesis 3 (55-70% profitable, short trades, loss larger than profit):** confirmed, but did not help: profitable 53-83% (1d MA200 BTC 83%), trades 7-15 candles, and the average loss is 2-3 times the average profit. The classic "falling knife": rare losses of -20…-47% outweigh many small gains.
- **Hypothesis 4 (time in position 10-30%):** confirmed (plain 25-34%, MA200 9-16%), return lower than B&H; but Sharpe is also lower, the main condition was not met.
- Result: without a stop-loss and with the classic 20/2σ, mean reversion on BTC/ETH gives no advantage; the plain variant is worse than B&H in both return and Sharpe, and the drawdown gain is a consequence of little time in the market.

## What to try next
- Do not search period/num_std (#21; without passing the step-1 screening this is overfitting).
- If returning to the idea, then as a different strategy rather than variations: a stop-loss on the loss (but Binance/Bybit candle wicks differ — check on Bybit), entry only at a price drawdown after exiting oversold (RSI + reversal confirmation), or mean-reversion trading only on 1d with a filter — more trades are needed for a check (now 12-18).
- Use the MA200 variant on 1d only as a candidate for the "err at different moments" blend, first computing the correlation of daily returns with the champion (code/script outside this report is needed).

## Change history
- 2026-11-27: created, hypothesis written before the tests.
- 2026-11-27: step 1 (12 cells) failed by the screening rule; diagnostics (fees x0/x2, 14 coins on 4h, trade analysis); steps 2, 3, 3b and sensitivity were not done.
- 2026-11-27: decision #37 — rejected; parameters are not searched.
