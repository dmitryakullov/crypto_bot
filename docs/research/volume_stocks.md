# Testing volume on stocks: the S&P 500 since 1950 and 6 stock indices

**Date:** 2026-11-28  **Script:** `docs/research/volume_stocks.py` (the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation.

## Why
The rule "champion entry only at relative volume ≥ 1.5" was rejected on crypto by the protocol, but gave a broad weak effect
(`rel_volume.md`, #48: better on 20 of 24 validation coins, smaller drawdown almost everywhere). The coins are tied to each other and tested
on the same years, so an **independent** test is needed. Stocks fit: volume exists since 1950 (S&P 500), the markets are different,
there is no fake volume, and the rule is already fixed — it was neither chosen nor tuned on stocks. The champion's idea is transferred to stocks
"in candles": 1 index day = 1 crypto 4h candle (`long_history.md`, `multi_market_training.md`).

## Data
Yahoo, daily candles (`data/yahoo/1d/`), **only the period where volume exists:** S&P 500 from 1950-01, Nasdaq from 1984-10, FTSE from 1999-01,
DAX from 1999-11, Hang Seng from 2001-07, Nikkei from 2002-06 — to the end of the data (2026-11). Candles before the start of volume are dropped for both variants.

## Rule (everything "in candles", as in the champion transfer; nothing is fitted)
- Base signal: `ema_cross` × filter "index close above its own average over N days" (the average of **the index itself**, as in the earlier stock studies).
- **Volume — the same rule as on crypto, in candles:** RVOL = volume over the last 6 candles (including the current one) / (6 × the average candle volume
  over the 120 candles before them). Enter only on a candle where the base signal is 1 and RVOL ≥ **1.5**; if the signal is 1 and the volume is ordinary — wait while the signal holds.
  Exit by the base signal.
- **For reference (no criteria) — the window "in days":** volume over 1 day against the average over the 20 days before it, threshold 1.5.
- Fee 0.1% + slippage 0.05% per trade (as on crypto). Sharpe — by the real number of trading days per year.

## Checks
1. **Walk-forward (main):** like the champion procedure — grid fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250},
   selection by Sharpe on the training segment, windows **1095 training candles / 182 trading candles** (on daily stock data ≈ 4.3 years / 9 months).
   Separately without volume and with volume (the volume rule is the same for all grid variants, it is not in the grid). All 6 indices.
2. **Fixed BTC champion parameters** (20/150 + MA150): the whole S&P 1950–2026 and **by decades** (1950s … 2020s, 8 segments);
   the other 5 indices — their whole period with volume.
3. Trades: count, share of profitable, average profit and loss, small losses (smaller than −3%) — the same mechanism as on crypto, or not.

## Criteria (set in advance)
The idea "volume confirms the entry" is **confirmed on stocks** only if all at once:
1. S&P 500, walk-forward: Sharpe with volume is higher by at least 0.05, drawdown worse by no more than 5 pp;
2. S&P 500, fixed parameters: Sharpe with volume is higher over the full period **and** in 5 of 8 decades or more;
3. walk-forward: Sharpe with volume is higher on at least **4 of 6** indices;
4. fixed parameters: Sharpe with volume is higher on at least 4 of 6 indices.
Otherwise — **not confirmed**. The threshold, windows and grid are not changed after the result.

**What this means for crypto:** if confirmed — we take the recheck of ~2027-05 (#48) more seriously, but we still add nothing to the bot
before it; if not confirmed — "20 of 24 coins" is more likely a feature of crypto in 2020–2026 or chance.

## Expectation (written in advance)
Uncertain, most likely "not confirmed": on stocks the biggest volume spikes happen during sell-offs and panics, while growth often goes
on calm volume — the rule may often "wait" and be late with entries.

## Limitations
- The index volume at Yahoo is the total trading volume (for the S&P — across the exchange), not only for the index's companies; it is fine for "activity above usual".
- Stock volume over 76 years has grown thousands of times (especially after 2000 — high-frequency trading); relative volume compares
  only with neighbouring months, but a change in the trading regime may produce false spikes.
- The indices are without dividends; the indices are tied to each other (especially after 2000) — 6 indices are not 6 independent tests.

## Results (2026-11-28, after the procedure's commit)
Cross-check: the "no volume" variant gives exactly the same curve as the bot's `ema_cross` + `ma_regime` (S&P 500).

### Walk-forward (main check): Sharpe / drawdown / annualized
| Index (trading from) | No volume | Volume in candles (6/120) | Volume in days (1/20, reference) | Buy & hold |
|---|---|---|---|---|
| S&P 500 (1954) | **0.61** / −32% / +5.8% | 0.40 / −19% / +2.0% | 0.48 / −35% / +3.6% | 0.56 / −57% / +8.0% |
| Nasdaq (1989) | **0.70** / −36% / +9.1% | 0.37 / −22% / +2.4% | 0.46 / −34% / +4.2% | 0.60 / −78% / +11.7% |
| Nikkei (2006) | 0.18 / −38% / +1.5% | **0.24** / −23% / +1.8% | 0.31 / −28% / +3.0% | 0.38 / −61% / +6.2% |
| DAX (2004) | **0.37** / −33% / +4.1% | 0.19 / −23% / +1.1% | 0.27 / −31% / +2.5% | 0.50 / −55% / +8.4% |
| FTSE (2003) | **0.00** / −51% / −0.4% | −0.05 / −24% / −0.3% | −0.14 / −55% / −1.3% | 0.33 / −48% / +4.3% |
| Hang Seng (2005) | **0.26** / −41% / +2.7% | 0.21 / −38% / +1.7% | 0.28 / −31% / +2.7% | 0.23 / −65% / +2.6% |

### Fixed parameters 20/150 + MA150
- Sharpe with volume is higher on only **2 of 6** indices (Nikkei 0.36 → 0.37, FTSE −0.21 → −0.09); S&P 0.62 → 0.42, Nasdaq 0.69 → 0.28.
- **S&P by decades** (no volume → with volume): 1950s 1.14 → 0.87, 1960s 0.81 → 0.41, 1970s 0.34 → **0.52**, 1980s 0.89 → 0.67,
  1990s 0.79 → 0.06, 2000s 0.04 → −0.35, 2010s 0.30 → −0.24, 2020s 0.72 → 0.41 — better in only 1 of 8.
- **Several times fewer trades:** S&P 234 → 27 over 76 years, Nasdaq 138 → 11, the rest 71–131 → 10–19. The profitable share is higher (S&P 34% → 56%),
  small losses are fewer (140 → 8) — the same mechanism as on crypto — but too many profitable trends were missed.

### Criteria (set in advance)
1. S&P walk-forward: Sharpe 0.61 → 0.40 (drawdown −32% → −19%) — **no**.
2. S&P fixed: 0.62 → 0.42, decades better in 1 of 8 — **no**.
3. Walk-forward better on **1 of 6** indices — **no**.
4. Fixed better on **2 of 6** — **no**.
- **Result: not confirmed on stocks.** The expectation written in advance was confirmed.

## Conclusions
1. **On stocks volume at entry clearly hurts:** Sharpe is lower almost everywhere, in walk-forward and by decades. The window "in days" (reference) is also worse.
2. **The drawdown with volume is smaller almost everywhere (as on crypto), but this is a side effect of less time in the market,** not of a clever choice of entries:
   there are 5–12 times fewer trades. So on crypto too "drawdown smaller on 23 of 24 coins" cannot be considered proof that volume is useful —
   any rule that lets you into the market less often gives it.
3. **Why:** on indices a day-to-week with volume 1.5 times above usual occurs mostly during sell-offs and panics —
   when the base signal is already 0; calm growth goes on ordinary volume, and the rule skips it. Crypto volume is "jerkier",
   so there the 1.5 threshold triggers more often and hurts less. The 1.5 threshold is not equally strict in different markets — a limitation of the test.
4. **For crypto (#48):** there is no independent confirmation. "20 of 24 coins" is more likely a feature of crypto in 2020–2026 or chance.
   The recheck of ~2027-05 on new candles remains (it is written in advance and cheap), but expectations from it are low.
