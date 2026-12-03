# Long/short on other markets: 6 stock indices (up to 99 years) and 24 validation coins

**Date:** 2026-11-29  **Scripts:** `docs/research/funding_fetch.py` (coin funding), `docs/research/long_short_wide.py` (calculation; the backtest journal is not written)
**Status:** procedure and criteria were written **before** the calculation. A study on history (decision #51), the bot does not change.

## Why
In `long_short.md` the rule "short when both signals are down" (variant B) did not help on BTC but earned on ETH. Question: is this a general
pattern or a feature of ETH in recent years? Two independent checks; the rule and execution model are **the same**, nothing is fitted.

## Rule (like variant B in `long_short.md`)
- Bull (champion signal 1: fast EMA > slow **and** the reference price above its daily average) → hold the asset.
- Bear (EMA down **and** the reference below its average) → short 1x. Everything else → cash.
- Compared with A (champion: cash in a bear market). Signal at the close, trade at the next candle's open.

## Part 1 (main): 6 stock indices, Yahoo daily candles
S&P 500 (from 1928), Nasdaq, Nikkei, DAX, FTSE, Hang Seng — the whole history of each.
- Parameters "in candles" (`long_history.md`): **20/150 + MA150**, the filter on the average of **the index itself** (as in `spx_significance.py`).
- Costs: fee 0.1% + slippage 0.05% (as everywhere). **The cost of the short is 3% per year** of the position (dividends paid by
  the holder of the short, + borrowing fee; Yahoo indices have no dividends, so without this charge the short would look better than it is).
  Accrued on every candle: 3% / 252.
- Sharpe on daily candles (252 per year). 1x liquidation — as in `long_short.py`.
- For the S&P separately — by era: 1928–1949, 1950–1979, 1980–1999, 2000–2026.

**Part 1 criteria (set in advance):** the short on indices **works** only if all of these hold:
1. B's Sharpe is higher than A's by at least **0.05** on **4 of 6** indices;
2. on the S&P 500 (the longest history) — also higher by at least 0.05;
3. the shorts are in total in profit on at least 4 of 6 indices.
(In the discussion it was "4 of 7" — the S&P is among the 6 indices, so 4 of 6.)

## Part 2 (additional): 24 validation coins, Binance 4h
- The champion's BTC parameters **20/150 + MA150**, the filter is **on BTC** (as in the champion's checks on coins, step 2c).
- Funding — the real history of Binance USDT-M perpetual futures for each coin. We count from the start of the coin's funding to the end of its candles.
  Coins without funding history (no future, or it was delisted and the history is unavailable) are skipped and named.
- Costs — as in `long_short.py`: spot 0.1% + 0.05%, future 0.055% + 0.05%.

**Part 2 criterion:** B's Sharpe is higher than A's on at least **2/3** of the coins with data; in addition we count separately on how many coins the drawdown is no worse
by more than 5 pp and the shorts are in profit.
**Caveat (in advance):** almost all altcoins have been falling against BTC since 2022 and **in the same years**, so 24 coins are not
24 independent checks. Success in part 2 without success in part 1 means "the short works on coins that fell", not a general pattern.

## Overall outcome (decided in advance)
- Part 1 passed → a short in a bear market is a general pattern; a reason to keep thinking about futures (by a separate decision, #51).
- Part 1 did not pass → the ETH result is a feature of recent years; "short only ETH" can be tested only on future data.

## Expectation (written before the calculation)
Part 1 will most likely **not pass**: stocks grow on average (~7% a year), bear-market bounces are sharp, and the short costs 3% a year. The short may help
in 1929–1932 and 2000–2002 (long declines). Part 2 will most likely **pass** formally (altcoins fell against BTC), but by the caveat above this means little.

## Results (2026-11-29, after committing the procedure)
Check: A on the S&P matched the bot's backtester. EOS skipped (no funding history), PAXG — only from 2025-03.

### Part 1: indices. Sharpe / drawdown / return per year
| Index | A. Champion | B. Long/short | Buy & hold | Shorts: how many, winners, together |
|---|---|---|---|---|
| S&P 500 (from 1928) | **0.55 / −41%** / +5.7% | 0.30 / −53% / +3.4% | 0.42 / −86% / +6.3% | 192, 17%, **−89%** |
| Nasdaq (from 1971) | **0.76 / −47%** / +9.0% | 0.39 / −59% / +5.2% | 0.59 / −78% / +10.3% | 105, 14%, −86% |
| Nikkei (from 1965) | **0.55 / −35%** / +6.1% | 0.29 / −76% / +3.5% | 0.41 / −82% / +6.4% | 140, 19%, −78% |
| DAX (from 1987) | 0.39 / −40% / +4.4% | 0.18 / −69% / +1.6% | 0.49 / −73% / +8.7% | 72, 15%, −66% |
| FTSE (from 1984) | 0.14 / −61% / +0.9% | −0.20 / −91% / −3.7% | 0.41 / −53% / +5.7% | 113, 8%, −87% |
| Hang Seng (from 1986) | 0.30 / −47% / +3.4% | 0.08 / −76% / −0.5% | 0.35 / −65% / +5.6% | 92, 15%, −79% |

S&P by era (A against B, Sharpe / return per year): 1928–1949 0.41 / +5.2% against 0.35 / +5.2%; 1950–1979 0.79 / +6.1% against 0.50 / +4.8%;
1980–1999 0.85 / +9.6% against 0.39 / +4.6%; 2000–2026 0.34 / +3.1% against 0.06 / −0.2%. **The short is worse in all eras**, even in the Great Depression
and in 2000–2002 it only caught up.

### Part 2: 23 coins (from the start of each one's funding, ≈ 2020 → 2026)
- B's Sharpe is higher than A's on **13 of 23**: AVAX, DOT, FIL, NEO, XTZ, ATOM, ALGO, UNI, LTC, ETC, PAXG, BNB, NEAR (the last two — by 0.01–0.02).
- Worse on 10: SOL, DOGE, ADA, XRP, XLM, TRX, ZEC, DASH, XMR, LINK.
- Drawdown no worse by more than 5 pp — only on **9 of 23**; shorts in profit — on 13 of 23.
- The short wins on the coins that **collapsed** (FIL +342% on shorts, XTZ +225%, DOT +199%, AVAX +150%) and loses on strong coins
  (SOL, DOGE, ADA). The worst single short — ADA −66%, DASH −42%: at 1x that is close to the danger zone, at 2x — liquidation.

### Criteria (set in advance)
- Part 1: B's Sharpe higher on ≥ 4 of 6 — **0 of 6**; S&P — **no**; shorts in profit on ≥ 4 of 6 — **0 of 6**. **Outcome: the short on indices does not work.**
- Part 2: B's Sharpe higher on 13 of 23, need ≥ 16 — **no**.

## Conclusions
1. **On 99 years of stocks a trend short clearly loses:** on all 6 indices, in all S&P eras. Only 8–19% of shorts are profitable:
   the market grows on average, and stock bear markets are a series of sharp bounces. The shorts together lost 66–89% of the amount invested.
   The best the strategy does in a bear market is **stand in cash**, which is what the champion does.
2. **On coins it is half and half** (13 of 23), not 2/3: the short earns exactly on the coins that later collapsed — you do not know that in
   advance. This is the same lesson as with ETH and with mean reversion (#37): "it works where the asset itself fell".
3. **The ETH result from `long_short.md` is a feature of ETH in 2022–2026, not a rule.** A trend short does not go into the bot; the champion stays spot.
4. Of all the futures checks (short, leverage, long on a future) none improved the champion. The only thing futures give positively is
   funding arbitrage ("spot + short future", `funding.md`), and even that is only 2–5% a year in recent years.
