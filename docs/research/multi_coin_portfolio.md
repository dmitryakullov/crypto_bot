# Hypothesis: the champion's portfolio on many coins is better than on BTC + ETH

**Date:** 2026-11-28  **Script:** `docs/research/multi_coin_portfolio.py` (the backtest journal is not written)
**Status:** hypothesis; procedure and criteria were written **before** the calculation.

## Why
An idea for later from #45: a demo bot on several coins at once, to "average out". We need to understand in advance
whether a basket of coins gives anything compared with the current bot (BTC and ETH in equal parts) — by Sharpe and drawdown.
We choose the coins **by rule**, not from the `coin_scoreboard.md` summary (it already shows on which coins
the strategy was good — choosing by it would be fitting).

## Coin sets (a rule, not results)
- **A — BTC + ETH** (like the current bot, the baseline for comparison).
- **B — all coins with Binance history before 2019-01-01:** BTC, ETH, BNB, NEO, LTC, ADA, XRP, EOS, XLM, TRX, ETC (11 coins).
- **C — all crypto coins we are allowed to trade:** BTC, ETH and 22 validation coins without PAXG (not crypto, a gold token)
  and without DOGE (a memecoin, trading is forbidden by #4) — 24 coins.

Delisted coins stay in (against survivorship bias): XMR (until 2024-02), EOS (until 2025-05). After the last candle
the coin's sub-account sits in USDT at the last price until the nearest rebalancing.

## How the portfolio works
- Like the future bot: each coin has its own sub-account, and the strategy on it is the champion (`ema_cross` + `ma_regime` on daily BTC, 4h).
- **Rebalancing every 182 days** (common dates from 2017-08-17, the same rhythm as the parameter recalculation): capital is split
  equally among the coins that have a curve on that date (data or a walk-forward segment). New coins enter
  the portfolio at the nearest rebalancing after they appear.
- The rebalancing cost is generous: on the transferred amount, fee + slippage as if the sub-account were entirely in the coin.
- Compared with **buy & hold of the same coins** with the same rebalancing and with **buy & hold BTC**.

## Two checks
1. **Fixed parameters, P1 = 2017-08-17 → 2023-11-28** (before the segment on which the champion's parameters were selected):
   ETH — 10/150 + MA200 (`champion_eth_4h`), all other coins — 20/150 + MA150 (`champion_btc_4h`).
2. **Walk-forward of the champion's procedure** for each coin separately (windows 1095/182, selection by Sharpe, grid
   fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250}). The portfolio — over the common segment from the first
   BTC test segment (≈2020-08) to the end of the data; a coin enters when its test segment begins.
   For reference (no criteria) — the same portfolio from 2023-11, when walk-forward has all the coins of set C.

## Criteria (set in advance)
- Set X (**B** or **C**) is **better than A** if **in both checks** portfolio X's Sharpe ≥ A's Sharpe + 0.05
  **and** X's drawdown is no worse than A's by more than 5 pp.
- **No worse than A** if in both checks Sharpe ≥ A − 0.05 and the drawdown is no worse by more than 5 pp (then the basket
  is fine as a way to "average out", but gives no gain).
- Otherwise — **worse than A**.
- Separately (a check that the idea works on a basket): the strategy portfolio X beats buy & hold of the same coins by Sharpe
  **and** by drawdown in both checks.
- We additionally show: the mean pairwise correlation of the sub-accounts' daily returns within the set and the share of time
  when at least half of the sub-accounts are in the coin.

## Expectation (written in advance)
More likely "no worse" or "worse" than "better": for most altcoins the strategy's Sharpe is lower than for BTC and ETH,
and the filter on daily BTC takes all sub-accounts into USDT at the same time — so the basket is protected from falls the same way
as BTC + ETH, and the "averaging" works only within a bull market.

## Limitations
- Binance data only; Bybit spot exists only from 2021-07 and many coins are not downloaded there. Whether each coin is on Bybit spot — not checked.
- The coins are strongly tied to BTC, so checks on different coins are not independent.
- The champion's parameters were selected on BTC/ETH 2023–2026; in P1 the BTC parameters were taken for altcoins without fitting.
- No decisions about the bot are made here: trading new coins is a separate decision that changes #4 and lowers `max_position_pct`.

## Results (2026-11-28, after committing the procedure)
Portfolio: return / drawdown / Sharpe. "Corr." is the mean pairwise correlation of the sub-accounts' daily returns;
"≥½" is the share of time when at least half of the sub-accounts are in the coin.

### P1 — fixed parameters, 2017-08-17 → 2023-11-28
| Set | Coins | Strategy | B&H of the same coins | Corr. | ≥½ in the coin |
|---|---|---|---|---|---|
| BTC alone | 1 | +505% / −44% / 0.94 | +756% / −84% / 0.83 | — | 33% |
| **A — BTC + ETH** | 2 | **+869% / −37% / 1.13** | +825% / −87% / 0.84 | 0.59 | 37% |
| B — history before 2019 | 11 | +663% / −33% / 0.97 | +425% / −86% / 0.74 | 0.45 | 28% |
| C — all allowed | 24 | +812% / −38% / 1.04 | +503% / −86% / 0.77 | 0.36 | 28% |

### Walk-forward of the champion's procedure, 2020-08-18 → 2026-11
| Set | Strategy | B&H of the same coins | Corr. | ≥½ in the coin |
|---|---|---|---|---|
| BTC alone | +751% / −39% / 1.18 | +432% / −77% / 0.77 | — | 40% |
| **A — BTC + ETH** | **+931% / −31% / 1.23** | +426% / −77% / 0.75 | 0.55 | 46% |
| B | +901% / −40% / 1.08 | +282% / −82% / 0.66 | 0.40 | 38% |
| C | +1052% / −45% / 1.13 | +377% / −83% / 0.71 | 0.38 | 36% |

For reference (no criteria), walk-forward from 2023-11, when portfolio C has all the coins: A +109% / −31% / 1.07;
B +73% / −39% / 0.70; C +138% / −43% / 0.96; BTC alone +107% / −25% / 1.09.

### Criteria (set in advance)
- **B against A:** P1 — Sharpe 0.97 against 1.13 → worse; walk-forward — 1.08 against 1.23, drawdown −40% against −31% → worse. **Outcome: worse than A.**
- **C against A:** P1 — 1.04 against 1.13 → worse; walk-forward — 1.13 against 1.23, drawdown −45% against −31% → worse. **Outcome: worse than A.**
- The strategy portfolio beats buy & hold of the same coins by Sharpe and drawdown — **yes, for all sets in both checks** (drawdown −33…−45% against −82…−87%).
- The expectation written in advance ("no worse" or "worse") was confirmed: **worse**.

## Conclusions
1. **A basket of many coins is not better than BTC + ETH** — neither by Sharpe (0.09–0.16 lower in both checks), nor by drawdown
   (9–14 pp deeper in walk-forward). C's return is sometimes higher (walk-forward +1052% against +931%), but at the cost of more risk.
2. **Why the "averaging" did not help:** the sub-accounts' correlation is indeed lower (0.36–0.45 against 0.55), but for most
   altcoins the strategy itself earns less (Sharpe 0.0–0.6 for half of the coins), and this outweighs the gain from diversity.
   And in falls the BTC filter takes all sub-accounts into USDT at once, so the basket's protection from crashes is the same as BTC + ETH's — not better.
3. **The strategy's idea works on a basket too:** every set beats buy & hold of the same coins by both Sharpe and drawdown (half as large).
4. **For the demo bot:** BTC + ETH remains the best option. Picking only the "good" coins from `coin_scoreboard.md` for the basket
   (SOL, NEAR, AVAX…) is fitting to results already seen; such a choice can honestly be tested only on future data.

## A note on the calculation
- In walk-forward each coin's curve ends at the last **full** test segment (up to 6 months before the end of the data,
  different for different coins). After that the coin leaves the portfolio at the nearest rebalancing (so at the end portfolio B has 7 coins of 11,
  and C — 17 of 24). This is the same for all sets and affects Sharpe by hundredths.
- The first run crashed on a time-zone error in the dates (before the walk-forward tables); fixed, the procedure was not changed.
