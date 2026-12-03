# How we test a strategy: from idea to money

A short checklist: what we do and in what order. Every step is a filter: if the strategy fails, we do not go further.
Details and reasons for every rule are in `docs/decisions.md` (decision numbers are given in parentheses).

```
Idea → Backtest on the full history → Robustness (other start, Bybit, stress, other coins)
     → Random windows → Significance (bootstrap, random strategies) → Walk-forward
     → Comparison with the champion → Demo/paper confirmation → Real money
```

All commands are run in the project folder: `.\.venv\Scripts\python.exe -m bot ...`

---

## Step 0. Idea and passport
- Write the **hypothesis**: why the strategy should make money (which market feature it exploits).
- Create two files: code `bot/strategy/<name>.py` and passport `docs/strategies/<name>.md` (from the template `_template.md`).
- Start with **"textbook" parameters**, no tuning.
- Add the strategy to `configs/default.json`.
- The code passes tests (`test-writer`) and review (`code-reviewer`). The main point is **no look-ahead**: the signal is computed on the closed candle, the trade happens at the next candle's open.

## Step 1. Backtest on the full history (#16, #17, #18)
```powershell
.\.venv\Scripts\python.exe -m bot backtest --strategy <name>
```
- **Binance data from 2017-08-17**, **all coins (BTC, ETH) × all timeframes (1h, 4h, 1d)** at once.
- The history is split by time: **70% train part** (2017 → 2024-02) and **30% test part** (2024-02 → now). Candles are never shuffled.
- In the backtest the position is 100% of capital; fee 0.1% and slippage 0.05% on entry and exit.
- Every result is compared with **buy & hold**, and we look at the **per-year** breakdown.
- **We decide on the test part**, not on the whole period: huge whole-history numbers are usually earned on the train part.
- **Screening:** if on the test part the strategy is worse than buy & hold almost everywhere, stop.

## Step 2. Robustness to details
```powershell
.\.venv\Scripts\python.exe -m bot backtest --strategy <name> --start 2018-01-01
.\.venv\Scripts\python.exe -m bot backtest --strategy <name> --source bybit --start 2022-01-01
```
- **Another start date:** does the result not rest only on the 2017 rally?
- **Another exchange:** does it work on Bybit data, where we trade? (Candle wicks on exchanges sometimes differ a lot, which matters for stop-losses.)
- The strategy must work **on both coins and on several timeframes**. A good result in a single cell of the table is more likely luck.

## Step 2b. Execution stress tests (#24)
```powershell
.\.venv\Scripts\python.exe -m bot backtest --strategy <name> --fee-mult 2
.\.venv\Scripts\python.exe -m bot backtest --strategy <name> --slippage-mult 3
.\.venv\Scripts\python.exe -m bot backtest --strategy <name> --delay 1
.\.venv\Scripts\python.exe -m bot backtest --strategy <name> --fee-mult 2 --slippage-mult 3 --delay 1
```
- Fee ×2, slippage ×3, execution one candle later: reality is sometimes worse than the backtest.
- The strategy may weaken, but it **must not fall apart**. If double fees wipe out the profit, the strategy trades too often.
- In the journal and the summary such runs are marked `STRESS(...)`.

## Step 2c. Other coins — for validation only (#24)
```powershell
.\.venv\Scripts\python.exe -m bot download --validation          # once, then to update
.\.venv\Scripts\python.exe -m bot backtest --strategy <name> --validation --timeframe 4h --no-plot
```
- `--no-plot` skips the `equity.png` pictures (many coins: several times faster); the journal, the summary and the trade files are written as usual.
- 24 coins: BNB, XRP, LTC, ADA, TRX, XLM, ETC, SOL, LINK, UNI, XMR, ZEC, DASH (#31), PAXG — a gold token (#32), DOGE (experiment, #45), AVAX, DOT, ATOM, NEAR, ALGO, FIL, EOS, NEO, XTZ (#45), all from Binance. We **do not trade** them, only validate. XMR has data only up to 2024-02 (Binance delisted it), EOS up to 2025-05 (renaming), so their test part covers different years. Most of the new ones start in 2019–2020.
- A summary of "where the strategy is consistently worse than buy & hold" is in `docs/research/coin_scoreboard.md` (script alongside).
- The list contains coins that have fallen far behind since 2018 (LTC, XLM, ETC, ADA, DASH) — against survivorship bias.
- PAXG: the `ma_regime` filter looks at BTC by default, which is an unfair check for gold. For the idea "does it work outside crypto" use the variant with `reference_symbol: PAXG/USDT` or no filter.
- It is good if the strategy beats buy & hold (or at least reduces drawdown) on **most** coins. If only on BTC and ETH, that is a warning sign.

## Step 3. Random windows (#18)
```powershell
.\.venv\Scripts\python.exe -m bot windows --strategy <name> --timeframe 4h
.\.venv\Scripts\python.exe -m bot windows --strategy <name> --timeframe 4h --part test
```
- **200 random continuous 1-year segments**, over the whole history and separately over the test part only.
- Answers the question: **how much does the result depend on a lucky start date?**
- We look at: in what share of windows the strategy beat buy & hold, how many windows are positive, the worst window, the median drawdown.
- Windows overlap, so this is an estimate of robustness, not an exact probability.

## Step 3b. Significance: is it not luck? (#24)
```powershell
.\.venv\Scripts\python.exe -m bot significance --strategy <name> --timeframe 4h --part test --count 1000
.\.venv\Scripts\python.exe -m bot significance --strategy <name> --timeframe 4h --part all --count 1000
```
- **Bootstrap:** the history is rebuilt 1000 times from random 30-day pieces → instead of one Sharpe we get a **range** [5%…95%]. If the lower bound is below zero, there is no certainty that the strategy earns anything at all.
- **"Annual excess over B&H":** the range of the difference from buy & hold. If it includes zero, outperformance in return is **not proven**.
- **"Better than random":** the share of random strategies (same number of entries and time in position, but random moments) whose Sharpe is lower. 95%+ means the entry moments are clearly not random. Fewer than 8 entries means the result is rough (⚠).
- `P(>B&H)` is a measure of spread, **not** the probability that "the strategy is better".

## Step 4. Walk-forward — if the strategy has parameters to tune (#18, #21)
```powershell
.\.venv\Scripts\python.exe -m bot walkforward --strategy <name>
```
- Requires a parameter grid `grid` on the strategy in the config.
- Every **half year** we pick the best parameters on the **previous 3 years**, trade with them for the **next half year**, then shift. 12 steps since 2020.
- **The most honest check on history:** every half-year segment is evaluated on data the tuning has not seen.
- **We compare with buy & hold.** Comparison with "textbook" parameters is unfair: they were chosen by people who had already seen the history.
- A good sign is a **plateau**: neighbouring parameter combinations give a similar result. A bad one is a single sharp peak.
- **4b. Other windows (#24):** the choice "3 years / half year" is also our choice. We repeat with other lengths — the conclusion must not change:
```powershell
.\.venv\Scripts\python.exe -m bot walkforward --strategy <name> --train-days 730 --test-days 91
.\.venv\Scripts\python.exe -m bot walkforward --strategy <name> --train-days 1460 --test-days 365
```
- The stress flags `--fee-mult`, `--slippage-mult` and `--validation` work in walkforward; `--delay` does not (it is checked in backtest).

## Step 5a. Link with the champion: is it useful in a blend? (#39) — mandatory
```powershell
.\.venv\Scripts\python.exe -m bot combo --strategy <name> --symbol BTC/USDT --timeframe 4h
.\.venv\Scripts\python.exe -m bot combo --strategy <rotation> --timeframe 1d
```
- Compares the strategy's **daily returns** with the champion bot (`runtime.bots`, bot `champion`: both pairs equally) and computes a **50/50 blend**. Full period and test part. Journal `results/combos.csv`.
- **Why:** a strategy that loses to buy & hold but **earns on its own** and **errs at different moments** can improve the champion in a blend. A strategy with no edge (Sharpe ≤ 0) cannot, even with zero correlation ("zero plus zero").
- **Blend candidate** (the command prints "YES/no"): Sharpe > 0 and correlation with the champion < 0.3 on the full period **and** the blend is better than the champion alone by Sharpe both on the full period and on the test part.
- Do it for **every** strategy, even if it failed the step-1 screening: the meaning in a blend is a separate question.
- Remember: the champion's parameters were tuned on 2023–2026, so its test part is not honest; the blend is an approximation (daily 50/50 rebalancing).

## Step 5. Comparison with the champion and decision (#21)
- We compare with the current champion on all checks: test part, windows, drawdown, Bybit data, walk-forward.
- A new strategy replaces the champion or is added to it **only if it is better on several checks at once**.
- **Rule #24:** final only after confirmation in paper or demo trading (several weeks). The 2024–2026 test part has already been "looked at" by our decisions; truly new data is only the future.
- The goal is not one "best" strategy but **several strategies that err at different moments**.
- The decision goes into `docs/decisions.md`, the conclusions and numbers into the strategy passport.

## Step 6. Demo trading (#22, #23)
```powershell
.\.venv\Scripts\python.exe -m bot run --mode demo          # bot in a loop (started by the user)
.\.venv\Scripts\python.exe -m bot status --mode demo       # capital, signals, latest trades
```
- Bybit Demo Trading, virtual **1000 USDT** (500 each for BTC and ETH).
- This is a check on the **future**, which cannot be overfitted.
- After several weeks and months we compare with the backtest: trade frequency, share of winners, drawdowns.
- A new strategy is run on demo as a **separate bot** with its own capital (decision #25): add an entry to `runtime.bots` in the config. Every bot has its own ledger and journals; they do not interfere with each other even on the same coin.

## Step 7. Real money (later)
- **First, the whole checklist `docs/live_checklist.md`** (security audit, protective checks, live broker, server, key), decision #27.
- Only after a long demo.
- On a server, not on the home computer.
- A small amount, an API key without withdrawal permission and bound to an IP.
- Started only by the user (#7).

---

## Where things are recorded
| What | Where |
|---|---|
| All backtests | `results/backtests.csv`, summary — `results/summary.md` (`python -m bot report`) |
| Random windows | `results/windows.csv` |
| Walk-forward | `results/walkforward.csv` |
| Significance (bootstrap, random strategies) | `results/significance.csv` |
| Run details (trades, charts) | `reports/runs/` (not in git) |
| Demo trading | `logs/demo/trades.csv`, `equity.csv`, `events.log` (not in git) |
| Strategy conclusions | `docs/strategies/<name>.md` |
| Decisions | `docs/decisions.md` |

**We record all runs, including failed ones.** If you try 50 variants, one will almost certainly look "good" by chance; the full journal shows how many attempts there were.

## How to read the results: what to look at
| Metric | Meaning | Good if |
|---|---|---|
| Return | how much was earned over the period | higher than buy & hold on the test part |
| Maximum drawdown | the biggest fall from a peak | noticeably smaller than buy & hold |
| Sharpe | return adjusted for "shakiness" | higher than buy & hold |
| Trades | how many times we traded | not too few (otherwise luck) and not too many (fees eat it) |
| Profitable | share of trades in profit | for trend strategies 30–45% is normal: small losses, large wins |

## Where we are now (2026-11-27)
- **Champion:** `ema_cross` + MA filter on 4h (`champion_btc_4h`, `champion_eth_4h`) — passed steps 1–5, including the strengthened checks (2b, 2c, 3b, 4b). Result: reliably **cuts drawdowns roughly in half**, entry moments are better than 99% of random ones, but **outperformance in return over buy & hold is not proven** (details in `docs/strategies/regime_filters.md`).
- **Step 6:** the demo bot traded on Bybit Demo from 2026-11-27, now paused (#29); later it will be launched on a server.
- **Checked:** volatility position sizing (`vol_target`, #35–36) — "always in the market" rejected, the layer over the champion not accepted (smaller drawdown, almost the same Sharpe); mean reversion (`bb_reversion`, #37) — rejected at the step-1 screening ("falling knife", no effect even without fees).
- **Checked:** BTC↔ETH rotation (`rotation`, #38, #40) — the 90-day window failed the screening, loses to the champion; the 30-day window is an idea only via walk-forward.
- **Result:** none of the three strategies of a different type is better than the champion or improves it in a blend (step 5a, #39). **Next (#40):** the demo bot goes to a server — a check on the future.
- **The screening rule works:** if a strategy fails step 1, we do not run the full check, only diagnostics (fee ×0 and ×2, validation coins, trade breakdown) to understand the cause.
- **For the `sizing` layer:** "Profit." and "Trades" are not comparable with 0/1 strategies, "In pos." is the average share in the coin; look at Sharpe, drawdown and "Total orders".
