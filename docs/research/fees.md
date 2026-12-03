# Can high fees be avoided: other exchanges, futures, limit orders

**Date:** 2026-11-28  **Data:** BTC/USDT Binance 4h and 1h, MA150 filter on BTC
**Script:** `docs/research/fees.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study; the bot and backtest do not change. **Futures funding is not included.**

## The user's question
Fees hit short timeframes hard. Can this be avoided — other exchanges, futures?

## Results (test part 2024–2026; full period in parentheses)
Rates are approximate (check them on the exchange websites).

| Cost per trade | 4h 20/150 (champion), 68 trades | 1h 20/150 (4x faster), 214 trades | 1h 80/600 (same speed), 65 trades |
|---|---|---|---|
| spot, as in the backtest: 0.1% + 0.05% | +72% / Sharpe 0.84 (+1313%) | +19% / 0.37 (+879%) | +85% / 0.93 (+1527%) |
| spot, real BTC slippage: 0.1% + 0.01% | +74% / 0.86 | +27% / 0.46 | +87% / 0.95 |
| futures, market orders: ~0.055% + 0.01% | +77% / 0.88 | +36% / 0.57 | +90% / 0.97 |
| futures, limit orders: ~0.02% + 0 | +80% / 0.90 | +46% / 0.67 | +93% / 0.99 |
| no costs | +82% / 0.91 (+1632%) | +51% / 0.72 (+1760%) | +94% / 0.99 (+1877%) |
Buy & hold on the test part: +17% (4h) / +18% (1h), Sharpe 0.35–0.36.

## Conclusions
1. **On 4h (and on 1h with the same speed) fees hardly matter:** between "as in the backtest" and "no costs" it is +72% versus +82%. There are few trades (65–68 in 9 years). It is not worth complicating the bot for this.
2. **Fees matter a lot only for truly fast strategies** (1h 20/150: +19% → +51% with no costs). But we already know (`timeframe_speed.md`): if on 1h we take parameters of the same speed (80/600), the problem disappears by itself.
3. **Slippage in the backtest is probably overstated:** we assume 0.05%, the BTC spread on Bybit is ~0.0002% — for our amounts the real costs are lower. The backtest is slightly more pessimistic than reality — this is a safety margin.

## Ways to reduce fees
| Way | What it gives | Catch |
|---|---|---|
| **Futures** (perpetual) | fee ~2x lower (market orders), ~5x lower (limit orders) | **funding** every 8 hours: in a long during a bull market you pay — and a trend strategy is in a long exactly then. It can eat all the savings (rough estimate — around 10% per year over the time in position, needs computing from the funding history). Plus a change to decision #3 "spot only" and availability of futures for the account (depends on the region) |
| **Limit orders** | on futures the fee is several times lower, no slippage | the order may not fill or may fill "against you"; the bot becomes more complex |
| **Other exchanges** | Binance — a ~25% discount when paying the fee with BNB token; others have similar rates (~0.08–0.1%) | the difference is small; the Bybit/Binance question is open (#13) |
| **VIP tiers** | lower fees | require turnover of millions of dollars per month |

**Result:** for the 4h champion there is no point. For future fast strategies the main question is funding: without its history we cannot honestly say whether futures are cheaper than spot (the "funding" hypothesis is in the queue).

## Limitations
- Fee rates are approximate; funding and liquidation risk are not included; BTC only.
