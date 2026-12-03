# Transferring champion parameters between coins: fit on one coin, test on BTC/ETH

**Date:** 2026-11-27  **Data:** Binance 4h, BTC, ETH and 14 validation coins (`validation_symbols`), full history of each coin
**Script:** `docs/research/param_transfer.py` (run from the project root; the backtest journal is not written)
**Status:** one-off study of the champion's robustness; does not change the strategy or its parameters.

## The user's question
Take the champion strategy, "train" it on another coin (for example Solana) and test it on BTC and ETH, which the fit never saw.

## Method
- Champion strategy: `ema_cross` + `ma_regime` filter (daily BTC above its moving average), grid `ema_cross_ma200`: fast {10, 20, 30} × slow {50, 100, 150} × MA {100, 150, 200, 250} = 36 variants.
- For each coin X we pick the variant with the best Sharpe over **the whole history of X** (4h), then run it on BTC and ETH.
- Comparison on BTC/ETH: buy & hold; champion parameters (decision #22: BTC 20/150 + MA150, ETH 10/150 + MA200); **median of all 36 variants** — a "blind pick".

## Results

### Solana → BTC and ETH
On SOL the best variant is **30/50 + MA100**.

| | Sharpe, full period | Rank out of 36 | Drawdown | Sharpe, test part |
|---|---|---|---|---|
| on BTC | 1.03 | 9 | −49% | 0.59 |
| on ETH | 0.86 | 20 | −64% | 0.14 |
| buy & hold BTC / ETH | 0.76 / 0.64 | — | −84% / −94% | 0.35 / 0.05 |
| champion BTC / ETH | 0.98 / 1.06 | — | −44% / −50% | 0.84 / 0.86 |

### All 15 "foreign" coins
| | Fit on a foreign coin (median) | Blind (median of 36) | Champion |
|---|---|---|---|
| BTC, full period | **1.01** (better than "blind" in 80% of cases) | 0.96 [0.71 … 1.12] | 0.98 |
| ETH, full period | **1.01** (better in 67%) | 0.88 [0.60 … 1.16] | 1.06 |
| BTC, test part | 0.65 | 0.61 | 0.84 |
| ETH, test part | 0.56 | 0.58 | 0.86 |

The most common choice among coins is **30/150 + MA100** (5 of 16): on BTC it gives the best full-history Sharpe (1.12), but a drawdown of −65% against −44% for the champion. The worst transfers are from XRP and PAXG (ranks 35–36 of 36 on ETH).

## Conclusions
1. **The idea itself is robust.** On BTC all 36 variants give a full-history Sharpe of 0.71–1.12 — almost any of them is no worse than buy & hold (0.76). The result rests on the idea "follow the trend + do not hold the coin in a bear market", not on luckily fitted numbers. A strong argument against the champion being overfitted.
2. **Training on a foreign coin transfers moderately:** over the full history it is slightly better than a blind pick, but **not better than the champion**; on the 2024–2026 test part it is about the same as blind.
3. **The champion protects against drops better** than the variants with the "best full-history Sharpe" (MA100 gives a larger drawdown): it was chosen on the last 3 years (procedure #22).
4. **There is no need to change the champion's parameters.** But the study supports the idea of #31: at the next champion recalculation (~2027-05-28), consider **a joint fit across several coins** — such parameters should be more robust. This is a change of procedure, to be decided separately.

## Limitations
- The coins are strongly tied to BTC, and everyone's filter looks at BTC — the "foreign" data are not fully independent.
- The fit over the whole history of coin X covers the same years on which we test BTC/ETH: the check is separated by coin, but **not by time**.
- The coins have different history lengths (SOL from 2020-08, ZEC/DASH from 2019-03, XMR until 2024-02).
- Choosing by full-history Sharpe is one possible criterion; the champion was chosen on the last 1095 days.
