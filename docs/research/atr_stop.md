# Hypothesis: a fast exit on a crash (ATR stop from the peak) protects the champion

**Date:** 2026-11-28  **Script:** `docs/research/atr_stop.py` (the backtest journal is not written)
**Status:** the hypothesis, procedure and criteria were written **before** the calculation.

## Where the hypothesis comes from
On Bitstamp 2013–2017 (`bitstamp_history.md`) the champion's whole −76% drawdown is the crash of April 10–12, 2013 (−76% in a day and a half):
the slow EMA 150 and the daily MA take it out of the position in weeks, not hours. The champion protects from slow bear markets,
but not from fast crashes. The hypothesis: an **exit** rule that reacts to the size of the fall from the peak will cut such losses
and will hardly trigger in ordinary pullbacks.

Bitstamp here is **not an independent check** (the idea comes from it) — reference only. The main checks are the same as for ADX and volume.

## The rule ("chandelier exit", textbook parameters: 22 periods, 3 ATR)
- **ATR(22) on the daily candles of the coin itself** (Wilder's; a daily candle is known only after its close — no look-ahead).
  The textbook computes the stop on daily candles, so on 4h we take the daily ATR: the stop ≈ 10–12% from the peak for BTC.
- **Peak** — the highest **close** of a 4h candle since entry (by close, not by wick: Binance and Bybit wicks sometimes diverge a lot).
- Entry — as for the champion (base signal `ema_cross` × `ma_regime` on daily BTC = 1).
- **Exit:** the base signal is 0 **or** the 4h close is below "peak − 3 × ATR". The check is at the close of each 4h candle, the trade is on the next candle (like everything in the backtest).
- **Re-entry after a stop:** when the base signal is 1 **and** the close is above the peak of the trade knocked out by the stop (the trend resumed),
  or after a new signal (the base signal was 0 and became 1 again).
- **For reference (no criteria):** (a) re-entry only after a new signal; (b) ATR(22) on 4h candles ("in candles", stop ≈ 4–6%).

## Checks
1. **The champion's fixed parameters** (BTC 20/150 + MA150, ETH 10/150 + MA200), Binance 4h: full period, P1 = 2017-08-17 → 2023-11-28,
   test part. Plus: the number of trades and stop triggers; the **worst loss over 3 days** (18 4h candles) of the strategy curve.
2. **Walk-forward of the champion's procedure** (1095/182, Sharpe, grid fast × slow × MA, 36 variants) without a stop and with a stop (the stop is the same for all grid variants), BTC and ETH.
3. **Validation coins** (24): the same walk-forward.
4. **Bybit 2022-01-01 → end**, BTC and ETH, fixed parameters (ATR and closes — on Bybit candles).
5. Reference: Bitstamp BTC/USD 2013-01 → 2017-08, fixed parameters.

## Criteria (set in advance)
The stop is **accepted as a candidate** (move into `bot/` with tests, consider at the recalculation ~2027-05) only if all at once:
1. walk-forward on **BTC and ETH**: Sharpe is not lower by more than 0.05 **and** the drawdown is smaller by at least 3 pp;
2. fixed parameters, full period, BTC and ETH: the worst loss over 3 days is smaller than without the stop;
3. P1, fixed parameters: Sharpe is not lower by more than 0.05 on BTC and ETH;
4. validation coins (walk-forward): the drawdown is smaller on at least 2/3 of coins **and** Sharpe is not lower by more than 0.05 on at least 2/3 of coins;
5. Bybit 2022–2026: Sharpe is not lower by more than 0.05 on BTC and ETH.
Otherwise — **rejected**. The period 22, the multiplier 3 and the re-entry rule are not changed after the result. Even if accepted, the champion changes only
after confirmation on paper/demo (#24 item 6).

## Expectation (written in advance)
Uncertain. Protection from rare crashes will almost certainly be there (criterion 2), but a 3 ATR stop will trigger also in ordinary deep pullbacks
of a bull market (for BTC pullbacks of 20–30% inside a trend are routine); re-entry on a new peak will return into the trend, but at a higher price.
Most likely the drawdown will decrease a little, and Sharpe — stay about the same.

## Limitations
- A stop on a 4h close does not save from a fall **inside** one candle (April 2013: −46% in one 4h candle) — only from the continuation.
- In the live bot the stop will trigger the same way: on a closed candle, the order on the next step. There is no real stop order on the exchange here.

## Results (2026-11-28, after the commit of the procedure)
Check: the "no stop" variant gives exactly the same curve as the bot champion.

### Fixed parameters: Sharpe / drawdown; worst loss over 3 days; trades / stop triggers
| | BTC Binance: full · P1 · test | BTC: 3 days | ETH Binance: full · P1 · test | ETH: 3 days |
|---|---|---|---|---|
| No stop | **0.98** / −44% · **0.94** · **0.84** / −22% | −23% | **1.06** / −50% · **1.09** · **0.86** / −38% | −27% |
| **Stop 3 ATR (daily)** | 0.94 / −43% · 0.93 · 0.67 / −29% (71 / 19) | −20% | 0.81 / −43% · 0.88 · 0.45 / −40% (73 / 16) | −27% |
| Stop, entry on a new signal (reference) | 0.86 / −43% · 0.75 · 0.82 / −23% | −20% | 0.72 / −42% · 0.67 · 0.63 / −35% | −24% |
| Stop 3 ATR 4h (reference) | 1.03 / −38% · 1.01 · 1.02 / −17% (104 / 88) | −14% | 0.89 / −48% · 0.81 · 0.99 / −32% (101 / 79) | −18% |
| Buy & hold | 0.76 / −84% | −39% | 0.64 / −94% | −47% |

**Bybit 2022–2026:** BTC 1.01 / −22% → with the stop 0.92 / −29%; ETH 0.85 / −38% → 0.60 / −40% (stop 4h, reference: 0.95 / −20% and 0.78 / −34%).
**Bitstamp 2013–2017 (reference, not independent):** 1.78 / −76% → **2.29 / −60%**, worst 3 days −71% → −48% — on the 2013 crash the stop helped.

### Walk-forward (1095/182): Sharpe / drawdown, no stop → with a 3 ATR stop (daily)
BTC 1.18 / −39% → **0.99 / −44%**; ETH 1.06 / −45% → **0.76 / −45%**. Validation coins: Sharpe no worse (−0.05) on 8 of 24,
drawdown smaller on 9 of 24 (it became better for LINK, ALGO, XTZ, NEO, DOGE; noticeably worse — XMR, DASH, DOT, ATOM, XRP).

### Criteria (set in advance)
1. Walk-forward BTC and ETH: Sharpe ≥ −0.05 and drawdown smaller by 3 pp — **no** (Sharpe −0.19 and −0.30, drawdown not smaller).
2. Worst 3 days smaller on BTC and ETH — **no** (BTC −23% → −20%, ETH −27% → −27%).
3. P1 Sharpe ≥ −0.05 — **no** (ETH 1.09 → 0.88).
4. Validation coins — **no** (8 and 9 of 24).
5. Bybit — **no** (BTC −0.09, ETH −0.25).
- **Result: the 3 ATR stop (daily) is rejected on all five criteria.** The expectation "Sharpe about the same" was not confirmed — it got worse.

## Conclusions
1. **A stop at ~10–12% from the peak does harm:** in 2017–2026 there were almost no real crashes "within hours", while pullbacks of 10–20% inside a bull trend
   are routine. The stop knocks out of the position on such a pullback, and the return "after a new peak" happens at a higher price —
   this eats the return. It worked really usefully only once — in April 2013 (Bitstamp), from which the idea was taken.
2. **The stop hardly reduced the worst loss over 3 days** (BTC −23% → −20%, ETH unchanged): the sharpest falls happen within 1–2 candles,
   before the daily ATR and the 4h close have time to react.
3. **A tight stop on the 4h ATR (reference, no criteria)** gave an interesting but mixed picture: the worst 3 days are smaller everywhere
   (BTC −23% → −14%, ETH −27% → −18%, Bybit −13…−15% → −9…−10%), on BTC Sharpe is higher (full 1.03, test 1.02), but on ETH over the full
   period it is lower (0.89 versus 1.06), and there are 1.5 times more trades. This is an observation **after** the calculation on the same data — not a result;
   the variant was not checked with walk-forward and on validation coins. If we return to the idea — only as a separate hypothesis written in advance.
4. **In practice:** we do not add it to the bot. Protection from a crash "within hours" by a 4h strategy is almost impossible — this is a risk that has to be
   limited by **position size** and by how much money is kept on the exchange, not by an exit rule.
