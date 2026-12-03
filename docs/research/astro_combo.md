# All together: moon + eclipses + halving — a demonstration of overfitting

**Date:** 2026-11-28  **Data:** Bitstamp BTC/USD 1d, 2012-11-28 → 2026-11 (`data/bitstamp/1d/BTC-USD.csv`)
**Script:** `docs/research/astro_combo.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; it changes neither strategies nor the champion. A continuation of `halving_cycles.md`, `lunar_cycle.md`, `eclipses.md`.

## The user's question
If we combine moon quarters, eclipses and halving phases, will something useful come out? Expectation before the run: on the training years the rule will look good, on the test years it will fall apart; if anything works, it will be thanks to the halving, not the moon.

## Protocol (written BEFORE the run)
**Features of a day:**
- moon quarter — 4 (as in variant 1 of `lunar_cycle.md`: between the main phases);
- eclipse window — yes/no: the day of an eclipse and 6 days after (any, solar or lunar; NASA dates from `eclipses.py`);
- halving phase — 3: growth (0–18 months), bear (18–30), accumulation (30–48).

In total **24 cells**. The data starts from the first halving, 2012-11-28.

**Training:** 2012-11-28 → 2020-12-31. **Test:** 2021-01-01 → 2026-11-26 (these years are not used when choosing cells).

**The "all together" rule:** over the training years we compute the mean daily return in each cell. We hold BTC in the 12 best cells, in the 12 worst — USDT. The signal is known in advance (the moon, eclipses and halving are predictable), no shift is needed. Fee 0.1% + slippage 0.05% per trade.

**What we compare with:**
- buy & hold;
- **halving only:** we hold in those halving phases where the mean return in training is > 0 (without the moon and eclipses);
- **fake moons and eclipses:** 500 times the same "all together" rule, but the quarters come from a made-up cycle of 20–40 days (except 28–31), and the eclipse dates are shifted by random 20–150 days. The halving stays real.

**The criterion "the moon and eclipses add something":** on the test the "all together" rule is better by Sharpe than "halving only", **and** better than 95% of the rules with fake moons. Additionally: whether the order of cells (best/worst) matches in training and test — the rank correlation of the cell means.

## Results

| Rule | Training 2012-11 → 2020: per year / Sharpe / drawdown | **Test 2021 → 2026-11** | Trades per year |
|---|---|---|---|
| buy & hold | +162% / 1.55 / −85% | +13% / 0.50 / −77% | 0 |
| halving only (USDT in the bear phase) | +243% / 1.98 / −71% | **+48% / 1.08 / −53%** | 1 |
| all together (moon + eclipses + halving) | +238% / **2.06** / −71% | +16% / **0.56** / −53% | 10 |
| all together with fake moons (500 times), Sharpe | median 2.10 (1.95…2.34) | median 0.82 (0.50…1.05) | |

- **In training "all together" looks the best** (Sharpe 2.06 versus 1.98 for the halving alone). On the test it is **twice as bad** as the halving (0.56 versus 1.08) and almost equal to buy & hold (0.50).
- **The order of cells did not repeat:** the rank correlation of cell means training↔test is **+0.02**, i.e. zero. The best training cells are random on the test. For example, "bear, eclipse, Q1": +0.65%/day → −0.44%/day.
- **Fake moons give the same in training** (median Sharpe 2.10). A beautiful result in training comes out of any noise if the cells are chosen on the same data. On the test the real moon is worse than 90% of the fake ones. More important is something else: **more than 95% of the variants** with fake moons are worse than the halving alone on the test (the upper 5–95% bound is 1.05 < 1.08), and so is the real moon. Adding noise almost always took away the result.
- **Some cells are almost empty** (0–3 days). A solar eclipse is always at new moon and a lunar one at full moon, so "eclipse + Q2/Q4" almost never occurs. For example, "bear, eclipse, Q2" in training is +4.75%/day — that is 2 days, and on the test −9.91% — 1 day. This is what overfitting looks like: the rule rests on random days.

## Conclusions
1. **The expectation was confirmed.** By the protocol's criterion the moon and eclipses add nothing: on the test the "all together" rule is worse than both "halving only" and 90% of fake moons.
2. **The main lesson for ML:** the more features and cells, the better the result in training and the worse on new data. Training proves nothing by itself: only the test can be looked at.
3. **"Halving only" is good on the test (Sharpe 1.08), but this is not a clean check.** The 18–30 month window was chosen in decision #19 on the whole history, including the years 2021–2022. Only two bear segments fell into the test years. In essence this is the same "exit to USDT in a bear market" that the champion's MA filter does (walk-forward Sharpe 1.06–1.18, decision #22), only by the calendar, not by price. The champion does not change.
