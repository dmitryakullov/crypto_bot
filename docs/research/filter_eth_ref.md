# Hypothesis: for altcoins the filter on ETH is better than the filter on BTC

**Date:** 2026-11-28  **Script:** `docs/research/filter_eth_ref.py` (the backtest journal is not written)
**Status:** the hypothesis and criteria were written **before** the calculation.

## The user's idea
ETH is often called the "leader of altcoins": many altcoins move closer to ETH than to BTC. Then a filter "daily ETH is above its MA" could show more precisely when altcoins are doing well than the current filter on BTC. A continuation of `filter_per_coin.md` (there the BTC filter turned out better than the filter on the coin itself and reduced drawdown on 14 of 14 coins).

## Variants (4h, Binance, fees from the config)
- **E** — daily **ETH** above its MA (new);
- **B** — daily **BTC** above its MA (as in the champion);
- **N** — no filter.

**Procedure walk-forward (main criterion):** windows 1095/182, selection by Sharpe; grid fast {10, 20, 30} × slow {50, 100, 150}, for E and B — MA {100, 150, 200, 250} (36 variants), for N — 9 variants.
**Fixed parameters (additional):** 20/150 and 5/150 with MA200 (E and B) and without a filter; segments P1 (2017-08-17 → 2023-11-28), test part (from 2024-02), full period.

Coins: 14 validation coins (the main thing); out of curiosity — BTC with the ETH filter (and ETH with the BTC filter — this is the current champion).

## Criteria (set in advance)
- **The hypothesis is confirmed** if in walk-forward **E beats B by Sharpe on at least 2/3 of validation coins** with enough history **and** E's drawdown is worse than B's by no more than 5 pp on at least 2/3 of these coins.
- We also show: on how many coins E beats B on P1 and the test part with fixed parameters; E versus N.
- No decisions about the bot are made here: the bot trades only BTC and ETH (#4); the conclusion will be useful if we ever add altcoins (for example SOL or XRP as a separate bot, #25).

## Results (2026-11-28, after the commit of the procedure bb24ac9)

### Procedure walk-forward (windows 1095/182): Sharpe / drawdown
| Coin | E — ETH filter | B — BTC filter | N — no filter |
|---|---|---|---|
| BNB | 1.32 / −55% | **1.37 / −51%** | 1.21 / −60% |
| XRP | **0.89 / −47%** | 0.77 / −45% | 0.33 / −71% |
| LTC | **0.44 / −65%** | 0.28 / −80% | 0.20 / −85% |
| ADA | 0.35 / −64% | **0.63 / −55%** | 0.30 / −78% |
| TRX | 0.34 / −57% | 0.31 / −60% | **0.40** / −68% |
| XLM | **0.63 / −56%** | 0.52 / −59% | 0.18 / −75% |
| ETC | −0.50 / −88% | −0.31 / −81% | **−0.30** / −90% |
| SOL | 1.18 / −29% | **1.35 / −33%** | 0.74 / −67% |
| LINK | 0.34 / −63% | 0.34 / −61% | −0.00 / −72% |
| UNI | **0.75 / −71%** | 0.50 / −72% | 0.28 / −84% |
| XMR | −0.14 / −43% | **0.32 / −23%** | −0.03 / −53% |
| ZEC | **0.96** / −82% | 0.87 / −73% | 0.95 / −81% |
| DASH | **0.72 / −65%** | 0.18 / −65% | 0.29 / −74% |
| PAXG | 1.04 / −15% | 0.86 / −16% | **1.18** / −25% |
| *BTC (out of curiosity)* | 0.95 / −42% | **1.18 / −39%** | 0.95 / −45% |

### Fixed parameters: on how many validation coins E beats B by Sharpe
| Segment | 20/150 + MA200 | 5/150 + MA200 |
|---|---|---|
| P1 (2017–2023) | 10 of 14 | 9 of 14 |
| test (2024–2026) | 12 of 14 | 13 of 14 |
| full period | 13 of 14 | 11 of 14 |

### Criteria (set in advance), walk-forward
- E beats B by Sharpe: **9 of 14** (needed ≥ 2/3, i.e. 10) — **not met, one coin short**.
- E's drawdown is no worse than B's by more than 5 pp: 10 of 14 — met.
- E beats N: 10 of 14.
- **The hypothesis is formally not confirmed** (borderline result).

## Conclusions
1. **The ETH filter for altcoins is no worse than the BTC filter and seems slightly better:** in walk-forward it is better on 9 of 14 coins (one short of the pre-set threshold), with fixed parameters it is better on most coins **on all three segments** (9–13 of 14). Drawdown is similar for both filters, both much better than without a filter.
2. **For BTC itself the ETH filter is worse** (walk-forward 0.95 versus 1.18): BTC is better off looking at itself.
3. The hypothesis is formally not accepted — the rule was written in advance, we do not move the threshold. But this is a **strong candidate**: if we ever add a bot on an altcoin (for example SOL or XRP, #25), compare the ETH and BTC filters for it separately with a pre-registered check.
4. **Nothing changes for the current bot:** it trades BTC and ETH, both use the BTC filter (`filter_per_coin.md`).
