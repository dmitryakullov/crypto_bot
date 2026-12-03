# Lunar cycle and price: BTC and S&P 500

**Date:** 2026-11-28  **Data:** Bitstamp BTC/USD 1d from 2011-08 (`data/bitstamp/1d/BTC-USD.csv`), Yahoo S&P 500 1d from 1927 (`data/yahoo/1d/SPX-USD.csv`)
**Script:** `docs/research/lunar_cycle.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; does not change any strategies or the champion.

## The user's idea
Is the price connected with the phase of the moon: from new moon to full moon and back?

## Protocol (written BEFORE the run)
**The hypothesis is taken from the literature, not invented from our data.** Dichev and Janes (2003, "Lunar cycle effects in stock returns"): on the exchanges of 25 countries the return in the 15 days around the new moon is roughly double that in the 15 days around the full moon. Their data end around 2000, so:
- **S&P 500 1928–2000** — a repetition of their result (not an independent test);
- **S&P 500 2001–2026** and **BTC 2011–2026** — independent tests: the authors did not have this data.

**Moon phase** — by the mean length of the lunar month (29.530589 days) from the new moon of 2000-01-06 18:14 UTC. The error of this formula is up to ~15 hours; this is checked against the dates of solar and lunar eclipses. For daily candles that is enough. *(After the run: on 15 eclipses of 1919–2026 the error is from −16.6 to +8.8 h, 9 h on average — that is, under a day; for half-cycles of 15 days this barely matters.)*

**Main test (one, in advance):** the mean daily return in the "new-moon half" (phase within ±7.4 days of the new moon) minus the mean return in the "full-moon half". The day's return is close to close, the phase is at the moment of the close.

**Significance, two ways:**
1. The t-statistic of the difference with a Newey–West correction (10 lags): accounts for volatility coming in clusters.
2. **Fake moons:** 2000 made-up cycles with a length of 20–40 days (except 28–31) and a random start. The same difference is computed for each. If the real moon does not stand out among the fake ones (above 95% of them), there is no effect: any random cycle gives such a difference.

**Criterion "there is an effect":** on **both** independent samples (S&P 2001–2026 and BTC) the difference is > 0, and the real moon is above 95% of the fake ones. On only one — a "weak hint". Otherwise — not confirmed.

**Additionally (not for the decision):**
- a table by 8 phases;
- the strategy "hold only in the new-moon half" with fees (BTC 0.1% + 0.05% slippage per trade, S&P 0.05%) against buy & hold and against the same strategies on fake moons.

## Results

Difference = the mean daily return in the new-moon half minus that in the full-moon half. "Per year" is this difference ×252 (S&P) or ×365 (BTC), to make clearer how small or large it is.

| Sample | Difference per day | "Per year" | Newey–West t | Above fake moons |
|---|---|---|---|---|
| S&P 500 1928–2000 (repetition) | +0.016% | +4.0% | +0.94 | 83% |
| **S&P 500 2001–2026 (independent)** | +0.004% | +1.0% | +0.16 | 57% |
| **BTC 2011–2026 (independent)** | **−0.018%** | −6.5% | −0.17 | 41% |

Significant would be a t above ~2 and "above 95% of the fake ones". No sample comes even close.

**By time segments** the sign of the difference jumps around. S&P by decade: in 6 of 10 the new moon is better, in 4 worse. BTC by two-year periods: in 3 of 8 better, in 5 worse. The biggest numbers (BTC 2013–2014: −0.36%/day, 2021–2022: +0.28%/day) have opposite signs.

**By 8 phases** the best and worst phases are different in each sample. For example, in the S&P 2001–2026 the "old moon" is +0.11%/day, while in 1928–2000 the same phase is −0.02%/day. If you look for the "best phase" in such a table, something will always turn up: 8 phases × several samples.

**The strategy "hold only in the new-moon half"** (25 trades a year):

| Sample | Buy & hold: year / Sharpe / drawdown | New moon with fees | Full moon with fees | Above fake moons (Sharpe) |
|---|---|---|---|---|
| S&P 1928–2000 | +6.1% / 0.41 / −86% | +2.8% / 0.27 / −53% | +0.7% / 0.12 / −76% | 82% |
| S&P 2001–2026 | +6.8% / 0.44 / −57% | +2.4% / 0.25 / −40% | +1.8% / 0.19 / −39% | 60% |
| BTC 2011–2026 | +75.8% / 1.11 / −85% | +23.4% / 0.66 / −78% | **+32.3% / 0.79** / −74% | 35% |

The drawdown is smaller only because half the time the money sits idle. On BTC "hold in the full moon" is even slightly better, i.e. the opposite of the hypothesis, but this is noise too.

## Conclusions
1. **The effect was not confirmed.** On both independent samples the difference is indistinguishable from zero: the real moon does not stand out among 2000 made-up cycles. On BTC the sign is even reversed. By the protocol's criterion — "not confirmed".
2. **On the old S&P data (1928–2000) the sign is the same as Dichev and Janes's, but weak** (t = 0.94, 83% of fake moons). On our data their result looks like lucky noise. Perhaps theirs is stronger thanks to many countries and a different index. But the main thing is that after publication, on new data, it disappeared. The usual fate of such "anomalies".
3. **Why "fake moons" are needed.** Any cycle splits the days into two halves, and the means of the halves are never exactly equal. The question is not "is there a difference" but "is it larger than that of a random cycle". Here — no.
4. **Useless for trading.** 25 trades a year eat even the little that exists, and sitting out of the market for half the time means losing almost all the growth. The champion and the strategies do not change.

---

# Experiment 2: four quarters of the lunar cycle and halving phases

**The user's idea:** split the lunar cycle into 4 segments and see whether the price grows in each (mean return and probability of growth). If there is a pattern and it is tied to the halving phase, the bot could buy or sell more actively in such segments.
**Script:** `docs/research/lunar_quarters.py`.

## Protocol (written BEFORE the run)
**Quarters** — segments between the main phases (each ~7.4 days): Q1 new moon → first quarter, Q2 first quarter → full moon, Q3 full moon → last quarter, Q4 last quarter → new moon.

**Measures for each quarter:**
- the mean daily return;
- the share of up days;
- the share of up **segments**: the price at the end of the quarter is higher than at the start (one such segment per quarter for each lunar month).

**Significance:** "spread" = best quarter minus worst quarter. It is compared with the spread of 2000 fake moons (cycles of 20–40 days, except 28–31, with a random start). A spread always exists by itself; the question is whether it is larger than that of a random cycle.

**Samples:** S&P 500 1928–2000, S&P 500 2001–2026, BTC 2011–2026. This data has already seen the split into halves (experiment 1), so there is no fully independent test here. The main thing is agreement between the samples.

**Criterion "there is a pattern" (by quarters):** the spread is above 95% of the fake moons **on all three** samples, **and** the best and worst quarters are the same on all three.

**Halving phases (BTC only)**, as in the `halving_cycle` filter (decision #19): growth — 0–18 months after the halving, bear — 18–30, accumulation — 30–48. The BTC halving phases are not applied to the S&P: there is no reason why they would have acted on stocks before 2012.
- In each phase — the same measures by quarter and the fake-moon test.
- **Repeatability across bear years:** there are four bear segments (2014-05→2015-05, 2018-01→2019-01, 2021-11→2022-11, 2025-10→2026-10). If the same quarter is the worst (or best) in all four, by chance this happens with probability 4 × (1/4)⁴ ≈ 1.6%. There are several tests of this kind (best and worst × 3 phases ≈ 6), so a random "hit" somewhere is expected in about 9% of cases.

**Criterion "there is a pattern with the halving":** in some phase the same quarter is the best (or worst) in **all** segments of that phase, **and** the spread in that phase is above 95% of the fake moons. Even then it is only a candidate: it can be tested only on the next cycles.

## Results of experiment 2

**Quarters over the whole history** (daily return / share of up days / share of segment-quarters when the price rose):

| Quarter | S&P 1928–2000 | S&P 2001–2026 | BTC 2011–2026 |
|---|---|---|---|
| Q1 new moon → 1st quarter | **+0.057%** / 52.4% / 57.4% | *+0.009%* / 52.2% / *53.1%* | *+0.205%* / 52.0% / 52.4% |
| Q2 1st quarter → full moon | +0.022% / 51.9% / 56.1% | +0.027% / 53.1% / 58.3% | +0.239% / 51.7% / **60.3%** |
| Q3 full moon → last quarter | +0.023% / 51.6% / 55.7% | +0.036% / **55.2%** / 58.3% | **+0.270%** / 52.3% / 55.3% |
| Q4 last quarter → new moon | +0.020% / 51.7% / 55.7% | **+0.063%** / 54.9% / **61.3%** | +0.268% / 51.8% / *47.6%* |
| Spread above fake moons (return / days / segments) | 62% / 15% / 11% | 48% / 70% / 84% | 3% / 1% / 93% |

- No spread is above 95% of the fake moons. The closest is "up segments" on BTC (93%: Q2 rises in 60% of lunar months, Q4 — in 48%). But on the S&P 2001–2026 Q4, on the contrary, is the best (61%).
- The best and worst quarters differ between samples. Q1 is the best on the old S&P and the worst by return on the new S&P and on BTC.
- The share of up days is almost the same in all quarters (on BTC 51.7–52.3%): the "probability of growth" does not depend on the moon.

**BTC: quarters within the halving phases** (best / worst quarter by daily return in each segment):

| Phase | Segments | Best | Worst | Spread above fake moons |
|---|---|---|---|---|
| growth (0–18 mo.) | 2012–14, 2016–18, 2020–21, 2024–25 | Q3, Q4, Q4, Q2 | Q1, Q2, Q2, Q4 | 38% / 4% / 41% |
| bear (18–30 mo.) | 2014–15, 2018–19, 2021–22, 2025–26 | **Q1, Q1, Q4, Q1** | Q4, Q4, Q2, Q2 | 69% / 33% / 86% |
| accumulation (30–48 mo.) | 2015–16, 2019–20, 2022–24 | Q2, Q1, Q3 | Q1, Q3, Q1 | 9% / 1% / 56% |

- **In no phase is there a quarter that was best or worst in all segments.** The criterion is not met.
- The closest is the bear phase: Q1 (the week after the new moon) is the best in 3 of 4 bear years. But the probability that *some* quarter happens to be the best in 3 or more of 4 segments by chance is about 20%. And we made 12 such tests (best and worst × 3 phases × by return and by up days). The bear year 2022 (Q1 −0.22%/day, the best — Q4) did not confirm it.

## Conclusions of experiment 2
1. **There is no pattern by quarters.** The best quarter changes from sample to sample, the spread is no larger than for made-up cycles, and the probability of an up day is the same in all quarters.
2. **With the halving phases the moon does not add up either.** Neither in growth, nor in bear, nor in accumulation is there a quarter that repeats from cycle to cycle. "Q1 in the bear 3 out of 4" is an expected coincidence at this number of tests.
3. **It cannot be used for the bot.** Tuning the bot to "Q1 in the bear phase" would mean fitting it to noise from 4 years of data. If we want to test this candidate honestly, the only way is to write it down now and look at the next bear year (by the halving pattern around 2029-10 → 2030-10).
4. The BTC bear phase is already visible from the price: the MA filter in the champion goes to USDT in a falling market (decision #20). The moon on top of it could affect at most the day of purchase, and that is fractions of a percent.

## Experiment 2b: quarters centred on the main phase (the user's question)
Variant 1 (above) — quarters **between** the main phases. Variant 2 — quarters **centred** on the main phase (±3.7 days): Q1 "around the new moon", Q2 "around the first quarter", Q3 "around the full moon", Q4 "around the last quarter". Run: `lunar_quarters.py --centered`. This is an additional attempt on the same data, not a new hypothesis. The criteria are the same.

| Sample | Best / worst by return | Spread above fake moons (return / days / segments) |
|---|---|---|
| S&P 1928–2000 | Q1 / Q3 | 15% / 76% / 73% |
| S&P 2001–2026 | Q1 / Q2 | 88% / 88% / 77% |
| BTC 2011–2026 | Q2 / Q3 | 4% / 33% / 43% |

| Halving phase (BTC) | Best in each cycle | Worst | Spread above fake |
|---|---|---|---|
| growth | Q2, Q2, Q1, Q3 | **Q1, Q1, Q2, Q1** | 29% / 63% / 49% |
| bear | Q1, Q3, Q1, Q2 | Q2, Q4, Q3, Q3 | 10% / 38% / 45% |
| accumulation | Q4, Q1, Q4 | Q1, Q3, Q3 | 78% / 14% / 21% |

**Conclusion:** the criterion is again not met: no spread above 95%, no quarter repeating in all cycles of a phase. The main thing is that the **"near-pattern" moved.** In variant 1 "Q1 is the best in 3 bear years of 4", in variant 2 this is absent (Q1, Q3, Q1, Q2). Instead a new "3 of 4" appeared: the week around the new moon is the worst in the growth phase. A real effect would not vanish from shifting the boundaries by 3.7 days and would not appear in another cell. This is how noise behaves.
