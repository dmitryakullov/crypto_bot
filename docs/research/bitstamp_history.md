# The champion on BTC before 2017 (Bitstamp 2013–2017): years the strategy had not been looked at yet

**Date:** 2026-11-28  **Scripts:** `docs/research/bitstamp_fetch.py` (data), `docs/research/bitstamp_history.py` (calculation; the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation.

## Why
All checks of the champion on crypto are on Binance from 2017-08. The champion's parameters were chosen on 2023–2026, the rule (EMA + MA on BTC, 4h)
was chosen on 2017–2026. **The years 2013 → 2017-08 were never checked with the strategy** (Bitstamp daily candles earlier were used only
for calendar studies — halving, moon, eclipses). These are new data: the 2013 bubble (×100), the 2014 crash after Mt.Gox (−85%),
the bear 2015, the start of the 2016–2017 growth. At the same time — a second independent check of volume (#48, `rel_volume.md`, not confirmed on stocks).

## Data
Bitstamp BTC/USD, 4h and 1d (`data/bitstamp/`), public data via ccxt.
- We discard 2011–2012: the market is almost empty (2011: 70% of 4h candles without trades, 2012: 13%). **We use from 2013-01-01.**
- The beginning of 2015: Bitstamp was halted after a hack (≈4 days without trades) — we leave it as is.
- Since 2017-08 Bitstamp and Binance match worse than Bybit and Binance (median close difference 0.06%, 99% — up to 2.5%; correlation
  of 4h returns 0.984): USD versus USDT, in 2017–2018 USDT drifted from the dollar.

## What we count
**The champion unchanged:** `ema_cross` + `ma_regime` on the **daily BTC of the same exchange** (Bitstamp), 4h, fee 0.1% + slippage 0.05%
(today's costs; in 2013–2017 the Bitstamp fee was 0.25–0.5% — for reference a run with a 0.5% fee).

1. **Fixed parameters of the BTC champion (20/150 + MA150), "new segment" N = 2013-01-01 → 2017-08-17.** Versus buy & hold, by year.
2. **Walk-forward of the champion's procedure** (grid fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250}, selection by Sharpe) on Bitstamp
   from 2013-01 to the end of the data, windows **730/91** (2 years of training — the first trading segment from 2015-01) and **1095/182** (from 2016-01).
   We count on the new segment (trading up to 2017-08-17) and, for reference, on the whole period up to 2026.
3. **Volume (rule #48 unchanged):** entry only at RVOL ≥ 1.5 (volume over a day / the average over the 20 days before them) — in checks 1 and 2.

## Criteria (set in advance)
**A. The champion's idea is confirmed on the new years** if all at once:
1. fixed parameters on segment N: the drawdown is smaller than buy & hold's by at least a third (|strategy| ≤ 2/3 × |B&H|);
2. fixed parameters on N: Sharpe is not lower than buy & hold's Sharpe;
3. walk-forward 730/91 on the trading part of the new segment (2015-01 → 2017-08-17): the drawdown is smaller than B&H's by at least a third and Sharpe is not lower than B&H − 0.1.
If 1 is met and 2–3 are not — "protection from falls confirmed, return — not" (this will coincide with the main conclusion of `regime_filters.md`).

**B. Volume is confirmed on the new years** if Sharpe with volume is higher by at least 0.05 **both** on segment N (fixed parameters),
**and** in walk-forward 730/91 on the new segment, with the drawdown no worse by more than 5 pp.

We do not change windows, parameters, the volume threshold after the result.

## Expectation (written in advance)
A: drawdown — yes (the 2014 crash of −85% a trend strategy should sit out in USD); Sharpe — uncertain: the 2013 bubble went
in jerks (×10 over months), the strategy on 4h might enter late. B: most likely no (not confirmed on stocks).

## Limitations
- This is one market (BTC) and ~4.6 years of new data — 1–2 big cycles; the numbers will have a large spread.
- We know the overall BTC price history "by eye", so this check is not fully "blind" — but the strategy was not computed on these years.
- The 2013–2016 market is small, the order book is thin: real slippage then was larger than our 0.05%.

## Results (2026-11-28, after the commit of the procedure)
Check: the "no volume" variant gives exactly the same curve as the bot's champion (`ema_cross` + `ma_regime` on Bitstamp daily BTC).

### 1. Fixed parameters 20/150 + MA150, new segment 2013-01 → 2017-08: Sharpe / drawdown / return
| | Fee 0.1% | Fee 0.5% (reference) |
|---|---|---|
| Champion | **1.78** / −76% / +15 625% (34 trades, profitable 41%) | 1.71 / −76% / +11 918% |
| Champion + volume ≥ 1.5 | 1.71 / −76% / +10 862% (20 trades, 60%) | 1.67 / −76% / +9 274% |
| Buy & hold | 1.77 / **−85%** / +32 923% | 1.77 / −85% / +32 791% |

By year (champion / buy & hold, return and drawdown within the year):
| Year | Champion | Buy & hold |
|---|---|---|
| 2013 | +2115% / −76% | +5420% / −77% |
| 2014 | **−32% / −49%** | −56% / −70% |
| 2015 | **+59% / −39%** | +34% / −47% |
| 2016 | +97% / −28% | +124% / −30% |
| 2017 (to 08-17) | +690% / −43% | +1336% / −39% |

### 2. Walk-forward (selection only on the past)
| | 730/91: new segment 2015-01 → 2017-08 | 1095/182: 2016-01 → 2017-08 | 730/91: full period up to 2026 (reference) |
|---|---|---|---|
| Champion | **2.08** / −38% / +796% | **2.72** / −32% / +571% | 1.28 / −40% / +17 640% |
| + volume | 1.87 / −36% / +474% | 2.29 / −36% / +306% | 1.25 / −51% / +10 631% |
| Buy & hold | 1.86 / −46% / +1275% | 2.60 / −37% / +910% | 1.03 / −84% / +23 814% |

On the new segment walk-forward chose fast variants: slow 50 in all segments, fast 10–20, MA 100–200.

### Criteria (set in advance)
- **A1.** Drawdown over 2013–2017: −76% versus −85% for buy & hold — smaller, but **not by a third** → **no**.
- **A2.** Sharpe: 1.78 versus 1.77 → **yes** (right at the border).
- **A3.** Walk-forward 730/91: Sharpe 2.08 versus 1.86 — yes; drawdown −38% versus −46% — smaller, but not by a third → **no**.
- **Result A by the protocol: not confirmed** (A1 and A3 are not met, although by Sharpe the strategy is everywhere no worse than buy & hold).
- **B. Volume:** 1.78 → 1.71 and 2.08 → 1.87 → **not confirmed** (the third independent check in a row: crypto 2017–2026 — weak, stocks — no, Bitstamp — no).

### Where −76% comes from (analysis after the calculation, does not change the result)
The whole −76% drawdown is the **crash of April 10–12, 2013**: BTC fell from ~250 to 60 dollars **in a day and a half** (−46% in one 4h candle).
The champion was in a position and had no time to exit: the slow EMA 150 (≈25 days) and the MA on daily candles react in weeks, not hours. Buy & hold
lost the same at that moment (−77%), but its main drawdown of −85% is the slow bear market of 2014.
If we count from 2014-01 (without the April crash): **the champion −50% versus −82% for buy & hold** — on a slow fall the protection worked.

## Conclusions
1. **The new years confirm half of the picture.** By Sharpe the champion is no worse than buy & hold on 2013–2017 both with fixed parameters
   (1.78 versus 1.77) and in walk-forward (2.08 versus 1.86; 2.72 versus 2.60). But a noticeable reduction in drawdown on these years is **absent** —
   the criterion "smaller by a third" is not met, by the protocol the idea is not confirmed.
2. **The main lesson — what the strategy does NOT protect from.** The champion protects from **slow** bear markets (2014: −49% versus −70%;
   since 2014 −50% versus −82%), but **not from a crash within hours or days** (April 2013: −76%, like buy & hold). This is a limitation
   of a trend strategy on 4h — the live bot is subject to it as well. The daily loss limit in `risk.py` forbids only buying and does not save from such a crash.
3. **In bull jerks (2013, 2016, 2017) the champion earns about half as much as buy & hold**, as on 2017–2026.
4. **Volume is the third refusal in a row.** The re-check ~2027-05 (#48) remains, since it was recorded, but there are almost no expectations from it.
5. Limitations: one market and ~4.6 years; the 2013–2016 market is small, real slippage was larger; the conclusion about the 2013 crash itself is
   a single case.
