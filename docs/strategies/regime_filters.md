# Market regime filters (stage-4 experiments, decision #19)

**Status:** ma_regime — the main filter (decision #20); halving_cycle — an observed experiment
**Code:** `bot/filters/ma_regime.py`, `bot/filters/halving_cycle.py`, `bot/strategy/always_in.py`
**Variants in the config:** `ema_cross_ma200`, `ema_cross_halving`, `hold_ma200`, `hold_halving`
**Created:** 2026-11-27  **Updated:** 2026-11-27

One passport for all four variants: this is one experiment, "does the regime filter help".

## Idea and hypothesis
Big losses happen in bear markets (2018, 2022). If we do not hold the coin when the market is "bearish", drawdowns can be greatly reduced.
- **ma_regime (main):** trade only when daily BTC is above its 200-day moving average. The regime is determined by price and adapts by itself.
- **halving_cycle (for comparison):** do not trade from the 18th to the 30th month after the halving. The window was chosen "by eye" on the same history (peaks 2017-12 and 2021-11), so the result on 2017–2023 is overfitting. **The only independent check is the 2024 cycle.**

## Rules
- Final signal = the strategy's signal AND the filter's permission.
- `hold_*` = "always in position" + filter: the pure effect of the filter without a strategy.
- `ema_cross_*` = `ema_cross` 20/50 + filter.
- For ETH the ma_regime filter looks at **BTC** (decision #19).
- No look-ahead: a daily candle is used only after it closes (verified by tests and review).

## Parameters
| Filter | Parameter | Value | What was tried |
|---|---|---|---|
| ma_regime | period | 200 days | only 200 |
| ma_regime | reference_symbol | BTC/USDT | only BTC |
| halving_cycle | bear_start_months / bear_end_months | 18 / 30 | only 18/30 (chosen from history) |

## Results (2026-11-27)

### Test part, Binance (2024-02 → 2026-11), strategy / B&H (strategy drawdown)
| Variant | BTC 4h | BTC 1d | ETH 4h | ETH 1d |
|---|---|---|---|---|
| ema_cross (no filter) | +34% / +17% (−32%) | +27% / +22% (−41%) | −15% / −39% (−55%) | +47% / −36% (−46%) |
| **ema_cross_ma200** | +24% / +17% (−29%) | **+44%** / +22% (−33%) | +3% / −39% (−54%) | **+54%** / −36% (−46%) |
| ema_cross_halving | +36% / +17% (−32%) | +25% / +22% (−41%) | +15% / −39% (−55%) | +44% / −36% (−46%) |
| **hold_ma200** | +25% / +17% (−34%) | +30% / +22% (−32%) | +5% / −39% (−58%) | +10% / −36% (−58%) |
| hold_halving | +55% / +17% (−40%) | +61% / +22% (−37%) | +0% / −39% (−65%) | +6% / −36% (−64%) |

### Test part, Bybit from 2022 (test ~2025-05 → 2026-11)
| Variant | BTC 4h | BTC 1d | ETH 4h | ETH 1d |
|---|---|---|---|---|
| **ema_cross_ma200** | +1% / −43% (**−14%**) | −8% / −42% (−26%) | +16% / −33% (−34%) | +68% / −32% (**−22%**) |
| ema_cross_halving | −9% / −43% (−18%) | −18% / −42% (−31%) | +27% / −33% (−27%) | +57% / −32% (−22%) |
| hold_ma200 | −3% / −43% (−21%) | −2% / −42% (−20%) | +19% / −33% (−38%) | +21% / −32% (−38%) |
| hold_halving | −24% / −43% (−40%) | −23% / −42% (−37%) | +11% / −33% (−46%) | +13% / −32% (−45%) |

### Random 1-year windows (200 windows, seed 42)
Share of windows where the variant beat B&H / median return (B&H) / median drawdown (B&H).

**Whole history** (optimistic for halving: the window was chosen from it):
| Variant | BTC 4h | BTC 1d | ETH 4h | ETH 1d |
|---|---|---|---|---|
| ema_cross | 40% / +40% (+40%) / −34% (−53%) | 60% / +38% (+40%) / −29% (−52%) | 52% / +14% (+7%) / −40% (−63%) | 56% / +32% (+10%) / −42% (−62%) |
| ema_cross_ma200 | 40% / +25% / −27% | 45% / +45% / −25% | 48% / +14% / −36% | 54% / +35% / −33% |
| hold_ma200 | 36% / +35% / −31% | 34% / +36% / −28% | 54% / +24% / −40% | 56% / +24% / −40% |
| hold_halving | 56% / +86% / −30% | 59% / +89% / −26% | 60% / +56% / −45% | 61% / +57% / −45% |

**Test part only** (windows overlap heavily: ~2.8 years of data):
| Variant | BTC 4h | BTC 1d | ETH 4h | ETH 1d |
|---|---|---|---|---|
| ema_cross | 56% | 59% | 79% | 84% |
| ema_cross_ma200 | 50% | 60% | 78% | 86% |
| hold_ma200 | 48% | 48% | 69% | 70% |
| hold_halving | 73% | 72% | 72% | 76% |

### Walk-forward for `ema_cross_ma200` (Binance, 2026-11-27)
Tuning every 182 days by Sharpe over the last 1095 days, a grid of 36 combinations: fast {10,20,30} × slow {50,100,150} × MA period {100,150,200,250}. Test segments 2020-08 → 2026-08, 12 steps.
**The honest comparison is tuning versus buy & hold.** The fixed 20/50/200 were chosen with a look at the history, so this is not out-of-sample.

| | Tuning: return / drawdown / Sharpe | Buy & hold | Fixed 20/50/200 (reference) |
|---|---|---|---|
| BTC 1h | +287% / −38% / 0.86 | +430% / −77% / 0.77 | +94% / −45% / 0.51 |
| **BTC 4h** | **+748% / −39% / 1.18** | +430% / −77% / 0.77 | +350% / −42% / 0.92 |
| BTC 1d | +380% / −43% / 0.84 | +448% / −77% / 0.78 | +815% / −41% / 1.14 |
| ETH 1h | +636% / −42% / 1.02 | +352% / −81% / 0.71 | +327% / −61% / 0.80 |
| **ETH 4h** | **+931% / −45% / 1.06** | +344% / −81% / 0.71 | +231% / −58% / 0.67 |
| ETH 1d | +356% / −57% / 0.73 | +343% / −79% / 0.71 | +792% / −63% / 0.96 |

Frequently chosen parameters:
- on 4h — **a long slow EMA (slow=150)** and MA 100–200 (BTC: 30/150/MA100 in 7 of 12 steps);
- on 1d — more spread.

What the procedure picks now (training 2023-11 → 2026-11):
- BTC 4h: 20/150 + MA150 (the top 3 are almost equal: all with slow=150);
- ETH 4h: 10/150 + MA200;
- BTC 1d: 10/50 + MA100;
- ETH 1d: 30/50 + MA200.

Walk-forward conclusions:
- **Against buy & hold on honest new data:** drawdown about half as large everywhere (−38…−57% versus −77…−81%), Sharpe higher in all 6 cases, return higher in 4 of 6.
- **The best result is 4h with tuning:** BTC +748%, ETH +931% with drawdown −39…−45%. The choice on 4h is stable: a plateau with slow=150, neighbouring combinations give almost the same result. This is a good sign, not a random peak.
- The "textbook" 20/50 on 4h are too short (that is 3 and 8 days). On 1d the same 20/50 look great, but that is a hindsight estimate.

### The champion (decision #22, 2026-11-27)
`champion_btc_4h` (20/150 + MA150) and `champion_eth_4h` (10/150 + MA200), parameters chosen by walk-forward on 2023-11 → 2026-11.
Backtest with them (Binance, test part 2024-02 → 2026-11): BTC +72% versus B&H +17% (drawdown −22%), ETH +97% versus −39% (−38%). Bybit 2025-06 → 2026-11: BTC +0% versus −43%, ETH +36% versus −33%.
**This is in-sample:** the parameters were chosen on the same years. The honest estimate is the walk-forward table above.

### Strengthened champion check (decision #24, 2026-11-27)
**2b. Stress tests (Binance 4h, test part, strategy / B&H):**
| | Normal | Fee ×2 | Slippage ×3 | Delay 1 candle | All at once |
|---|---|---|---|---|---|
| BTC | +72% / Sh 0.84 / −22% | +65% / 0.79 / −23% | +65% / 0.79 / −23% | +76% / 0.87 / −21% | +64% / 0.78 / −24% |
| ETH | +97% / 0.86 / −38% | +88% / 0.81 / −40% | +88% / 0.81 / −40% | +105% / 0.90 / −42% | +88% / 0.81 / −45% |
It holds up: there are few trades (~7 a year), so costs and delay hardly matter.

**2c. Other coins (not traded, validation only), 4h, test part:** the strategy beat B&H on **9 of 11** coins (BTC parameters); the exceptions are TRX (−5% versus +143%, the market rose smoothly) and XMR (−35% versus −19%). Drawdown is smaller than B&H's on 10 of 11. On "weak" coins (LTC, ETC) the strategy also lost, but less than the market.
- **UNI** (added 2026-11-27, from 2020-09): test part +22% versus −67%, drawdown −40% versus −84%, better than 91% of random strategies.
- **XMR** (added 2026-11-27): on Binance only 2019-03 → 2024-02 (delisted), so its test part is 2022-08 → 2024-02. The strategy **does not work**: −35% versus −19%, Sharpe −0.74, worse than 91% of random strategies. Probable reason: Monero has its own dynamics (a privacy coin, its own news and delistings), while the regime filter looks at BTC.

**3b. Significance (4h, 1000 bootstrap histories, 500 random strategies):**
| | Sharpe [5%–95%] | B&H Sharpe | P(>B&H) | Annual excess over B&H [5%–95%] | Better than random |
|---|---|---|---|---|---|
| BTC, test part | 0.84 [−0.18…1.78] | 0.35 | 82% | +14% [−25…+49] | 90% |
| ETH, test part | 0.86 [−0.41…1.97] | 0.05 | 93% | +43% [−6…+85] | 93% |
| BTC, whole history | 0.98 [0.38…1.55] | 0.76 | 76% | +1% [−44…+35] | **99%** |
| ETH, whole history | 1.06 [0.45…1.61] | 0.64 | 89% | +23% [−34…+68] | **99%** |

**4b. Walk-forward with other windows (tuning versus B&H):**
| Windows | BTC: return / drawdown / Sharpe | ETH |
|---|---|---|
| 3 years / half year (main) | +748% / −39% / 1.18 (B&H +430% / −77% / 0.77) | +931% / −45% / 1.06 (B&H +344% / −81% / 0.71) |
| 2 years / quarter | +494% / −36% / 0.87 (B&H +599% / −77% / 0.75) | +2056% / −42% / 1.16 (B&H +958% / −81% / 0.81) |
| 4 years / year | +152% / −32% / 0.79 (B&H +43% / −77% / 0.40) | +124% / −41% / 0.63 (B&H −37% / −81% / 0.20) |

**Result of the strengthened check:**
- **Reliably proven:** the champion **cuts drawdowns roughly in half** — on both coins, on 8 of 9 other coins, with any walk-forward windows and with stress costs.
- **Entry moments are not random:** on the whole history the champion is better than 99% of random strategies with the same number of trades and time in position.
- **NOT proven:** that the champion earns **more** than buy & hold. The excess return is indistinguishable from zero (the intervals are wide and include a loss), and with 2 years / quarter windows on BTC the return is below B&H.
- **How to understand the strategy:** it is first of all **protection against large falls** with a return "about like the market", not a way to beat the market in profit. Sharpe is above the market in all walk-forward variants, but with a large spread.

## Conclusions
- **The 200-day average filter reliably reduces drawdowns.** On Bybit 2025–2026 the `ema_cross_ma200` drawdown is −14…−34% versus −30…−52% without the filter. Return is sometimes higher and sometimes lower, on average about the same.
- **The best combination on the test part is `ema_cross_ma200` on 1d:** BTC +44% (B&H +22%), ETH +54% (B&H −36%), drawdown −33…−46%.
- **`hold_ma200` on its own (without ema_cross)** is a simple and clear strategy: it beat B&H on the test part in all 8 cells, but in yearly windows over the whole history it more often lags B&H (34–56%) because it misses the start of a rise.
- **The halving filter on the only independent cycle (2024) did well on BTC:** `hold_halving` +55…+61% versus +17…+22%. Its "bear phase" window started on 2025-10-20, near the real peak. But this is **a single case**, and the 18/30 window was chosen from past cycles. On ETH and on Bybit 2025–2026 it is worse than the price filter.
- By the rule of decision #19 ("if the price filter is not worse, take it") the result is mixed: on BTC in the test part the calendar is better, on ETH and in drawdowns the price filter is. **Recommendation: the main one is ma_regime, keep halving_cycle as an observed experiment.** Check it again after the 2028 cycle.

## What to try next
- Choose the moving-average period (100/150/200/250) with walk-forward rather than "from the textbook".
- For ETH try ETH's own 200-day average instead of BTC's.
- ~~Combination: ma_regime AND halving_cycle~~ — checked 2026-11-28 (`docs/research/champion_halving.md`, decision #44): not better than the champion on Bybit and in the test part; the gain comes only from the 2018 and 2022 cycles, from which the window was chosen. Repeat after the bear phase ~2029-10 → 2030-10.

## Change history
- 2026-11-27: created. First series: 16 backtest runs (4 variants × 4h/1d × Binance/Bybit) and 40 window analyses.
