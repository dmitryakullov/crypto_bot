# Study: do "CME gaps always close" — more often than the price moves further away?

**Date:** 2026-11-28  **Script:** `docs/research/cme_gaps.py` (the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation. A measurement of a market property, not a strategy.

## The claim
BTC futures on the Chicago exchange CME (since 2017-12-17) do not trade from Friday evening to Sunday evening, while crypto does.
If the price moved over the weekend, a gap remains on the CME chart. The belief: "a CME gap always closes" — the price returns
to the Friday level. As with the gaps (`fvg_fill.md`, no effect), the question is: **does the price return to the gap level more often than it moves
the same distance further away?**

## How we build the gap (on spot, Binance 1h candles)
- **Friday level F** — the close of the hourly candle that ends at **16:00 Chicago time** on Friday (the CME close).
- **Open O** — the open of the hourly candle that starts at **17:00 Chicago time** on Sunday (the CME open).
  Chicago time is converted to UTC with daylight saving time taken into account (`zoneinfo`). CME holiday closures are not considered — only ordinary weekends.
- **Gap** = (O − F) / F. Up — the price rose over the weekend, "closing the gap" = a fall to F; down — the opposite.
- Why on spot: the CME price = spot + a small futures premium, over the weekend it hardly changes; on hourly candles one can see what happened earlier.
- We take weekends from 2017-12-17 to the end of the data. **The main sample is gaps from 0.5%** (smaller ones are at the noise level). For reference — all gaps and by size (0.5–1%, 1–3%, over 3%).

## What we count (from moment O, on 1h candles)
- **Gap close** — the price reached F (gap up: candle low ≤ F; down: high ≥ F).
- **Mirror level** — at the same distance from O in the other direction: M = O + (O − F).
- Shares of closed gaps and those that reached the mirror within **1, 3, 7, 30, 90 days**; "closed eventually" until the end of the data (a check of the word "always").
- **Which comes first:** the gap close or the mirror (no time limit). One candle — a "tie", not counted.
- For reference: ETH (CME futures on ETH since 2021-02-08 — we take weekends from that date).

## Criteria (set in advance)
**The "gaps close" effect is confirmed** (BTC, gaps from 0.5%) if all at once:
1. the share of "close before mirror" ≥ **55%** over all gaps together;
2. this share is significantly above 50%: a one-sided binomial test, p < 0.05 (there are not many gaps — hundreds, so a test is needed);
3. for both gaps up and gaps down the share is > 50%.
Otherwise — **no effect**.

## Expectation (written in advance)
Most likely "no effect": the check of gaps on 26 coins gave 49%. But weekends are a special time (little trading, the positions of big participants
on CME are closed), so a small return after the "thin" weekend market is possible.

## Results (2026-11-28, after the commit of the procedure)
Time check: the CME close at 16:00 Chicago time = 21:00 UTC in summer and 22:00 UTC in winter, the open — 22:00 / 23:00 UTC — matches.

### BTC, weekends 2017-12 → 2026-11 (466 weekends, median |gap| 1.16%)
| Gaps from 0.5% | Gaps | Closed / mirror within 1 · 3 · 7 · 30 · 90 days | Eventually closed / mirror | **Close before mirror** |
|---|---|---|---|---|
| all | 334 | 44/57 · 65/67 · 74/77 · 85/88 · 90/92% | **96% / 98%** | **40.6%** (of 330) |
| up (closing = fall) | 201 | 41/58 · 64/67 · 73/76 · 83/88 · 89/93% | 94% / 100% | 41.7% |
| down (closing = rise) | 133 | 49/55 · 66/68 · 74/80 · 89/86 · 91/91% | 98% / 95% | 38.9% |

By size (reference): 0.5–1% — 37.8%, 1–3% — 38.6%, over 3% — 45.6%.
**ETH** (since 2021-02, 241 gaps from 0.5%): close before mirror **43.9%** (up 47.4%, down 39.0%); eventually closed — 99%, mirror — 98%.

### Criteria (set in advance)
1. ≥ 55% — **no** (40.6%). 2. Significantly above 50% — **no** (p = 1.000). 3. Both directions > 50% — **no** (41.7% / 38.9%).
- **Result: there is no "gaps close" effect.**

## Conclusions
1. **"A CME gap always closes" is almost true (96% eventually closed), but useless:** the price reaches the level at the same distance
   in the other direction even more often (98%). As with gaps — the price sooner or later reaches almost any nearby level.
2. **On the contrary, after the weekend the price more often continues its move:** the gap closes before the mirror in only 41% of cases for BTC and 44% for ETH.
   This is noticeably below 50%: the probability of getting so little by chance is about 0.04% for BTC and 3% for ETH (analysis after the calculation, the reverse test was not recorded in advance).
   Especially on the first day: within a day the gap closed in 44% of cases, and the mirror was reached in 57%.
3. A possible explanation (not tested): the weekend move is made by a "thin" market, and on Monday, when CME and stock exchanges open,
   big participants pick it up. This is a **hypothesis for a separate check**, not a result: the tilt was found after looking at the data,
   the sample is hundreds of weekends, ETH and BTC are strongly tied. An honest check is only on new weekends or on another market, with the rule written in advance.
4. **In practice:** trading "CME gap closing" goes against the statistics. This changes nothing for the champion.
