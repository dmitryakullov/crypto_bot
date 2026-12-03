# Hypothesis: ADX against "chop" improves the champion

**Date:** 2026-11-28  **Script:** `docs/research/adx_filter.py` (the backtest journal is not written)
**Status:** the hypothesis, procedure and criteria were written **before** the calculation.

## Idea
ADX (Average Directional Index, Wilder, 1978) — the strength of a trend from 0 to 100 without direction: high — the price
is moving confidently in one direction, low — a sideways market. Trend strategies lose money in a sideways market on false crossovers
of the averages ("chop"). The hypothesis: if we **enter** a position only when the trend is strong, there will be fewer false entries,
Sharpe will be higher, the drawdown no worse.

The hypothesis risk: ADX lags (two smoothing averages of 14 candles), so it may skip the start of a trend —
the most profitable part. And the champion's slow EMA 150 already cuts off a lot of "chop" by itself.

## The rule (textbook parameters)
- ADX(14) by Wilder on the **4h candles of the coin itself**: TR, +DM, −DM, Wilder smoothing (α = 1/14), DX, ADX — smoothed DX.
  Only closed candles 0..i. While ADX is not computed — entry is forbidden.
- **The main variant — "ADX at entry":** base signal = the champion (`ema_cross` × `ma_regime` on daily BTC).
  Entry only on a candle where the base signal is 1 **and** ADX ≥ 25. If the base signal is 1 and ADX is lower — we wait until ADX reaches 25
  (while the signal holds). Exit — as for the champion (base signal 0); ADX does not affect the exit.
- **For reference (no criteria) — "ADX mask":** hold only while the base signal is 1 and ADX ≥ 25 (exit also when ADX falls).

## Checks
1. **The champion's fixed parameters** (BTC 20/150 + MA150, ETH 10/150 + MA200) with and without ADX, Binance 4h:
   full period, **P1 = 2017-08-17 → 2023-11-28** (before the parameter-selection segment), test part (the last 30%).
   Plus trades: count, share of profitable, average profit and loss — to see whether ADX removed exactly the losing entries.
2. **Walk-forward of the champion's procedure** (windows 1095/182, Sharpe, grid fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250}),
   once without ADX and once with ADX 25 (the threshold is fixed, not in the grid), BTC and ETH.
3. **Validation coins** (all 24 from `validation_symbols`): the same walk-forward without ADX and with ADX.
4. **Bybit data 2022-01-01 → end**, BTC and ETH, the champion's fixed parameters (the filter — on Bybit's daily BTC).

## Criteria (set in advance)
ADX is **accepted as a candidate** (move into `bot/filters/` with tests and consider at the champion's recalculation ~2027-05) only if all at once:
1. walk-forward: Sharpe with ADX is higher on **BTC and ETH** by at least 0.05, and the drawdown is no worse by more than 5 pp;
2. P1 with fixed parameters: Sharpe with ADX is higher on BTC and ETH;
3. validation coins: in walk-forward Sharpe with ADX is higher on at least 2/3 of coins;
4. Bybit 2022–2026: Sharpe with ADX is not lower by more than 0.05 on BTC and ETH.
Otherwise — **rejected**. The threshold 25 and the period 14 are not changed after the result. Even if accepted, the champion changes only after
confirmation on paper/demo (#24 item 6).

## Expectation (written in advance)
Most likely rejected: the champion has a slow EMA 150 and an MA filter, there are few trades (on 4h about 10 a year), and "chop" is already partly cut off;
ADX will probably delay some good entries. If there is an effect, it should be visible in trades: fewer small losing trades.

## Results (2026-11-28, after the commit of the procedure)
Check: the "no ADX" variant gives exactly the same curve as the bot champion (`champion_btc_4h`).

### 1. Fixed parameters, Binance 4h: Sharpe / drawdown / return
| | Full period | P1 2017–2023 | Test part | Trades (full period) |
|---|---|---|---|---|
| BTC no ADX | 0.98 / −44% / +1313% | 0.94 / −44% | **0.84 / −22%** | 68, profitable 29%, small losses 21 |
| BTC ADX at entry | **1.03** / −43% / +1429% | **1.04** / −43% | 0.70 / −28% | 55, profitable 35%, small losses 11 |
| BTC ADX mask (reference) | 0.85 / −39% / +513% | 0.97 / −39% | 0.34 / −24% | 170, profitable 44% |
| ETH no ADX | **1.06** / −50% / +2933% | **1.09** / −50% | 0.86 / −38% | 66, profitable 30%, small losses 19 |
| ETH ADX at entry | 1.03 / −41% / +2432% | 1.01 / −41% | **0.96** / −36% | 54, profitable 37%, small losses 8 |
| ETH ADX mask (reference) | 0.78 / −41% / +557% | 0.76 / −41% | 0.85 / −23% | 155, profitable 47% |

"Small losses" — losing trades smaller than −3%.

### 4. Bybit 2022 → 2026, fixed parameters
BTC: 1.01 / −22% without ADX → 0.96 / −28% with ADX. ETH: 0.85 / −38% → 0.84 / −37%. Mask: BTC 0.55, ETH 0.59.

### 2–3. Walk-forward of the champion's procedure (1095/182): Sharpe / drawdown, no ADX → with ADX at entry
| Coin | No ADX | With ADX | | Coin | No ADX | With ADX |
|---|---|---|---|---|---|---|
| **BTC** | **1.18 / −39%** | 1.03 / −45% | | ZEC | 0.87 / −73% | 0.89 / −56% |
| **ETH** | 1.06 / −45% | **1.13 / −37%** | | DASH | 0.18 / −65% | 0.61 / −60% |
| BNB | 1.37 / −51% | 1.46 / −40% | | PAXG | 0.86 / −16% | 0.51 / −16% |
| XRP | 0.77 / −45% | 0.74 / −47% | | DOGE | 0.80 / −56% | 0.59 / −53% |
| LTC | 0.28 / −80% | 0.27 / −73% | | AVAX | 1.02 / −63% | 0.79 / −66% |
| ADA | 0.63 / −55% | 0.59 / −61% | | DOT | 0.34 / −65% | 0.57 / −58% |
| TRX | 0.31 / −60% | 0.55 / −53% | | ATOM | −0.06 / −59% | 0.08 / −50% |
| XLM | 0.52 / −59% | 0.81 / −56% | | NEAR | 1.21 / −76% | 1.51 / −73% |
| ETC | −0.31 / −81% | −0.47 / −81% | | ALGO | 0.22 / −69% | 0.50 / −67% |
| SOL | 1.35 / −33% | 1.29 / −37% | | FIL | −0.05 / −86% | 0.25 / −77% |
| LINK | 0.34 / −61% | 0.58 / −50% | | EOS | 0.01 / −78% | −0.03 / −67% |
| UNI | 0.50 / −72% | 0.50 / −72% | | NEO | 0.44 / −71% | 0.54 / −62% |
| XMR | 0.32 / −23% | −0.24 / −22% | | XTZ | −0.13 / −69% | 0.42 / −52% |

### Criteria (set in advance)
1. Walk-forward better on BTC and ETH — **no**: BTC is worse (1.18 → 1.03, drawdown −39% → −45%), ETH is better (1.06 → 1.13).
2. P1 better on BTC and ETH — **no**: BTC is better (0.94 → 1.04), ETH is worse (1.09 → 1.01).
3. Validation coins: better on **13 of 24** (need 16) — **no**.
4. Bybit no worse on BTC and ETH — **no** (BTC −0.05, right at the border, drawdown −22% → −28%).
- **Result: ADX is rejected.** The expectation written in advance was confirmed.

## Conclusions
1. **ADX really does remove "chop":** there are half as many small losing trades (BTC 21 → 11, ETH 19 → 8), the share of profitable is higher
   (29–30% → 35–37%). But together with false entries it also delays good ones: the average loss became larger, part of the start of a trend is lost.
   In total the effect is sometimes a plus, sometimes a minus, depending on the coin and the segment: on BTC and ETH the signs are opposite in every check.
2. **There is no stable gain:** 13 of 24 validation coins is almost a coin flip. Noticeable (an observation after the calculation, not a criterion):
   ADX more often helps where the champion is weak anyway (XTZ, FIL, DASH, ALGO — coins with a long sideways market/fall), and more often hinders
   on strong trends (AVAX, DOGE, PAXG, BTC). That is, it "fixes" bad coins that we do not trade anyway.
3. **The ADX mask (exit on weak ADX) is clearly worse:** 2.5 times more trades, Sharpe is lower almost everywhere — exiting during pauses in a trend is expensive.
4. **In practice:** we do not add it to the bot; the ADX code stays only in this script. The slow EMA 150 and the MA filter already do the main work against "chop".
