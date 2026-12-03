# Champion + halving filter: does the calendar add anything to the MA filter

**Date:** 2026-11-28  **Data:** Binance 4h BTC/ETH from 2017-08 and 13 crypto validation coins; Bybit 4h BTC/ETH from 2022; filters on Binance daily BTC
**Script:** `docs/research/champion_halving.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; the bot and config do not change.

## The user's question
Can the bot be improved with a halving rule, understanding that there are few cycles? (A continuation of `halving_cycles.md` and `astro_combo.md`.)

## Protocol (written BEFORE the run)
**Variant H:** the champion's signal (`ema_cross` + `ma_regime`) **AND** the `halving_cycle` filter with the window from decision #19 (do not hold a position 18–30 months after the halving). We do not tune the window: it was already chosen "by eye" from the peaks of 2017 and 2021. This means that in those years H is a winner in advance. The bear windows in our data: 2018-01 → 2019-01, 2021-11 → 2022-11, 2025-10 → 2026-10.

**Checks (H versus the champion without halving):**
1. **Walk-forward** — the main check, as for the champion (decision #22): BTC and ETH 4h, grid `ema_cross_ma200` (36 variants), windows 1095/182 days and additionally 730/91 and 1460/365 (step 4b). The H filter is the same for all grid variants, parameters are chosen by training Sharpe already with it.
2. **The champion's fixed parameters** (BTC 20/150 + MA150, ETH 10/150 + MA200) on the full history and on the test part (the last 30%).
3. **Bybit data** 2022 → 2026, the same parameters.
4. **Validation coins** (step 2c): 13 crypto coins from `validation_symbols` with the `champion_btc_4h` parameters, full history. PAXG (gold) is excluded: gold has no reason to follow the BTC halving.

Additionally: how much time H actually changes the position (the champion is in the coin while the calendar says "bear") and in which periods.

**The criterion for "H is better"** (as for any new strategy, decision #21): all at once
- walk-forward: H's Sharpe is higher on BTC **and** on ETH in at least 2 of 3 window sets, and the drawdown is no worse by more than 5 pp;
- Bybit: H's Sharpe is higher on both coins;
- validation coins: H's Sharpe is higher on at least 9 of 13.

**Even if H passes, the champion does not change immediately:** the halving window was chosen on the same history, and rule #24 requires confirmation on future data. Then H is recorded as a candidate with a forecast for the next bear phase (~2029-10 → 2030-10).

## Results

**1. Walk-forward** (return / drawdown / Sharpe; check: without H the procedure gives the same Sharpe as `run_walkforward` — 1.18 and 1.06):

| Coin, windows | Champion | Champion + halving |
|---|---|---|
| BTC 1095/182 | +748% / −39% / 1.18 | +1007% / −39% / **1.31** |
| BTC 730/91 | +494% / −36% / 0.87 | +717% / −36% / **1.00** |
| BTC 1460/365 | +152% / −32% / 0.79 | +236% / −24% / **1.02** |
| ETH 1095/182 | +931% / −45% / 1.06 | +2277% / −43% / **1.38** |
| ETH 730/91 | +2056% / −42% / 1.16 | +2790% / −43% / **1.27** |
| ETH 1460/365 | +124% / −41% / 0.63 | +297% / −41% / **0.98** |

**2. Fixed parameters, Binance** (full history | test part 2024-02 → 2026-11):
- BTC: champion Sharpe 0.98 | **0.84**; + halving **1.12** | 0.77
- ETH: champion 1.06 | **0.86**; + halving **1.16** | 0.80

**3. Bybit 2022 → 2026:** BTC 1.01 → 1.04 (almost the same), **ETH 0.85 → 0.81 (worse)**.

**4. Validation coins:** H is better by Sharpe on 10 of 13 (worse on UNI, ZEC, DASH).

**Criteria:** walk-forward — yes, validation coins — yes, **Bybit — no**. **Result by the protocol: H is not better than the champion.**

## Where the gain comes from (analysis after the run)
What happened to the champion's money (fixed parameters) inside the bear windows — exactly these candles are closed by H:

| Window | BTC: champion | ETH: champion | Was the window chosen from this cycle? |
|---|---|---|---|
| 2018-01 → 2019-01 | **−26%** | 0% | yes |
| 2021-11 → 2022-11 | **−15%** | **−34%** | yes |
| 2025-10 → 2026-10 | **+8%** | **+8%** | no — the only honest check |

- **All of H's gain is from the two cycles on which the window was chosen.** The "18 months after the halving" window starts 3–24 days after the peaks of 2017-12-16 and 2021-11-08. H exits the market "by the calendar" right after the peak, while the champion's MA reacts to the fall a few weeks later. But we knew these dates when choosing the window — this is fitting, not prediction.
- **In the only honest cycle (2025–2026) H did harm:** by then the champion itself was in USDT almost all the time (in position 14–20% of the time) and earned +8% on rebounds inside the bear year. H took this money away. That is why on the test part and on Bybit (2022–2026) H is not better.
- **The validation coins are not independent here:** altcoins fell in the same 2018 and 2022 as BTC. So "10 of 13" is the same two fitted windows repeated on other coins.

## Conclusions
1. **We do not add the halving filter to the bot.** Formally it failed Bybit. In essence: the gain is all from the cycles on which the window was chosen, and in the honest cycle there is a small loss.
2. **The 18–30 month window itself worked in 2025** (the peak 14 days before the start of the window), but it gave the champion almost nothing: by that moment the MA had already taken it out of the market.
3. **Forecast for the future (recorded 2026-11-28):** the next bear phase by the calendar ≈ 2029-10 → 2030-10. If H then gives a gain on top of the champion again, it will be the first honest check in its favor.
