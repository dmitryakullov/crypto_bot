# Hypothesis: champion entry only when aggressive buying dominates (stage 2 after volume)

**Date:** 2026-11-29  **Scripts:** `docs/research/taker_fetch.py` (data), `docs/research/taker_share.py` (calculation; the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation. Stage 1 is relative volume (`rel_volume.md`, #48).

## Idea
Volume says *how much* was traded, but not *who was pushing*. In every trade one side is the "aggressor" — the one who took someone else's order at market
(taker). If more is bought at market than sold, buyers are in a hurry — an uptrend is more likely to be real.
Binance returns the aggressive-buy volume (`taker buy base volume`) in every candle; Bybit has no such field in candles.

## Data
Binance spot 4h candles via the public API (`/api/v3/klines`, field 9), without keys: `data/binance_taker/4h/<COIN>-USDT.csv`
(timestamp, volume, taker_buy). We do not change our loader `bot/data.py` — the field is needed only by this study.

## Rule (textbook parameters, fixed before the calculation)
- **Aggressive-buy share over a day:** TBR = Σ taker_buy / Σ volume over the last 6 4h candles (including the current closed one).
  A day, not a single candle — as with volume (daily rhythm).
- **Main variant — "buyer dominance at entry":** enter only on a candle where the champion's base signal is 1 **and** TBR > **0.5**
  (more aggressive buys than sells; this is the usual "buy-to-sell ratio > 1"). While the signal holds and TBR ≤ 0.5 — we wait.
  Exit is as for the champion. Built the same way as "volume at entry".
- **For reference (no criteria):** TBR above its own 20-day average (buyers more aggressive than usual).

## Checks (as for volume)
1. Fixed champion parameters, Binance 4h: full period, P1 = 2017-08-17 → 2023-11-28, test part; trades.
2. Walk-forward of the champion procedure (1095/182, Sharpe, grid 36) without the filter and with the filter, BTC and ETH.
3. Validation coins (24, where data exist): the same walk-forward.
4. Bybit — **not possible** (no field). Volume's criterion 4 drops out; this is a minus of the hypothesis (the bot trades on Bybit and would have had to take
   data from Binance).

## Criteria (set in advance)
Accepted **as a candidate** (only a candidate; the champion changes only after paper/demo, #24 item 6) if all at once:
1. walk-forward: Sharpe higher on **BTC and ETH** by at least **0.05**, drawdown worse by no more than 5 pp;
2. P1: Sharpe higher on BTC and ETH;
3. validation coins: walk-forward Sharpe higher on at least **2/3** of the coins.
Otherwise — **rejected**. The window (a day) and the threshold 0.5 are not changed after the result.

## Expectation (written before the calculation)
Most likely **rejected or a weak effect**: the aggressive-buy share is almost always around 0.5 and changes quickly, and at the moment of the averages' crossover
the trend is already under way — buyer dominance is probably there almost always, and the filter will change little (or will "noisily" delay the entry).

## Results (2026-11-29, after the procedure's commit)
Cross-check "no filter" = the bot's champion. Data: 26 coins, BTC/ETH from 2017-08; the average aggressive-buy share is 0.49–0.51.
**BTC: daily TBR — median 0.496, 80% of values between 0.464 and 0.530; TBR > 0.5 in only 40% of candles** — on Binance there is slightly more
aggressive selling than buying.

### Fixed parameters (Sharpe / drawdown)
| | Full period | P1 2017–2023 | Test part | Trades (profitable) |
|---|---|---|---|---|
| BTC no filter | 0.98 / −44% | 0.94 / −44% | 0.83 / −22% | 68 (29%) |
| BTC TBR > 0.5 | 1.00 / −47% | 0.97 / −47% | 0.81 / −21% | 59 (34%) |
| ETH no filter | 1.06 / −50% | **1.09** / −50% | 0.84 / −38% | 66 (30%) |
| ETH TBR > 0.5 | 1.08 / −52% | 1.07 / −52% | 0.95 / −37% | 62 (32%) |
| reference: TBR above usual, BTC / ETH | 1.00 / 1.08 | 0.96 / 1.09 | 0.84 / 0.92 | 63 / 62 |

### Walk-forward (Sharpe / drawdown)
- BTC 1.18 / −39% → **1.17** / −39%; ETH 1.06 / −45% → **1.19** / −44%.
- Validation coins: better on **11 of 24** (noticeably worse on SOL 1.35 → 0.93, XRP 0.77 → 0.54, XMR 0.32 → −0.30, AVAX 1.02 → 0.78;
  better on FIL, DOT, TRX, LINK).

### Criteria (set in advance)
1. Walk-forward on BTC and ETH +0.05 — **no** (BTC −0.01). 2. P1 on BTC and ETH — **no** (ETH 1.09 → 1.07). 3. Validation coins ≥ 2/3 — **no** (11 of 24).
**Result: rejected.**

## Conclusions
1. **The aggressive-buy share adds no information to the champion.** On BTC the result is the same, on ETH better, on validation coins it is fifty-fifty
   (11 of 24), like a coin flip. There are fewer small losing trades on BTC (21 → 14), but the drawdown is also slightly larger.
2. Weaker than relative volume (#48: 20 of 24 coins): "how much was traded" turned out more useful than "who was pushing".
3. For the bot it is also practically inconvenient: Bybit has no such field, we would have to take data from Binance.
4. We keep the data script `taker_fetch.py`: it will be useful if we ever test other rules on order flow.
