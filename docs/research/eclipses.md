# Solar and lunar eclipses and the BTC price

**Date:** 2026-11-28  **Data:** Bitstamp BTC/USD 1d, 2011-08 → 2026-11 (`data/bitstamp/1d/BTC-USD.csv`)
**Eclipse dates:** the NASA catalog (eclipse.gsfc.nasa.gov, tables SEdecade/LEdecade 2011 and 2021), entered into the script.
**Script:** `docs/research/eclipses.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; it changes neither strategies nor the champion. A continuation of `lunar_cycle.md`.

## The user's idea
Do solar and lunar eclipses affect BTC — separately and together? Did the peaks and bottoms of the cycles fall on eclipses?

## Protocol (written BEFORE the run)
**Events:** solar eclipses (33, 2011-11 → 2026-08), lunar (34, 2011-12 → 2026-08), all together (67). One more group — **eclipse seasons**: a solar and a lunar eclipse less than 20 days apart count as one event (by the date of the first). The event day D is the eclipse date in UTC.

**What we count for each event** (by daily closes):
1. "before": return from the close of D−8 to the close of D−1 (the week before the eclipse);
2. "week after": from the close of D−1 to the close of D+6 (the eclipse day and 6 days after);
3. "month after": from the close of D−1 to the close of D+29;
4. "volatility": the mean absolute daily return over D…D+6, divided by the median of the absolute value over the 60 days before D−1 (above 1 — "the market is nervous").

**Two control groups** (5000 samples of the same size each):
- **random days** from the same period;
- **ordinary moon:** for solar — new moons, for lunar — full moons, **without** an eclipse within ±3 days (the date is by the mean phase from `lunar_cycle.py`, error < 1 day). This is the main check: an eclipse differs from an ordinary new moon only in that the Moon stands on the Sun–Earth line.

**Criterion "there is an effect":** for some group of events and a metric the mean falls outside 2.5–97.5% of **both** control groups, **and** the sign is the same for the events of 2011–2018 and 2019–2026. There are 4 groups × 4 metrics = 16 checks in total. So one random "hit" outside 5% is almost expected (0.8 on average), and the two halves in time are mandatory.

**Peaks and bottoms:** for the main peaks (2013-12, 2017-12, 2021-11, 2025-10), intermediate ones (2013-04, 2021-04) and bottoms (2015-01, 2018-12, 2022-11, 2026-06 — so far) — how many days to the nearest eclipse. Comparison: the same mean distance for 10 random dates (5000 times). Eclipses come in seasons every ~173 days, so any date is no more than ~3 months from an eclipse: "there was an eclipse near the peak" by itself means nothing.

## Results
Check: all eclipses fell on the new moon or full moon of our formula to within 1 day.

"Above X%" — in what share of the 5000 control samples the mean was lower than for the eclipses. An effect by the criterion would be > 97.5% or < 2.5% in **both** control groups.

| Group (events) | Before (−7 d.) | Week after | Month after | Volatility | Above random days / ordinary moon (week after) |
|---|---|---|---|---|---|
| solar (33) | −0.7% | **+4.4%** | +17.5% | 1.39 | 89% / **100%** |
| lunar (34) | +3.0% | +1.6% | +13.5% | 1.55 | 45% / 41% |
| all together (67) | +1.2% | +3.0% | +15.5% | 1.47 | 78% / 91% |
| seasons (35) | +0.2% | +4.0% | +11.8% | 1.43 | 86% / 94% |
| *usual: random days* | +1.9% | +1.9% | +9.4% | 1.65 | |
| *usual: ordinary moon* | +1.5…2.9% | +0.6…2.1% | +8.0…8.4% | 1.65 | |

- **By the criterion there is no effect:** none of the 16 metrics fell outside the bounds of both control groups at once.
- **The near-miss is the week after a solar eclipse** (+4.4%, above 100% of the samples of ordinary new moons, but only 89% of random days). *Check after the run:* this is almost entirely one week — **2013-11, +67%** (BTC's surge to the 2013 peak). The median is only +1.2%, without the 3 best weeks +1.2% — ordinary values (62–92%). In 2019–2026 the mean is +0.9%. "Above 100% of the ordinary moon" came out also because for ordinary new moons the week after is just weak for BTC (+0.6% versus +1.9% for random days). It is the same noise as Q1 in the experiment with quarters.
- **"Month after"** is above the usual for all groups (+12…18% versus +8…9%), but only thanks to 2011–2018: then BTC was growing by tens of percent a month anyway. In 2019–2026 it is +3…5%, below the usual. Besides, the 30-day windows of the solar and lunar eclipse of the same season almost coincide, so there are fewer "independent" events than it seems.
- **Volatility after eclipses is not higher, but slightly lower than usual** (1.39–1.55 versus 1.65), but also within chance (6–35%). "The market gets nervous on eclipses" is not visible.
- The share of weeks in the plus after an eclipse is 55–63%, for ordinary days about 55%.

**Peaks and bottoms** (the nearest eclipse):

| Event | Date | Nearest eclipse |
|---|---|---|
| peak | 2013-04-09 | in 16 d. — lunar partial |
| peak | 2013-12-04 | 31 d. before — solar hybrid |
| peak | 2017-12-16 | in 46 d. — lunar total |
| peak | 2021-04-13 | in 43 d. — lunar total |
| peak | 2021-11-08 | in 11 d. — lunar partial |
| peak | 2025-10-06 | 15 d. before — solar partial |
| bottom | 2015-01-14 | in 65 d. — solar total |
| bottom | 2018-12-15 | in 22 d. — solar partial |
| bottom | 2022-11-21 | 13 d. before — lunar total |
| bottom (so far) | 2026-06-30 | in 43 d. — solar total |

On average 30.5 days to the nearest eclipse, for 10 random dates — 36.1 days. Random dates turn out even closer in 23% of cases. Peaks do not "stick" to eclipses: some eclipse is always within 1–2 months, since they come in seasons every ~173 days.

## Conclusions
1. **Eclipses do not affect BTC** — neither solar, nor lunar, nor together, nor as seasons. By the protocol's criterion there is no effect.
2. **The only striking number** (+4.4% over the week after a solar eclipse) rests on one week of November 2013. Without it — an ordinary week.
3. **The peaks and bottoms of cycles** are at a distance from eclipses that is usual for random dates.
4. Together with `lunar_cycle.md`: halves of the lunar cycle, two ways of dividing into quarters, quarters inside halving phases and eclipses were checked — there is no stable link between the BTC price and the Moon. We do not use it for the bot.
