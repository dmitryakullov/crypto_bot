# Study: does the price return to "trade through the gap" (FVG) more often than it moves further away

**Date:** 2026-11-28  **Script:** `docs/research/fvg_fill.py` (the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation. This is a measurement of a market property, not a strategy.

## The claim being tested
"After a sharp move the price often comes back to fill the gap." The trap is in the word "often": the price oscillates all the time
and sooner or later reaches almost any nearby level. So the question is: **does the price return to the gap more often than it moves away
by the same distance in the other direction?** In a random walk without a trend both events are equally likely (≈50%).

## Definitions
- **Gap (FVG, fair value gap)** — a popular three-candle definition. Candle i is the sharp one, around it:
  - **bullish** (after a rise): the high of candle i−1 is **below** the low of candle i+1; the gap lies between them;
  - **bearish** (after a fall): the low of candle i−1 is **above** the high of candle i+1.
- The gap is known at the close of candle i+1 — from that moment t and the close price C we count everything further (no future).
- **Fill** — the price reached the **far edge** of the gap (bullish: candle low ≤ high of candle i−1; bearish: high ≥ low of candle i−1).
  For reference — **touch** (the price entered the gap at least to the near edge).
- **Mirror level (control group)** — at the same distance from C, but in the other direction: for a bullish gap with far edge L
  the level is M = C + (C − L); for a bearish one — M = C − (L − C). The price at the same moment, with the same volatility — an honest comparison of "return versus continuation".

## What we count
For each gap, with horizons of **1, 3, 7, 30 days** (in candles of the timeframe):
1. the share of gaps filled within the horizon, and the share where the price reached the mirror level (the answer to "what is the probability of return and of continuation");
2. **which comes first:** the fill or the mirror level (within 30 days). If both are in the same candle — a "tie", not included in the share;
   if neither — "unresolved", shown separately.
- Timeframes **1h, 4h, 1d**; coins — BTC, ETH and 24 validation coins (Binance, the whole history). Bullish and bearish gaps separately.
- For reference: a breakdown by gap size (small / medium / large — thirds by size relative to price).

## Criteria (set in advance)
The main indicator is the **share of "fill before mirror"** (among the resolved), timeframe **4h**.
**The return effect is confirmed** if all at once:
1. BTC and ETH on 4h: share ≥ **55%** — for both bullish and bearish gaps;
2. validation coins on 4h: the median over coins ≥ 55% (for both bullish and bearish);
3. on 1h and 1d for BTC and ETH the share > 50% in the same direction (the effect does not vanish when the timeframe changes).
If the share is around 50% (45–55%) — **no effect**: the price returns to gaps as often as it moves away from them. If below 45% — **reverse effect**
(after a sharp move the price more often keeps going).

The 55% threshold is practical: with thousands of gaps even 51% would be "statistically significant", but with such an edge one cannot make money after fees.

## What to remember when reading
- Crypto has long-run growth: for bearish gaps (return = up) this helps the "fill" a little, for bullish ones (return = down) it hinders.
  That is why we look at both directions separately.
- This is not a strategy: even a confirmed effect is a return to the mean (our `bb_reversion` failed, #37); fees and stop-losses are a separate matter.

## Expectation (written in advance)
Most likely "no effect" or a weak one (50–53%): the mirror check removes the main source of the illusion — that after a sharp move
the price simply oscillates more in both directions.

## Results (2026-11-28, after the commit of the procedure)
The check on made-up candles matches the manual calculation.

### "What is the probability of return" — and how much is there for continuation (BTC; ETH almost the same)
| BTC | Gaps | Filled within 1 / 3 / 7 / 30 days | Mirror (the same distance further) within 1 / 3 / 7 / 30 days | **Fill before mirror** |
|---|---|---|---|---|
| 1h, after a rise | 7035 | 75 / 84 / 89 / **94%** | 75 / 86 / 91 / **96%** | **51.2%** |
| 1h, after a fall | 6493 | 76 / 85 / 90 / 95% | 75 / 84 / 89 / 94% | **49.7%** |
| 4h, after a rise | 1844 | 52 / 67 / 76 / **86%** | 55 / 71 / 81 / **91%** | **46.8%** |
| 4h, after a fall | 1600 | 53 / 70 / 80 / 89% | 56 / 69 / 79 / 89% | **48.6%** |
| 1d, after a rise | 387 | 20 / 37 / 48 / 68% | 23 / 44 / 60 / 83% | **41.1%** |
| 1d, after a fall | 294 | 20 / 42 / 56 / 75% | 30 / 46 / 57 / 73% | **46.6%** |

ETH, "fill before mirror": 1h 51.1% / 49.9%, 4h 46.7% / 48.2%, 1d 46.1% / 47.4% (after a rise / after a fall).

### Validation coins (24), median "fill before mirror"
1h: 51.1% / 50.1% (≥ 55% — none); 4h: 48.8% / 47.6% (≥ 55% — 1 of 24, XMR after a fall); 1d: 48.2% / 48.1% (spread 40–61%: there are few gaps on daily candles, 200–400 per coin).
By gap size (4h, reference): neither small nor large gaps have an edge (44–52%).

### Criteria (set in advance)
1. BTC and ETH on 4h ≥ 55% — **no** (46.7–48.6%). 2. Median of validation coins on 4h ≥ 55% — **no** (47.6–48.8%).
3. On 1h and 1d > 50% — **no**. Median over all coins, timeframes and directions — **49.3%**.
- **Result: no effect.** The expectation written in advance was confirmed.

## Conclusions
1. **"The price often returns to fill the gap" is true, but it is an illusion.** On 4h BTC fills the gap within 30 days in 86–89% of cases —
   this sounds convincing. But the level at the same distance **in the other direction** the price passes just as often (89–91%). The price simply oscillates
   and reaches any nearby levels; the gaps are not special here.
2. **Which comes first — return or continuation — is almost a coin flip:** 49.3% over all 26 coins and 3 timeframes. On 1h exactly 50/50.
3. **On 4h and especially 1d there is a slight tilt toward continuation** (41–49%): after a sharp move the price goes **further** slightly more often
   than it returns. This agrees with the trend champion working and mean reversion (#37) not working. The tilt is small, it was not tested as a separate strategy.
4. **The "touch" of a gap (reference, 52–65%)** looks like an effect, but it is not comparable with the mirror: the near edge of the gap is closer to the price than the mirror level of the far edge — it is simply a shorter way to go.
5. **In practice:** there are no grounds to trade "gap filling". CME gaps are a separate question (weekends on the futures exchange), not tested.
