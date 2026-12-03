# Hypothesis: the MA filter helps BTC, but not ETH and altcoins

**Date:** 2026-11-28  **Script:** `docs/research/filter_per_coin.py` (the backtest journal is not written)
**Status:** the hypothesis, variants and criteria were written **before** the calculation.

## Where the hypothesis comes from
In several studies in a row: on BTC the variants **with** the `ma_regime` filter are better, on ETH — **without** it (`multi_market_training.md`, `wf_compare.md`: on BTC 60/125 + MA250 is better than the champion's procedure in all windows, on ETH — 5/150 without a filter). The pattern was noticed on BTC and ETH, so **the main check is on the 14 validation coins**, which did not take part in finding it.

An important detail: the filter looks at **daily BTC** for any coin. So there are two versions of the hypothesis:
- **H1:** for ETH and altcoins it is better **without a filter**, for BTC — **with a filter**.
- **H2 (mechanism):** for altcoins a filter on **another** coin is bad; a filter on the coin's **own** moving average is no worse than without a filter.

## Variants (4h, Binance, fees from the config)
Filters: **N** — no filter; **B** — daily BTC above MA200; **O** — the daily price of **the coin itself** above its MA200 (for BTC O = B).

**Part 1 — fixed parameters** (no selection, so that only the effect of the filter is visible): MA pairs **20/150** (as the BTC champion) and **5/150** (the choice from 6 indices), each with N / B / O. Segments: full period, P1 (2017-08-17 → 2023-11-28), test part (from 2024-02).

**Part 2 — procedure walk-forward** (as #22: windows 1095/182, selection by Sharpe): grid fast {10, 20, 30} × slow {50, 100, 150}; filter **B** — with MA {100, 150, 200, 250} (= the champion's procedure), **O** — the same MAs on the coin itself, **N** — no filter (9 variants). Coins without enough history (less than 3 years + half a year) are skipped.

Coins: BTC, ETH and 14 validation coins (`validation_symbols`).

## Criteria (set in advance)
- **H1 is confirmed** if:
  1. on BTC variant **B** beats **N** by Sharpe in walk-forward and on P1 for both MA pairs;
  2. on validation coins **N** beats **B** by Sharpe in walk-forward on at least 2/3 of coins with data **and** on P1 for both pairs on at least 2/3 of coins.
- **H2 is confirmed** if on validation coins **O** is no worse than **N** by Sharpe (not lower by more than 0.05) in walk-forward on at least 2/3 of coins **and** O beats **B** on at least 2/3.
- Drawdown is compared separately and shown: the filter usually reduces it — even if Sharpe without a filter is higher, this matters for the decision (the champion's main merit is protection from falls).
- No decisions about the bot are made here; the result is input for the champion's recalculation (~2027-05).

## Results (2026-11-28, after the commit of the procedure)

### Procedure walk-forward (windows 1095/182): Sharpe / drawdown
| Coin | N — no filter | B — BTC filter (as the champion) | O — filter on the coin itself |
|---|---|---|---|
| BTC | 0.95 / −45% | **1.18 / −39%** | 1.18 / −39% (= B) |
| ETH | **1.16** / −47% | 1.06 / −45% | 0.84 / −59% |
| BNB | 1.21 / −60% | **1.37 / −51%** | 1.14 / −67% |
| XRP | 0.33 / −71% | **0.77 / −45%** | 0.27 / −66% |
| LTC | 0.20 / −85% | **0.28 / −80%** | 0.03 / −86% |
| ADA | 0.30 / −78% | **0.63 / −55%** | 0.26 / −76% |
| TRX | **0.40** / −68% | 0.31 / −60% | 0.22 / −66% |
| XLM | 0.18 / −75% | **0.52 / −59%** | 0.08 / −72% |
| ETC | −0.30 / −90% | −0.31 / −81% | **−0.12 / −72%** |
| SOL | 0.74 / −67% | **1.35 / −33%** | 1.24 / −43% |
| LINK | −0.00 / −72% | **0.34 / −61%** | 0.22 / −54% |
| UNI | 0.28 / −84% | **0.50 / −72%** | 0.32 / −81% |
| XMR | −0.03 / −53% | **0.32 / −23%** | −0.57 / −40% |
| ZEC | 0.95 / −81% | 0.87 / −73% | **0.98 / −70%** |
| DASH | **0.29** / −74% | 0.18 / −65% | 0.14 / −71% |
| PAXG | **1.18** / −25% | 0.86 / −16% | 0.74 / −26% |

### Fixed parameters (20/150 and 5/150): who is better by Sharpe, B or N
- **P1 (2017–2023):** no filter is better on **13 of 14** validation coins for both pairs, and **on BTC too** (20/150: 1.07 versus 0.90; 5/150: 1.21 versus 1.00) — but with the filter the drawdown is much smaller (BTC −48% versus −73%).
- **Test part (2024–2026):** the opposite — with the filter is better on most coins (BTC, XRP, LTC, ADA, XLM, ETC, LINK, UNI, XMR, DASH…).
Full tables by segment are in the script output.

### Criteria (set in advance)
- BTC: B beats N both in walk-forward and on P1 — **no** (in walk-forward yes: 1.18 versus 0.95; on P1 with fixed parameters — no).
- Validation coins: N beats B in walk-forward on only **5 of 14**; on P1 — 13 of 14 (both pairs).
- **H1 is not confirmed.**
- O no worse than N — on 6 of 14; O beats B — on only **2 of 14**. **H2 is not confirmed.**
- **Drawdown in walk-forward with the BTC filter is smaller than without a filter on 14 of 14 validation coins.**

## Conclusions
1. **"BTC likes the filter, ETH does not" is not a general pattern.** In walk-forward the BTC filter is better by Sharpe on 9 of 14 validation coins; "ETH is better without a filter" is a feature of ETH itself (or chance), it does not carry over to altcoins.
2. **The effect of the filter depends on the period, not on the coin:** in 2017–2023 (two powerful starts of a bull market: 2017 and 2020–2021) the filter costs Sharpe almost everywhere, including BTC — MA200 turns up late; in 2024–2026 and in walk-forward 2020–2026 (with the bear 2022) — it helps. That is why in earlier studies the "winner" depended on the chosen segment.
3. **The most stable effect of the filter is smaller drawdown: on 14 of 14 coins.** This is its role in the champion.
4. **The BTC filter is better than the filter on the coin itself** (better on 12 of 14): BTC is a better "thermometer" of the whole crypto market than an altcoin's own moving average. The current champion design (`reference_symbol: BTC/USDT`) is right.
5. **In practice:** we change nothing — the BTC filter stays for both coins. For the recalculation ~2027-05 the question "remove the filter for ETH" is closed: there are no grounds.
