# BTC halving cycles: when the peaks and bottoms came, and whether the cycles are stretching

**Date:** 2026-11-28  **Data:** Bitstamp BTC/USD 1d from 2011-08-18 (download: `docs/research/halving_cycles_fetch.py` → `data/bitstamp/1d/BTC-USD.csv`), cross-checked against Binance BTC/USDT 1d from 2017-08
**Script:** `docs/research/halving_cycles.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; does not change any strategies or the champion.

## The user's question
Did bitcoin's peaks and falls in the 4-year cycles come at the same time after the halving? Or have the cycles stretched and become longer?

## How we counted (the same for all cycles, no hand-picked dates)
- Halvings: 2012-11-28, 2016-07-09, 2020-05-11, 2024-04-20. Daily closing prices (UTC).
- **Cycle peak** = the maximum close within 2 years after the halving. Windows from 1.5 to 3 years give the same peak dates; a 1-year window catches intermediate peaks. "Maximum between halvings" does not work: in the 2020 cycle the run-up before the 2024 halving (March 2024) turned out higher than the 2021 peak.
- **Bottom** = the minimum close from the peak to the next halving.
- Peak and bottom dates on Binance match Bitstamp to the day, and prices differ by no more than ~1%.

## Results

| Halving | Peak (days after halving) | Bottom (days after peak) | Fall | Bottom → next halving | Peak vs previous peak | Old record broken |
|---|---|---|---|---|---|---|
| 2012-11-28 | 2013-12-04, $1 132 (**371**) | 2015-01-14, $171 (**406**) | −85% | 542 days | — | — |
| 2016-07-09 | 2017-12-16, $19 188 (**525**) | 2018-12-15, $3 180 (**364**) | −83% | 513 days | ×17 | 229 days after the halving |
| 2020-05-11 | 2021-11-08, $67 559 (**546**) | 2022-11-21, $15 766 (**378**) | −77% | 516 days | ×3.5 | 203 days after |
| 2024-04-20 | 2025-10-06, $124 728 (**534**) | so far 2026-06-30, $58 526 (**267**) | so far −53% | — | ×1.85 | **47 days before** the halving |

Distance between peaks: 1473 → 1423 → 1428 days; between bottoms: 1431 → 1437 days. Intervals between the halvings themselves: 1319 → 1402 → 1440 days.

Crashes of 50% or more from a record outside the main peaks: 2013-04 (−71%, 132 days after the halving) and 2021-04 (−53%, 337 days). These are "double tops": the first peak in the same cycle, then another record.

## Conclusions
1. **The timing is remarkably stable.** Since 2016 the peak came 525–546 days after the halving (~17.5–18 months), the bottom 364–406 days after the peak (~1 year), and from the bottom to the next halving 513–542 days passed (~17 months). The 2013 peak came earlier (371 days).
2. **The cycles have not stretched.** The idea of "lengthening cycles" popular in 2021 was not confirmed: the 2025 peak (534 days) came not later but slightly earlier than the 2021 peak (546 days). From peak to peak it is a steady ~3.9–4 years.
3. **It is not the time that stretches but the amplitude that shrinks.** Each peak is higher than the last: ×17 → ×3.5 → ×1.85. Growth from bottom to peak: ×112 → ×21 → ×7.9. Fall from the peak: −85% → −83% → −77% → (so far) −53%.
4. **What changed in this cycle:** for the first time the old record was broken **before** the halving (March 2024, ETF launch), not ~7 months after.
5. **Now is the moment to test the pattern.** By past cycles the bottom should have come around 2026-10-05 … 2026-11-16 (364–406 days after the peak). That window has already passed (it is now 416 days after the peak), and there is no new low below $58 526 (2026-06-30); the price is $60 492. There are two readings, and they cannot be told apart yet:
   - the bottom was already in June: earlier (267 days) and shallower (−53%) than usual — the cycle is "softening";
   - the timing pattern is breaking, and the low is still ahead. If the price closes below $58.5k in the coming months, the bottom came later than usual.
6. **If the pattern continues:** the next halving is around April 2028, the peak around autumn 2029 (+~535 days). This is an extrapolation, not a forecast.

## Why this should not be trusted much
- **Only three full cycles.** Three points lying close together are easily produced by chance.
- **The pattern was spotted after the fact** on the same history on which it is being tested. The window of the `halving_cycle` filter (18–30 months, decision #19) was selected the same way; by it the "bear phase" ended in October 2026.
- **It may be a self-fulfilling expectation:** everyone knows about the "4-year cycle" and trades by it. If so, the pattern may vanish as soon as people stop betting on it (ETFs and large funds behave differently).
- **The cause is disputed:** the cycles also coincide with global liquidity cycles (decision #19); the halving may be a coincidence in time rather than a cause.
- This changes nothing for trading: the price filter (MA, decision #20) solves the same problem and will adjust by itself if the cycle shifts.
