# Rebound after a crash (liquidation cascade): are there moments when "we know more than usual"

**Date:** 2026-11-29  **Script:** `docs/research/crash_rebound.py` (the backtest journal is not written)
**Status:** the procedure and criteria were written **before** the calculation. A study on history (#51): leverage is allowed, the bot does not change.

## Idea (the user)
After a sharp crash the leveraged crowd is knocked out (liquidation cascade), there is no one left to sell — the price rebounds.
If such moments really give a higher chance of growth, one can enter rarely, but with leverage.

## The "crash" event (nothing is tuned)
- A Binance daily candle (spot, UTC), close-to-close return `r`.
- **Crash:** `r` ≤ −3 × σ, where σ is the standard deviation of daily returns over the **previous 60 days** (excluding today).
  The threshold is relative — equally fair for calm BTC and wild altcoins.
- Events closer than 7 days to the previous one are one episode (we take the first day).
- **"With funding" variant:** a crash **and** the coin's funding sum for that day < 0 (panic, shorts pay). Only where there is funding
  history (from 2019–2020); this is the "liquidation cascade" in the narrow sense.

## What we measure
- Return from the **open of the next day** (the signal is known after the close) to the close N days later, N = 3, 7, 14, 30.
- **Base** — the same from every day of the coin's history (the mean return over N days "on any day").
- For each N: number of events, mean and median return, share of positive — for events and for the base.
- **Trade** (one chosen in advance): buy at the open of the next day, exit after **7 days**. Spot 1x (fee 0.1% + 0.05% on entry
  and exit) and **3x** futures (0.055% + 0.05%, funding from the real history, liquidation on a fall below ≈ −33% by the day's low; before the funding
  history — 0.01% per 8 h). Sum, share of profitable, worst trade, liquidations. Trades do not overlap (episodes ≥ 7 days apart).

## Coins
BTC and ETH (the main ones), 24 validation coins (additional). The whole Binance 1d history of each coin.

## Criteria (set in advance)
The rebound is an **effect** only if all at once:
1. On **BTC and ETH**: the mean return over 7 days after a crash is above the base by at least **+2 pp**, and the share of positive is higher than the base's;
2. On validation coins: the mean return over 7 days after a crash is above the base on **≥ 2/3** of coins;
3. Episodes on BTC and ETH — at least **15** each (otherwise — "not enough data").
The "with funding" variant and 3x trades are observation, without criteria. We do not change the thresholds after the result.

## Expectation (written before the calculation)
Most likely a **weak effect or none**: after some crashes the price rebounds (March 2020), after others it falls further (LUNA and FTX in 2022,
the year 2018). The mean rebound, if there is one, is probably eaten by the spread — and with 3x leverage one or two liquidations wipe out the rest.

## Results (2026-11-29, after the commit of the procedure)
Mean / median / share positive; from the open of the next day to the close N days later.

| | 3 days | 7 days | 14 days | 30 days |
|---|---|---|---|---|
| **BTC after a crash** (25 episodes) | −1.0% / −1.6% / 40% | **−4.0% / −2.4% / 36%** | −4.5% / −3.2% / 32% | +0.1% / −4.1% / 38% |
| BTC base (any day) | +0.4% / +0.2% / 53% | +0.9% / +0.4% / 52% | +1.9% / +0.7% / 53% | +4.4% / +1.5% / 54% |
| **ETH after a crash** (24 episodes) | −2.2% / −5.0% / 38% | **−4.0% / −4.1% / 29%** | −2.7% / −4.9% / 38% | −1.9% / −6.9% / 27% |
| ETH base | +0.4% / +0.2% / 52% | +1.1% / +0.2% / 51% | +2.3% / +0.2% / 51% | +5.4% / +1.0% / 52% |

- **"With negative funding" variant:** BTC — only **2** episodes (both positive), ETH — 7 (over 7 days +1.2%, 57% positive, over 30 days −4.3%).
  Too few to claim anything.
- **The trade "buy after a crash for 7 days":** BTC spot — 25 trades, profitable 36%, **together −72%**; ETH — 24 trades, 25%, −73%.
  With 3x leverage — **the account is wiped out** on both (BTC 2 liquidations, ETH 1).
- **Validation coins (24):** after a crash better than the base on 11 of 24. All together — 396 episodes, over 7 days +0.3% (median +0.3%, 52% positive) —
  exactly like an ordinary day. With 3x the account was wiped out on 21 coins of 24.

### Criteria (set in advance)
1. BTC and ETH: above the base by +2 pp and a higher share of positive — **no** (both **below** the base by 5 pp).
2. Validation coins ≥ 2/3 — **no** (11 of 24).
3. Episodes ≥ 15 — yes (25 and 24).
**Result: no effect.**

## Conclusions
1. **On BTC and ETH after a crash the price more often falls further than rebounds:** after 7 days −4% on average, positive in only 29–36% of cases
   (on an ordinary day — 51–53%). This is rather a **continuation of the move** (momentum), not a rebound. Examples: 2020-03-08 → another −33% (the COVID crash
   of March 12 was still ahead), 2021-05-12 → −26%, 2018-11-14 → −21%. Rebounds happen (2021-01-21 +8%, ETH 2021-05-19 +18%), but less often.
2. **"We know more than usual" after a crash is untrue:** on 24 coins after a crash it is exactly the same as on any day.
3. **Leverage on such entries destroys the account:** with 3x — 1–4 liquidations per coin, the result is −100% almost everywhere. A crash continues more often than it seems,
   and that is exactly when leverage gets knocked out.
4. This is consistent with the champion: after a crash the MA filter has usually already moved it into USDT — and rightly so.
5. The narrow "liquidation cascade" variant (crash + negative funding) happened on BTC only 2 times — it cannot be tested; it can be recorded as
   a forecast and watched on future events.
