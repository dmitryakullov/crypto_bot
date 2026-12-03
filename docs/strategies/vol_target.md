# Position sizing by volatility (`vol_target`)

**Status:** `vol_target_hold` — **rejected**; the layer over the champion — **not accepted** (decision #36, 2026-11-27). The layer code is kept as a general tool.
**Code:** `bot/sizing/vol_target.py` (a "position size" layer, attached to any strategy via the `sizing` field in the config)
**Created:** 2026-11-27  **Updated:** 2026-11-27

## Idea and hypothesis
Hold in the coin not "all or nothing" but a share inversely proportional to current volatility:
less when the market shakes hard, more when it is calm (but no more than 100%, no leverage).

**Hypothesis (written before the tests):** big crypto falls almost always happen at high
volatility, and volatility is "sticky" (high today — most likely high tomorrow too).
If we reduce the position in advance when volatility is high, then:
1. the maximum drawdown becomes noticeably smaller (expected: 20–40% smaller than without the layer);
2. Sharpe becomes higher than that of the same strategy without the layer (expected: +0.1…+0.3);
3. the return will be lower than buy & hold, because on average less than 100% of capital is in the coin — this is **expected** and is not a failure by itself.

Hypothesis failure: Sharpe does not grow, or grows only on BTC/ETH but not on the validation coins; or the fees of frequent rebalancing eat the effect (stress test ×2 fees).

## Rules
- **Share in the coin** at candle i: `w = min(max_weight, target_vol / σ)`, where σ is the annual volatility from candle returns over the last `lookback_days` days (candles 0..i, no future).
- **Variant a) `vol_target_hold`** — always in the market (`always_in`), only the share changes. A strategy of a "different type": it does not guess the trend.
- **Variant b) an add-on over the champion** (`champion_btc_4h_vol`, `champion_eth_4h_vol`) — the champion decides "in the market or not", the layer — "how much". Final share = champion signal × w.
- **Rebalancing:** buy more or sell part only if the share has moved from the target by more than `rebalance_threshold` (otherwise fees). Entry from zero and full exit — always.
- Until σ is computed (warm-up of the first `lookback_days`) — out of position.
- The signal is computed on the closed candle, the trade happens at the next candle's open. Fee and slippage — on every top-up and sale.
- **Backtest only.** The live bot cannot do partial positions yet; the config forbids putting a strategy with `sizing` into `runtime.bots`.

## Parameters
| Parameter | Default value | Meaning | What was tried |
|---|---|---|---|
| `target_vol` | 0.40 | target annual volatility (40%) — roughly the BTC average of recent years; there is no generally accepted number for crypto | — |
| `lookback_days` | 30 | over how many days to compute volatility | — |
| `rebalance_threshold` | 0.10 | rebalancing threshold: 10 pp of share | — |
| `max_weight` | 1.0 | maximum share (no leverage, decision #3) | — |

## How to compare
- The main metrics are **Sharpe** and **drawdown**; a return lower than buy & hold is expected.
- Compare variant b) first of all with the champion without the layer (same coins, same parts).
- The "In pos." metric for this strategy is the **average share** of capital in the coin, not the share of time.
- A "trade" is from entry from zero to full exit; top-ups and partial sales inside it. Its result is "total received / total invested": money from a partial sale invested again is counted in "invested" repeatedly. So "Profit." (the share of profitable trades) here is not the same as for 0/1 strategies — do not rely on it.
- `vol_target_hold` almost never has a full exit, so "Trades" ≈ 0 — this is normal; look at "Total orders" in the output.
- Significance (step 3b): random strategies get **the same layer shares at the same moments**, only entries and exits are shuffled. Their average share in the coin may differ from the real one (the real one may fall more often in calm periods with a large share). For `vol_target_hold` comparison with random strategies is meaningless (one entry), look at the bootstrap.
- Entry from zero is made at any share > 0 (the threshold does not interfere). For `vol_target` this is not a problem: even at volatility 200% the share is 0.2.

## Results
Full numbers are in `results/backtests.csv`. Only the main points here: the **test part** of the data (from 2024-02-15), source binance, fees from the config. Run of 2026-11-27, textbook parameters (σ target 40%, 30 days, threshold 10%).

| Strategy | Coin (4h) | Return | B&H | Drawdown | B&H drawdown | Sharpe | B&H Sharpe | In pos. |
|---|---|---|---|---|---|---|---|---|
| vol_target_hold | BTC | +8.5% | +17.0% | -53.8% | -54.8% | 0.27 | 0.35 | 87% |
| vol_target_hold | ETH | -30.1% | -39.1% | -61.8% | -68.0% | -0.09 | 0.05 | 67% |
| champion_btc_4h_vol (layer) | BTC | +69.5% | +17.0% | -20.3% | -54.8% | 0.91 | 0.35 | 36% |
| champion_btc_4h (no layer) | BTC | +71.7% | +17.0% | -22.2% | -54.8% | 0.84 | 0.35 | 40% |
| champion_eth_4h_vol (layer) | ETH | +68.0% | -39.1% | -25.9% | -68.0% | 0.89 | 0.05 | 22% |
| champion_eth_4h (no layer) | ETH | +97.0% | -39.1% | -38.4% | -68.0% | 0.86 | 0.05 | 33% |

Whole history (for reference): hold BTC Sharpe 0.77 / drawdown -65.7% (B&H 0.76 / -83.9%); hold ETH 0.56 / -73.1% (B&H 0.64 / -94.1%); champion_btc 0.98 / -44.2% -> with the layer 1.18 / -30.6%; champion_eth 1.06 / -49.5% -> with the layer 1.11 / -28.5% (ETH return +2933% -> +904%). Timeframes 1h and 1d for hold give the same thing (BTC test Sharpe 0.32 / 0.36 versus B&H 0.36 / 0.38; ETH -0.05 / 0.03 versus 0.05 / 0.10).

**Check on Bybit** (4h, from 2022-01-01, test part from 2025-06-08): hold BTC Sharpe -0.78 (B&H -0.70), drawdown -53.8% (-54.8%); hold ETH -0.47 (-0.13), -61.8% (-68.0%). champion_btc_4h_vol Sharpe 0.12 / -20.3% (without the layer 0.11 / -20.5%); champion_eth_4h_vol 0.73 / -19.0% (without the layer 0.84 / -25.3%). From 2018-01-01 (binance): champion_btc_4h_vol 0.56 / -20.3% (without the layer 0.47 / -20.5%); champion_eth_4h_vol 0.64 / -20.6% (without the layer 0.68 / -27.7%); hold BTC 0.02 / -53.8% (B&H 0.10), hold ETH -0.31 (B&H -0.11).

**Stress (2b, 4h, test part):** fee x2, slippage x3, delay 1 candle and all together. hold BTC: Sharpe 0.27 in all variants (167 orders in 9 years, fees hardly matter); hold ETH -0.06...-0.09. champion_btc_4h_vol: Sharpe 0.84-0.94, drawdown up to -22.2% with everything together; champion_eth_4h_vol: 0.84-0.95, drawdown up to -30.5% with everything together. It did not fall apart. Rebalancing fees do not eat the effect (~165-190 orders in 9 years in the journal).

**Other coins (2c, 14 coins, 4h, test part):**
- vol_target_hold: Sharpe above B&H on 6 of 14 (BNB, TRX, ETC, ZEC, DASH, PAXG; LINK equal), drawdown smaller than B&H on 14 of 14 (median smaller by ~27%: from 0.5% for PAXG to 58% for ZEC). PAXG (no BTC filter): Sharpe 0.80 versus 0.78, drawdown -38.2% versus -38.4% (share 99%, the layer almost does not work: gold is calm anyway).
- champion_btc_4h_vol: Sharpe above B&H on 11 of 14 (worse on TRX, XMR, PAXG), drawdown smaller than B&H on 14 of 14. Against the same champion without the layer: Sharpe higher on 12 of 14 (worse UNI 0.43 versus 0.47, PAXG equal), drawdown smaller on 13 of 14 (PAXG equal). The price: the return is noticeably lower (ZEC +179% versus +1021%, XRP +141% versus +294%, TRX +35% versus -5% - better here).

**Random windows (3, 365 days, 200 pcs., 4h):** hold BTC: beat B&H in 45% of windows (all) / 54% (test), worst window -61% / -46% (B&H -78% / -47%); hold ETH 55% / 62%. champion_btc_4h_vol: 48% / 61%, worst -17% / -18% (B&H -78% / -47%), median drawdown -17% / -18%; champion_eth_4h_vol: 56% / 88%, worst -20% / -16% (B&H -86% / -59%).

**Significance (3b, 1000 bootstraps):** hold BTC Sharpe test 0.27 [-0.80...1.42], all 0.77 [0.11...1.41]; excess over B&H -3% [-12...+3] / -6% [-33...+11] (zero inside); hold ETH Sharpe test -0.09 [-1.20...1.11], all 0.56 [-0.11...1.20]. champion_btc_4h_vol: test 0.91 [-0.17...1.87], all 1.18 [0.53...1.78], "better than random" 92% / 100%; champion_eth_4h_vol: test 0.89 [-0.39...1.93], all 1.11 [0.49...1.70], "better than random" 94% / 100%. The annual excess over B&H includes zero everywhere.

**Walk-forward (4h, Sharpe/drawdown/return; tuning with the layer versus tuning without the layer versus B&H):**
| Windows | Coin | with the layer (`ema_cross_ma200_vol`) | without the layer (`ema_cross_ma200`) | B&H |
|---|---|---|---|---|
| 3 y / 0.5 y | BTC | 1.16 / -27.7% / +362% | 1.18 / -39.3% / +748% | 0.77 / -77.0% / +430% |
| 3 y / 0.5 y | ETH | 1.12 / -30.3% / +390% | 1.06 / -44.5% / +931% | 0.71 / -81.1% / +344% |
| 2 y / 3 mo | BTC | 0.89 / -27.3% / +298% | 0.87 / -35.9% / +494% | 0.75 / -77.0% / +599% |
| 2 y / 3 mo | ETH | 1.14 / -31.5% / +594% | 1.16 / -41.5% / +2056% | 0.81 / -81.1% / +958% |
| 4 y / 1 y | BTC | 0.83 / -32.5% / +133% | 0.79 / -32.2% / +152% | 0.40 / -77.0% / +43% |
| 4 y / 1 y | ETH | 0.64 / -33.1% / +88% | 0.63 / -41.2% / +124% | 0.20 / -81.1% / -37% |

Parameter tuning with the layer picks a plateau (slow=150 on ETH, fast 10-30/slow 100-150 on BTC), as without the layer.

**Sensitivity (not tuning!, 4h hold, test part, Sharpe / drawdown):**
| target_vol \ lookback | 14 | 30 | 60 |
|---|---|---|---|
| BTC 0.3 | 0.21 / -46.0% | 0.20 / -50.9% | 0.22 / -48.4% |
| BTC 0.4 | 0.23 / -52.5% | 0.27 / -53.8% | 0.27 / -53.1% |
| BTC 0.6 | 0.34 / -54.2% | 0.36 / -54.8% | 0.35 / -54.7% |
| ETH 0.3 | -0.03 / -48.0% | -0.07 / -51.2% | 0.06 / -44.3% |
| ETH 0.4 | -0.04 / -58.0% | -0.09 / -61.8% | -0.05 / -55.4% |
| ETH 0.6 | -0.01 / -65.1% | 0.06 / -66.3% | 0.06 / -66.5% |
The picture is smooth, there is no sharp peak: lookback changes almost nothing, target_vol works as a "knob" between "less risk, lower Sharpe/return" and "almost B&H". Sharpe is never noticeably above B&H in any cell.

## Conclusions
The hypothesis (written before the tests), point by point. Test part, 4h:
1. **Drawdown 20-40% smaller.** For `vol_target_hold`: **no** on the test part (BTC -53.8% versus -54.8%: by 2%; ETH -61.8% versus -68.0%: by 9%); on the whole history yes (-65.7% versus -83.9% and -73.1% versus -94.1%: by 22%), on 14 coins the drawdown is smaller on 14 of 14 (median ~27%). Reason: in 2024-2026 BTC fell at low volatility (a slow slide), the layer did not manage to lower the share (on average 87% in the coin). For the champion with the layer: **partly** - BTC by 9% (-20.3% versus -22.2%), ETH by 33% (-25.9% versus -38.4%); on the whole history by 31% and 42%, on 14 coins on 13 of 14.
2. **Sharpe higher by 0.1-0.3.** `vol_target_hold` against B&H: **no** (BTC 0.27 versus 0.35, ETH -0.09 versus 0.05; on 14 coins Sharpe is higher on 6 of 14, PAXG 0.80 versus 0.78). The champion with the layer against the champion without the layer: **partly** - on the test part BTC +0.07, ETH +0.03 (less than expected), on the whole history +0.20 and +0.05, on 14 coins higher for 12 of 14; on Bybit from 2022 BTC +0.01, ETH -0.11.
3. **Return lower than B&H.** For `vol_target_hold`: **confirmed** (BTC +8.5% versus +17.0%, ETH -30% versus -39% - here the loss is smaller due to the smaller share). For the champion with the layer the return is lower than without the layer (BTC +69.5% versus +71.7%, ETH +68% versus +97%; on the whole history ETH +904% versus +2933%).

**Failure criteria:**
- "Sharpe does not grow, or grows only on BTC/ETH but not on the validation coins": for `vol_target_hold` **failure** (Sharpe does not grow on BTC/ETH, on the coins 6 of 14, i.e. less than half). For the layer over the champion **not a failure** - on the contrary, on the validation coins the effect is better than on BTC/ETH (Sharpe higher on 12 of 14, drawdown smaller on 13 of 14).
- "Fees eat the effect (x2)": **no**, they do not (hold: Sharpe 0.27 unchanged; champion with the layer: 0.86 / 0.84 versus 0.91 / 0.89).

**Result:** volatility alone without a trend signal (`vol_target_hold`) is a weak idea: not better than B&H by Sharpe, the drawdown is smaller only on the long history. The layer over the champion gives a consistently smaller drawdown (on all 14 coins and on BTC/ETH over the whole history), a small Sharpe gain, but noticeably cuts the return (on average 22-36% in the coin versus 33-40%). On the test part itself the gain on BTC is small. Walk-forward: with the layer the drawdown is -27...-33% versus -32...-44% without the layer, Sharpe is almost the same (+/-0.05), the return is lower (BTC +362% versus +748% on the main windows). The layer is more a "risk switch" (less risk, less profit) than a way to get more Sharpe.

**Decision (#36):** the layer mostly works as "hold less money in the coin": for ETH the average share is 33% → 22% (1.5 times lower), the drawdown −38% → −26% (about as much), Sharpe is almost the same. The same effect is easier to get with a smaller position size (`max_position_pct`), which the bot can already do, without partial positions in `runner`. So we do not accept the layer over the champion; we reject `vol_target_hold`.

## What to try next
- A different target_vol for the champion (0.5-0.8): the average share of the champion with the layer is 22-36% - the layer perhaps cuts the return too much (this is already tuning: count it as a separate attempt, check with walk-forward).
- The layer over the champion makes sense as a "risk knob" (choose the desired drawdown), not as a way to raise Sharpe; decide together with the user whether it is needed.
- To let the layer into the bot, support for partial positions in runner is needed (not there now).
- Estimating volatility differently (EWMA, ATR) or the rebalancing threshold — only if there is a substantive reason.
- Confirmation in paper trading is needed by rule #24 before any changes to the champion.
## Change history
- 2026-11-27: created, hypothesis written before the tests.
- 2026-11-27: steps 1-4b and sensitivity run (strategy-researcher), results and conclusions filled in.
- 2026-11-27: decision #36 — `vol_target_hold` rejected, the layer over the champion not accepted.
