# Decision log

This is where decisions made in discussions with the user are recorded: what was decided, why, and what was rejected.
New decisions are added at the end with the next number. Old ones are not deleted: if a decision
changed, a new one is added with the note "replaces #N", and the old one gets "replaced by #M".

Format: **#. Title** (date) — decision. *Why:* ... *Rejected:* ...

---

**1. Domain: cryptocurrencies, not stocks or betting** (2026-11-27)
We build a bot for a crypto exchange, as an experiment and a way to learn vibe coding.
*Why:* the user already has accounts on crypto exchanges. A stock broker (IBKR) needs documents that are hard for the user to provide.
*Rejected:* sports betting (in the user's country foreign bookmakers and Betfair are blocked, local ones have no API), Polymarket (blocked in the user's country), stocks via IBKR (postponed, we can come back later).

**2. Trading exchange: Bybit.com** (2026-11-27)
Trade on the global Bybit.com; the user already has an account there.
*Why:* the account already exists and is verified. Bybit.com restricts services in some regions; the user knows this, and the decision to work with it is theirs.
*Rejected:* Bybit EU (a new account is needed). Binance as a trading exchange — an open question (see #13).

**3. Spot only, no leverage** (2026-11-27)
No futures, margin, leverage or withdrawal of funds in the code.
*Why:* a learning project, leverage can quickly wipe the account because of a single code error.

**4. Coins: BTC/USDT and ETH/USDT** (2026-11-27)
BTC is the main one, ETH is a check that the strategy is not fitted to one coin. Quoted in USDT.
*Why:* the highest liquidity, long history, less manipulation.
*Rejected:* small coins and memecoins (pumps, delistings, misleading backtests). SOL and XRP — maybe later as an experiment.

**5. Language and stack: Python 3.12, ccxt, pandas, pytest** (2026-11-27)
Environment `.venv`, versions pinned in `requirements.txt`.
*Why:* ccxt gives a single interface to Bybit, Binance and others. Python is the standard for data analysis and backtests.

**6. Settings in JSON, secrets in .env** (2026-11-27)
All settings are in `configs/*.json` (in git), field descriptions are in `CLAUDE.md`. Keys and tokens are stored only in `.env` (not in git).
*Why:* you can make copies of the config for experiments and not fear leaking keys.

**7. Real trading is started only by the user** (2026-11-27)
Claude never runs `live` mode. `live` requires both `LIVE_TRADING=yes` in `.env` and the `--live` flag.
*Why:* safety of real money.

**8. Tests are mandatory: Definition of Done and Stop hook** (2026-11-27)
A task is not done without tests and a green `pytest`. The hook `.claude/hooks/run_tests.py` runs pytest at the end of every Claude reply and blocks if tests fail.
*Why:* code for money must be tested, and the hook does not let us forget about tests.

**9. Subagents test-writer and code-reviewer on Sonnet** (2026-11-27)
`test-writer` writes independent tests only in `tests/`. `code-reviewer` only reads and does a review before commit. Order at the end of a stage: code, tests, pytest, review, fixes, commit.
*Why:* an independent view catches more errors, Sonnet is cheaper than the main model.
*Rejected:* Haiku (writes shallow tests for financial logic).

**10. No third-party Claude config bundles** (2026-11-27)
We do not install ready-made bundles such as everything-claude-code.
*Why:* extra context, rules that may conflict with ours, and foreign hooks next to API keys. If something is needed, we take it one piece at a time and read it first.

**11. Timeframes: 1h, 4h, 1d** (2026-11-27)
*Why:* trends are visible on them, and fees do not eat the profit.
*Rejected:* 15m, 5m and 1m (a lot of noise, fees eat simple strategies). 1m may be needed later only for exact simulation of stop-losses.

**12. Data structure: data/<exchange>/<timeframe>/<coin>.csv** (2026-11-27)
For example `data/binance/4h/BTC-USDT.csv`. A folder per timeframe, a file per coin.
*Why:* later other data (funding, etc.) may be added to the coins, and they must not be mixed with candles.

**13. History for backtests — Binance from 2017-08-17, checking — on Bybit** (2026-11-27)
`history.sources = [binance, bybit]`, `backtest.data_source = binance`. The series of the two exchanges are not stitched together.
*Why:* Bybit has spot only from 2021-07. Binance has 2017–2021 (the 2017 rally, the 2018 crash, COVID 2020). Since 2022 close prices differ by 0.01% on average, correlation 0.999+.
*Rejected:* TradingView (not a data source, no official API, scraping is forbidden by the rules). Data before 2017 (Bitstamp etc.) postponed: can be added later as a stress test on daily candles.
*Open:* maybe later trade on Binance instead of Bybit — to be decided after demo trading.

**14. Decisions are recorded in this log** (2026-11-27)
Every decision from a discussion is immediately recorded here. Working rules are updated in `CLAUDE.md`, parameters — in `configs/`.
*Why:* so that nothing is lost or broken in a new chat.

**15. Bookkeeping of strategies and results: several files by purpose** (2026-11-27)
- Code: `bot/strategy/<name>.py`, a file per strategy.
- Strategy passport: `docs/strategies/<name>.md` (idea, rules, parameters, status, conclusions). Maintained by hand, template in `docs/strategies/_template.md`.
- Journal of all runs: `results/backtests.csv`, one row per backtest. Written automatically, kept in git. **All** runs are recorded, including failed ones. Train and test parts separately, with the git commit and exact parameters.
- Summary "strategy × coin × timeframe": `results/summary.md`, built by `python -m bot report`.
- Run details (trades, chart, parameters): `reports/runs/<date>_<strategy>_<coin>_<tf>/`, not in git (can be recreated from parameters and commit).
- A combination of strategies is a separate strategy with its own code and passport. One strategy on several coins — a run with a coin like `BTC+ETH`. Experiment sets — `configs/experiments/*.json`.
*Why:* code, description and numbers change differently. A full journal protects against self-deception (of many attempts one is always accidentally good). In a new chat it is enough to read `summary.md` and the needed passport.
*Rejected:* one common file (quickly turns into a mess, expensive to read in full).
*Implementation:* together with the backtester at stage 3.

**16. In the backtest the position is 100% of capital** (2026-11-27)
When the strategy is in a position, all capital is invested in the coin. The `risk.max_position_pct` limit (50%) applies only in live and demo trading.
*Why:* this way the comparison with buy & hold, which also invests 100%, is honest.
*Rejected:* 50% in the backtest (the strategy would look less profitable and less risky just because of money sitting idle).

**17. The backtest starts from 2017-08-17 (all Binance data)** (2026-11-27)
*Why:* more market periods in the train part.
*Rejected:* starting from 2018-01-01 (without the late-2017 rally). It can be run separately to check whether the 2017 rally flatters the results.

**18. Strategy testing scheme** (2026-11-27)
- **Stage 3:** the whole history split into train (70%) and test (30%) parts by time; results broken down by calendar years together with buy & hold for each year; an additional run from 2018-01-01.
- **Stage 4:** random continuous windows (for example, 200 segments of 1 year: share of windows where the strategy beat buy & hold, worst window, median) and walk-forward together with automatic parameter fitting.
- Candles are never shuffled, windows are only continuous pieces of time.
- When parameters are fitted on the train part, windows for evaluation are taken only from the test part, or walk-forward is used.
*Why:* a breakdown by year is cheap and shows in which markets the strategy works. Windows and walk-forward are needed when we start fitting parameters.
*Rejected:* random windows right away (without fitting parameters they give little new, and after fitting they require care); shuffling candles (breaks trends).

**19. Market regime filters: stage 4 experiments** (2026-11-27)
At stage 4 we test two "bull/bear market" filters on top of the main strategies (first of all `ema_cross` on 4h and 1d):
1. **Main: price filter.** Hold a position only when daily BTC is above its 200-day average. The filter is computed on daily candles and applied to 4h/1h without peeking into the future.
2. **For comparison: halving cycle phase filter.** Phases are computed from the halving dates (2016-07-09, 2020-05-11, 2024-04-20). For example: do not hold a position in the "after the expected peak" phase. If the backtest uses the halving dates as known in advance, that is acceptable: dates of future halvings are predictable from block height.
If the price filter is not worse than the calendar one, we use it.
*Why:* BTC cycles around halvings are really visible in history, but there are only 3–4 full cycles (in our data since 2017 — two), they change (in 2024 the maximum came before the halving, ETFs appeared), and the cause is disputed (possibly global liquidity). The price filter solves the same task and adjusts itself if the cycle shifts.
*Limitation:* the result of the calendar filter on 2–3 cycles means almost nothing statistically. The 18–30 month window is fitted to the same history (peaks 2017-12 and 2021-11, bottoms 2018-12 and 2022-11) on which the filter is tested, so its result on the train part is known to be optimistic. The only independent check is the 2024 cycle (test part). This must be stated explicitly in its passport, and a strategy must not be built on it.
*Rejected:* a forecast "now it is a bull/bear market" by the halving calendar as the basis of a strategy.

**20. The main regime filter is MA200, halving remains an experiment** (2026-11-27)
Main filter: `ma_regime` (daily BTC above its 200-day average). Main candidate — `ema_cross_ma200`. The `halving_cycle` filter stays in the config as an observed experiment, to be rechecked after the 2028 cycle.
*Why:* the moving-average filter consistently reduces drawdowns on both coins and on both exchanges' data (on Bybit 2025–2026 drawdown −14…−34% against −30…−52% without the filter). Halving gave the best BTC result on the test part, but that is one independent cycle with a window fitted to past cycles, and on ETH and Bybit it is worse. Details — `docs/strategies/regime_filters.md`.
*Rejected:* halving as the main filter.

**21. Order of further work and rules for new strategies** (2026-11-27)
Order:
1. Walk-forward for `ema_cross_ma200`: fit parameters on the past and check on the next segment. The result is the "champion". If the "textbook" 20/50/200 are not worse than the fitted ones, we keep them.
2. Demo trading of the champion (stage 5) as early as possible: the future is the only data that cannot be fitted.
3. While the demo runs, we study strategies of a **different type**: position size by volatility, mean reversion (RSI/Bollinger), BTC↔ETH rotation, momentum by return over a period. ML — later. The goal is a combination of strategies that make mistakes at different times.
Rules for every new strategy: a hypothesis in the passport before the test; the first run with "textbook" parameters; all attempts in the journal; comparison with the champion (test part, windows, drawdown, Bybit data); the champion changes only if the new strategy is better on several checks at once.
*Why:* the more variants we check on one test part, the higher the chance of finding a "good" strategy by accident. The 2024–2026 test part has already been partly "seen".
*Rejected:* trying many variations of `ema_cross` (the same idea, wrong at the same moments); postponing the demo until the end of research.

**22. Champion: ema_cross + MA filter on 4h, parameters recomputed every half year** (2026-11-27)
- Strategy: `ema_cross` + `ma_regime` (daily BTC above its average), timeframe **4h**, coins **BTC/USDT and ETH/USDT** (each with its own parameters).
- Procedure: every 182 days we choose parameters again by Sharpe over the last 1095 days from the `ema_cross_ma200` grid (fast {10,20,30} × slow {50,100,150} × MA {100,150,200,250}), by the `walkforward` command or manually in the same way.
- Current parameters (training 2023-11-28 → 2026-11-26): **BTC 4h — 20/150 + MA150**, **ETH 4h — 10/150 + MA200**. In the config: `champion_btc_4h`, `champion_eth_4h`.
- Next recomputation — around **2027-05-28**.
*Why:* on honest new data (walk-forward 2020-08 → 2026-08) drawdown −39…−45% against −77…−81% for buy & hold, Sharpe 1.06–1.18 against 0.71–0.77, BTC return +748% against +430%, ETH +931% against +344%. On 4h the choice is stable: a plateau with slow=150, neighbouring combinations are almost equal.
*Rejected:* fixed "textbook" 20/50/200 (too short on 4h; the comparison with them on 1d is unfair, because they were chosen in hindsight); 1d (worse than 4h in walk-forward); halving filter (#20).
*Next:* stage 5 — demo trading of the champion on Bybit Demo Trading (#21).

**23. Design of the real-time bot (stage 5)** (2026-11-27) — *partly replaced by #25: runtime.pairs, paper_initial_usdt, demo_capital_usdt and --adopt no longer exist; the bot's position is its ledger, not the whole coin balance*
- **Modes:** `paper` — a virtual account on disk (`state/paper/account.json`, start `runtime.paper_initial_usdt` = 1000 USDT), real Bybit prices, fee and slippage as in the backtest, no keys needed; `demo` — Bybit Demo Trading (api-demo.bybit.com, virtual money on the exchange), keys `BYBIT_DEMO_API_KEY/SECRET` in `.env`. **`live` is not implemented:** the command refuses to run it.
- **Pairs:** `runtime.pairs` — a list of {strategy, symbol, timeframe}, now the BTC 4h and ETH 4h champions. One coin — one pair.
- **Bot step:** download closed candles (time from the exchange clock), compute the signal on the last closed candle with the same function as in the backtest; signal 1 and no coin — buy; signal 0 and coin present — sell the whole coin of the pair. Each candle is processed once, so the step can be run often (`run --once` from a scheduler or `run` in a loop every `poll_seconds`).
- **Position size:** `min(free USDT, capital × risk.max_position_pct)`, max_position_pct = 0.5, i.e. half of the capital each for BTC and ETH.
- **Risk:** the `STOP` file in the project root — the bot does nothing (emergency stop); daily loss >= `daily_loss_limit_pct` (5%) of capital at the start of the UTC day — buying is forbidden until the end of the day, selling is allowed. Order error — the candle is not marked processed, retry on the next step.
- **Logs:** `logs/<mode>/trades.csv`, `equity.csv`, `events.log`; state — `state/<mode>/` (not in git).
- **Who runs it:** Claude runs only `paper` and `demo-check` (reading the balance). The demo bot with orders on the exchange is run by the user.
- **Bot capital on demo — 1000 USDT** (`runtime.demo_capital_usdt`, added 2026-11-27 at the user's request): a "sub-account" inside the demo account = 1000 + (account capital now − account capital at sub-account start). 500 USDT each on BTC and ETH; the daily limit is computed from the bot's capital. A manual top-up of the demo account will be taken by the bot as profit — after a top-up change the limit or reset `capital` in the state.
- **Exact price and fee:** after an order the bot takes this order's trades from the exchange (`fetch_my_trades`); if they are not found — a calculation by balance change. (The first two sales on 2026-11-27 were recorded by balance: real BTC price 61 827.50, fee 61.83 USDT; ETH 1 731.65, fee 1.73 USDT.)
- **Position = the whole coin balance on the account.** So at the first demo start, if the account already has BTC/ETH (Bybit Demo gives starting coins), the bot stops: sell them for USDT in the Bybit Demo interface or run with `--adopt`. A data error in one pair does not stop the others.
*Why:* the same signal function in the backtest and in the bot; a repeated run is safe; minimum of moving parts.
*Rejected:* WebSocket subscriptions (not needed for 4h, demo does not support them for orders); fully closing positions at the daily limit (for a trend strategy on 4h that is selling at a local bottom).

**24. Strengthened strategy testing** (2026-11-27)
Added to the testing procedure (`docs/testing_flow.md`):
- **2b. Execution stress tests:** fee ×2, slippage ×3, execution 1 candle later. The strategy may weaken, but must not fall apart.
- **2c. Check on other coins (only for checking, not for trading):** `validation_symbols` = BNB, XRP, LTC, ADA, TRX, XLM, ETC (top coins of 2017–2018, including ones that have since lagged far behind — against survivorship bias) + SOL, LINK (newer) + UNI, XMR (added at the user's request 2026-11-27; XMR on Binance only until 2024-02-20 — delisted). Binance data. The `ma_regime` filter still looks at BTC.
- **3b. Significance:** block bootstrap of returns (confidence interval for Sharpe and excess over buy & hold) and comparison with random strategies with the same number of trades and the same time in position.
- **4b.** Walk-forward with other window lengths (2 years / 3 months, 4 years / 1 year).
- **6. Rule:** the champion changes only after the new strategy is confirmed in paper or demo trading (several weeks), because the 2024–2026 test part has already been "seen" by our decisions.
*Why:* few trades and few independent cycles — we need a range, not one number; BTC and ETH are strongly related — a check on other coins is needed; real execution is sometimes worse than the backtest.
*Rejected:* memecoins in the check list (decision #4); a check on coins without a long history.

**25. Several bots on one account: each has its own ledger** (2026-11-27, at the user's request)
- In the config `runtime.bots` is a list of bots. A bot has: `name`, `capital_usdt` (own starting capital), `pairs` (what it trades: {strategy, symbol, timeframe}), optional `max_position_pct` (otherwise from `risk`) and `enabled`.
- **The bot's ledger** (`state/<mode>/<name>/ledger.json`): its own money and **its own amount of bought coins**. The bot sells only its own coins and buys only with its own money. Coins and money on the account that are in no ledger, the bot does not touch. So several bots can trade the same coin on one account.
- The amount of coins and money in the ledger is taken from the order's trades on the exchange (`fetch_my_trades`, accounting for the fee), not from the balance change: otherwise simultaneous trades of different bots would get mixed up.
- **Reconciliation with the exchange** every step: the sum of coins in all ledgers is not more than the real coin balance, the sum of money is not more than the real USDT. A discrepancy is a warning in the log, and purchases are limited by the real free balance; a sale is not more than what is really there.
- Own logs and state: `logs/<mode>/<name>/`, `state/<mode>/<name>/`. The daily loss limit is from the bot's capital. Emergency stop: `STOP` — all bots, `STOP.<name>` — one bot.
- Running: `run` — all enabled bots in turn in one process (recommended); `run --bot <name>` — one bot (can be in a separate terminal).
- The paper account is common to all bots, at creation = the sum of their capitals.
- **Protection against a double trade** (from review): before an order — a "pending order" mark with a snapshot of the ledger; after the trade the ledger is saved and the mark is removed immediately (before the logs). If the mark remained and the ledger has already changed — the trade is not applied again. After an order error the bot ends the step (does not touch the other pairs, so as not to overwrite the mark). **Lock** `state/<mode>/<name>/.lock`: one process per bot, the second skips the step; a lock older than 30 minutes is considered abandoned by a crashed process.
- If the ledger has more own coins than the account (sold manually), the bot sells what there is, and writes off the remainder with a warning.
- Replaces from #23: `runtime.pairs`, `paper_initial_usdt`, `demo_capital_usdt`, the check of starting coins on demo (`--adopt`) — with a ledger, foreign coins on the account no longer interfere.
- For now only pairs to USDT; pairs to USDC — later (a recalculation of capital between stablecoins is needed).
*Why:* different stablecoins separate only money but not coins — the BTC balance on the account is common; separate sub-accounts are harder to manage.

**26. Subagents for heavy tasks, the main chat for decisions** (2026-11-27)
- New subagent `strategy-researcher` (Sonnet): runs an already implemented strategy through `docs/testing_flow.md` (steps 1–4b), writes the passport, returns a table and a conclusion (~40 lines). Does not change code in `bot/`, does not run bots, does not make decisions; new strategy entries in the config — only with `enabled: false`.
- Order for a new strategy: code and tests (main chat + `test-writer` + `code-reviewer`) → check (`strategy-researcher`) → decision (main chat, recorded here).
- Rule in CLAUDE.md, section "When to use subagents": through subagents — big "noisy" tasks with a clear result; in the main chat — discussions, decisions, small changes.
*Why:* the main chat's context was filling up with run output. But a subagent starts from scratch and re-reads the code (more expensive on small tasks), and you cannot discuss with it along the way — so tasks for it are formulated fully in advance.
*Rejected:* doing everything through subagents (more expensive on small things, the dialogue is lost).

**27. Security audit and protective checks — before real money** (2026-11-27)
Before enabling `live` the checklist `docs/live_checklist.md` is mandatory: a security audit of all the code, `pip-audit`, a search for secrets in git history; new checks (API key permissions at start, a cap on a single order, price check, exchange data check, a daily order limit, a ban on Claude reading `.env`); a live broker with double confirmation; confirmation on demo; a server; a key with IP binding; a small amount and stop rules.
*Why:* for the demo the current protections are enough, for real money they are not; doing it now is premature while the strategy accumulates statistics on the demo.
*When:* when the user decides to move to real money.
*Rejected:* a separate Bybit sub-account per bot (left for later, for real money); accounting by balance change (gets confused with simultaneous trades).

**28. Technical ban on Claude reading .env** (2026-11-27)
- In `.claude/settings.json` `deny` rules: `Read(./.env)`, `Edit(./.env)`.
- PreToolUse hook `.claude/hooks/block_env.py` for Read/Edit/Write/Grep/Glob/NotebookEdit/Bash/PowerShell: if the path or command (`file_path`, `path`, `notebook_path`, `pattern`, `glob`, `command`) contains `.env` as a separate name — refusal. The content of edits (`old_string`, `new_string`, `content`) is not checked, so documentation about `.env` can be written. Broken JSON — the whole raw text is checked. If the hook crashes — the tool is blocked (`onFailure: block`).
- Checked: tests `tests/test_block_env.py` (full Windows path, `Get-Content .env`, `Copy-Item .env.example .env`, Grep/Glob — block; editing a `.md` with the text ".env", `.env.example`, `.venv`, `pytest`, `demo-check`, `$env:` — pass) and live in chat.
- Keys are checked only by the command `python -m bot demo-check` (the bot reads `.env` itself, the command has no file name).
*Limitation:* this is protection against accidental reading, not against deliberate bypass (for example a script that opens the file itself, or a name assembled from parts). The key must still be without withdrawal rights (#27).
*Why:* a promise in `CLAUDE.md` is not a guarantee; keys are the most valuable thing in the project.
*Rejected:* checking the whole `tool_input` (blocked editing documentation with the word ".env").

**29. Demo bot on pause: first strategy research, then the server** (2026-11-27, by the user's decision)
- The demo bot `champion` is stopped by the user. The ledger and logs (`state/demo/champion/`, `logs/demo/champion/`) are kept; on a restart the bot will continue with its money and coins.
- Now — research of strategies of a different type (#21).
- Then — the bot on a server, not on the home computer, already for demo (previously the server was planned only before live, `docs/live_checklist.md` item 5).
*Why:* the user's choice — to focus on strategies; a bot on a server does not depend on the computer being on.
*Cost:* while the bot is stopped, statistics on future data are not accumulated — the only data that cannot be fitted (#21, #24). The demo can be restarted locally at any moment.

**30. Idea for later: futures without leverage (1x)** (2026-11-27, at the user's request)
Two ideas are added to the plan, **after** the research of spot strategies (#21):
1. **Long/short:** in a bear market, instead of sitting in USDT, hold a short on a perpetual futures contract, 1x.
2. **Funding arbitrage (cash-and-carry):** buy the coin on spot and sell the same amount of futures; almost independent of the price, the income is the funding payment.
Before starting: check whether Bybit.com futures are available for the user's account (availability depends on the region); add funding data; account in the backtest for funding every 8 hours, futures fees and liquidation risk. Launch — only by a separate decision of the user, which will change #3.
*For now #3 holds:* only spot, no futures and leverage in the code.
*Why:* a short may earn where a trend strategy just waits; funding arbitrage errs at different moments than directional strategies (the goal of the combination from #21).
*Rejected:* big leverage (the champion has drawdown −39…−45%, at 2x — about −80…−90% and liquidation); scalping on minutes (fees are larger than the typical move, competition with professional firms, see #11).

**31. ZEC and DASH — into validation coins** (2026-11-27, at the user's request; supplements #24)
ZEC/USDT and DASH/USDT are added to `validation_symbols`: old coins based on the Bitcoin code, that lagged far behind BTC (against survivorship bias). Only for checking, not for training and trading.
Binance data: both from 2019-03 (ZEC — 2019-03-21, DASH — 2019-03-28), i.e. without the 2017–2018 years. On 1d there are no gaps, on 4h — 3 (4 candles missing, May 2019), on 1h — 19 (54 candles).
*Why:* two more coins with a long history and a character similar to BTC.
*Rejected:* LTC for training and trading (moves almost like BTC, lower liquidity, lags for years; already in the check); BCH (a ragged ticker history on Binance: BCC → BCHABC → BCH); DOGE (memecoin, #4).
*Idea for the next champion recomputation:* a common fit — one set of parameters, best on average across several coins, the other coins only for checking.

**32. PAXG (gold token) — into validation coins** (2026-11-27, at the user's request)
PAXG/USDT is added to `validation_symbols` — a token tied to the price of gold. A check of whether the strategy idea works outside crypto: if the trend rule works on gold too, it is a general regularity and not a fit to crypto.
Binance data from 2020-08-28: on 4h and 1d there are no gaps, on 1h — 10 (20 candles). The price starts at 1978 (like gold in August 2020). Volume in 2020 is small (median ~0.3 million USDT a day), from 2021 — 1.6–17 million USDT a day. There are rare sharp days (5 days with a move over 5%, maximum 10%).
*Important when checking:* the `ma_regime` filter looks at BTC by default; for gold it is more honest to set `reference_symbol: PAXG/USDT` (its own average) or check without the filter.
*Rejected for now:* the S&P 500 and stocks (a new data source is needed, only daily candles); individual stocks like Nvidia (survivorship bias); EUR/USD (very low volatility).

**33. The reviewer knows our bot's specifics** (2026-11-27, at the user's request)
`.claude/agents/code-reviewer.md` is supplemented:
- a checklist of our bot's money logic: the bots' ledgers, the `pending` mark, the `.lock` lock, reconciliation with the exchange, `STOP.<name>`, the daily limit from the start of the UTC day; the question "what happens if the process crashes between the order and the write";
- Bybit specifics: the fee in the coin, minimum order, rounding;
- our sources of peeking into the future: `align_daily`, the choice in walk-forward, `validation_symbols` outside fitting, `backtests.csv` append-only;
- reconciliation with `docs/decisions.md`; a search for calls of changed functions;
- short checking scripts via stdin are allowed (without file writes, network, `.env` and running the bot); every finding has a confidence label: `verified by running` / `from code` / `assumption`;
- checking `.claude/settings.json` and hooks (#8, #28), dependencies and new config fields; `git stash`, `git restore`, `git clean` are forbidden.
*Why:* the general checklist did not name the riskiest places of our code; proven findings are better than guesses.
*Rejected:* a stronger model for ordinary review (Sonnet is enough, #9); for a future live broker a stronger one can be called separately.

**34. The copy on GitHub is a private repository** (2026-11-27, by the user's decision)
The repository on GitHub (remote `origin`, branch `main`) is **private** (now the private archive; the public copy — #55). Before the first push it was checked: there is no `.env` or keys in git history.
- Do not make it public until personal data are removed from `CLAUDE.md` and `docs/decisions.md` (personal details). They will remain in old commits — a public version needs a new repository without history.
- `git push` is done only at the user's request.
*Why:* the project documents contain personal information; the code and logs are educational, but also not for everyone.

**35. Position size by volatility: the `sizing` layer, partial positions in the backtest** (2026-11-27, by the user's decision)
The first strategy of a "different type" from #21. Passport: `docs/strategies/vol_target.md` (the hypothesis was written before the tests).
- **Position-size layer** `bot/sizing/` — the third element next to the strategy and the filter: the strategy and the filter decide "hold or not" (0/1), the layer — "how much" (0..1). Final share = signal × filter × layer share. In the config the field `sizing` ({name, params}), common parameter `rebalance_threshold` (default 0.10).
- **First layer `vol_target`:** share = min(1, target volatility / volatility over the last N days). "Textbook" parameters: target 40% annualised, window 30 days, rebalance threshold 10 pp.
- **The backtester** can handle a target share 0..1: buys more and sells partially when the share has moved away from the target by more than the threshold; fee and slippage on every order. For 0/1 signals the numbers are the same to the cent (checked on the champion). "In pos." — the average share of capital in the coin. A trade — from entry from zero to full exit.
- Decision #16 (100% in the backtest) stays for strategies without a layer; with a layer the share is below 100% — that is the essence of the strategy. Comparison — first of all by Sharpe and drawdown.
- The layer works in `backtest`, `windows`, `significance` (random strategies get the same layer shares), `walkforward` (the layer is the same for all combinations, not part of the grid).
- **Backtest only.** The live bot does not handle partial positions: `validate_bots` does not allow putting a strategy with `sizing` into `runtime.bots`, and `runner` additionally refuses. Teaching the bot — only if the strategy passes the check.
- Variants in the config (all `enabled: false`): `vol_target_hold` (always in the market × layer), `champion_btc_4h_vol`, `champion_eth_4h_vol` (champion × layer), `ema_cross_ma200_vol` (champion grid × layer — for walk-forward, compare with `ema_cross_ma200`).
*Why:* "how much to hold" does not depend on "whether to hold", so the layer can be applied to any strategy; the live bot is the riskiest place, we do not touch it until there is evidence.
*Rejected:* fractional signals directly in strategies (would break the 0/1 check of all strategies and the bot); immediately teaching the live bot partial positions; rebalancing on every candle (fees).

**36. Result of `vol_target`: "always in the market" rejected, the layer over the champion not accepted** (2026-11-27, by the user's decision)
Check by steps 1–4b and sensitivity (`strategy-researcher`), details — `docs/strategies/vol_target.md`.
- **`vol_target_hold` — rejected.** On the test part Sharpe is below buy & hold (BTC 0.27 against 0.35, ETH −0.09 against 0.05), drawdown almost the same (−54% against −55% on BTC); on 14 coins Sharpe is above B&H on only 6. The failure criterion from the passport fired.
- **The layer over the champion — not accepted.** Drawdown is smaller (test part: BTC −20% against −22%, ETH −26% against −38%; on 14 coins — on 13 of 14), but Sharpe is almost the same (+0.03…+0.07, in walk-forward ±0.05 — within noise), and return is lower (ETH over the whole history +904% against +2933%). The layer mostly works as "hold less money in the coin": the same effect is obtained more simply by the position size `max_position_pct`, which the bot already can do.
- The layer withstands stress tests, there is no sharp peak by parameters — the tool itself is sound.
- **The code of the layer `bot/sizing/` stays:** it is common and will be useful for other ways of sizing a position. The config entries stay with `enabled: false` (for repeatability of the journal).
- **Next:** the next strategy of a "different type" from #21 — mean reversion.
*Why:* the champion changes only if the new strategy is better on several checks at once (#21); here the gain is only in drawdown, and it is achieved more simply. Teaching the bot partial positions — a complex change in code with money with no obvious benefit.
*Rejected:* choosing target_vol 0.5–0.8 for the champion (that is already fitting to history; can be a separate attempt if a "risk leverage" is needed); letting the layer into the bot.

**37. Mean reversion `bb_reversion` — rejected** (2026-11-27, by the user's decision)
Bollinger bands 20/2σ, long only: entry — close below the lower band, exit — close at the middle line. Variants: pure and with the `ma_regime` filter. Passport: `docs/strategies/bb_reversion.md`.
- **Failed the screening (step 1):** on the test part Sharpe is worse than buy & hold in 10 cells of 12 (2 variants × BTC/ETH × 1h/4h/1d). Better — only the variant with the filter on 1d (BTC 0.61 against 0.38, ETH 0.19 against 0.10), but on 12–18 trades.
- **There is no "raw" effect:** on 4h, even at zero fee, it is worse than buy & hold (pure BTC −16%). The failure is not because of costs.
- **The reason is the "falling knife":** profitable trades 59–65%, but the average loss is 2–3 times larger than the average profit (BTC 4h +2.4% / −5.1%), the worst trades −31…−47%. There is no stop-loss.
- The MA200 filter is better than pure in all 6 pairs — mainly because of less time in the market (9–16% against 25–34%). On 14 coins the gain is only where the coin itself was falling.
- We do not search parameters: without a "raw" effect, a search would find chance (#21). The code and config entries stay (`enabled: false`) for repeatability of the journal.
- **Next:** BTC↔ETH rotation (#21).
*Why:* the failure criterion from the passport fired; the strategy is worse than both buy & hold and the champion.
*Rejected:* fitting period/num_std; correlation with the champion for the 1d variant (too few trades, a weak candidate for a blend). One can return to the idea only as a different strategy — with a stop-loss (checked on Bybit data because of wick discrepancy) or with reversal confirmation.

**38. BTC↔ETH rotation: a separate two-coin backtester, switching through a cross pair** (2026-11-27, by the user's decision)
The third strategy of a "different type" from #21. Passport: `docs/strategies/rotation.md` (the hypothesis was written before the tests).
- **Rule:** hold the coin with the larger growth over the last `lookback_days` (from the textbook — 90 days). Variants: pure rotation (always in BTC or ETH) and with an exit to USDT ("dual momentum": hold the leader only if it has itself grown).
- **Switching coins — one trade through the ETH/BTC pair** (the user's idea): one fee instead of two. Checked against the live Bybit order book 2026-11-27: ETH/BTC spread 0.036%, ~$60–70 thousand within ±0.1% — enough for our amounts with a margin; a switch ≈ 0.12% against ≈ 0.2% through USDT. In the backtest for the cross pair slippage is set with a margin — like for the other pairs (0.05%). The flag `--via-usdt` — a "two fees" stress.
- **Code:** a separate module `bot/rotation.py` and the command `python -m bot rotation` (the old backtester is not touched). Journal — the same `results/backtests.csv`, coin like `BTC+ETH` (as intended in #15), the B&H column — buy & hold BTC; the output also shows B&H ETH and 50/50. With `--validation` — rotation BTC↔each validation coin.
- **Config:** a separate section `rotations` (both variants `enabled: false`). The live bot does not handle rotation and cannot reference it (`runtime.bots` references only `strategies`); the bots' ledger — only pairs to USDT (#25).
- **Check with screening:** first steps 1, 2, 2b, 2c. Windows, significance and walk-forward for two coins are written only if the strategy passes the screening.
*Why:* the ETH/BTC ratio moves in multi-year trends (2017–19 BTC, 2020–21 ETH, 2022–26 BTC); the direct pair is twice cheaper than switching through USDT.
*Rejected:* building two coins into the old backtester (would break the simple "coin or USDT" model of all strategies); immediately writing windows/significance/walk-forward for rotation (extra work if it fails the screening).

**39. Mandatory step 5a: relation of a new strategy to the champion and a 50/50 blend** (2026-11-27, at the user's request)
The user's question: can two weak strategies together give a good result? Answer: yes, but only if each **earns by itself** (Sharpe > 0) and they **err at different moments** (low correlation); for a strategy without an edge the blend only reduces fluctuations ("zero plus zero"). The Sharpe of a blend of two identical strategies ≈ Sharpe × √(2/(1+ρ)).
- **Check on our strategies** (daily returns, 50/50 blend with the champion bot): on the whole history no blend is better than the champion alone (Sharpe 1.13). Rotation and volatility sizing are too similar to the champion (correlation 0.55–0.75). Mean reversion + MA200 on 1d is almost unrelated to the champion (0.05–0.11) and on the test part would improve it (Sharpe 0.97 → 1.11, drawdown −26% → −14%), but on the whole history it has Sharpe −0.11 — no edge, the successful piece is more likely chance (~12 trades).
- **New command** `python -m bot combo` (`bot/combo.py`), journal `results/combos.csv`; works for strategies and rotations; the "champion" is a bot from `runtime.bots` (`--bot`, default `champion`).
- **Step 5a in `docs/testing_flow.md`** — mandatory for every new strategy, even one that did not pass the screening. **Blend candidate:** Sharpe > 0 and correlation < 0.3 over the whole period and the blend is better than the champion alone by Sharpe both on the whole period and on the test part. Added to the `strategy-researcher` role.
*Why:* the value of a new strategy is not only "does it beat buy & hold", but "does it earn by itself and how different is it from the champion" (the goal of #21 — strategies that err at different moments).
*Rejected:* a one-off script (the step is mandatory — a command with tests and a journal is needed); fitting blend shares (a new search — a risk of overfitting; for now only 50/50).

**40. BTC↔ETH rotation — rejected; next — the demo bot to the server** (2026-11-27, by the user's decision)
Check by steps 1, 2, 2b, 2c and sensitivity to the window (`strategy-researcher`), details — `docs/strategies/rotation.md`.
- **The 90-day window (from the textbook) did not pass the screening:** on the test part Sharpe is better than buy & hold BTC in only 1 cell of 6 (the variant with USDT on 1d: 0.48 against 0.38); 2 of 3 timeframes are needed. It beats ETH and 50/50, but in 2024–2026 ETH fell by 36–39%. On "BTC↔other coin" pairs it is better than BTC on 5–6 of 14. Pure rotation beats BTC in only 3 years of 10 (among them 2020–2021 — the years of the ETH "run").
- **It loses to the champion on all metrics:** 4h test part — +10% / drawdown −56% / Sharpe 0.28 against +72% / −22% / 0.84; whole period drawdown −74…−79% against −44…−50%. Correlation with the champion 0.62–0.75 — useless for a blend (#39).
- **The 30-day window + USDT** on 1d looks strong (test part +129%, drawdown −38%, Sharpe 0.91), but the window was chosen on the same test part — that is overfitting. **Idea for later:** check only through walk-forward (the window is chosen on the past); for that, windows/significance/walk-forward for rotation need to be written.
- The two-coin backtester (`bot/rotation.py`, command `rotation`) stays — it will be useful for other pairs. Config entries stay `enabled: false`.
- **Result of the three strategies of a "different type" (#21):** size by volatility (#36), mean reversion (#37), rotation (#40) — none is better than the champion and none improves it in a blend on the whole history. The champion stays.
- **Next:** moving the demo bot to the server and resuming the demo (paused since #29) — the most valuable check now: the future, which cannot be fitted (#21, #24). Ideas for later: the 30-day window through walk-forward, ML, futures 1x (#30).
*Why:* the failure criteria from the passport fired (worse than B&H BTC on the test part, not better on the 2c pairs); choosing the window on the test part would be self-deception.
*Rejected:* accepting the 30-day window right away; writing walk-forward for rotation now (modest expectation: by drawdown it does not catch up with the champion with any window).

**41. Claude works with GitHub through `gh` and GitHub MCP** (2026-11-27, at the user's request) — *partly replaced by #54: the `actions` toolset is removed*
- **GitHub CLI** (`gh` 2.106, installed through winget) — the main tool: issues, PRs, Actions checks. Login (`gh auth login`) is done by the user.
- **GitHub MCP** — the official remote GitHub server (`https://api.githubcopilot.com/mcp/`), described in `.mcp.json` in the project root (in git). Only the sets `repos, issues, pull_requests, actions` are enabled — fewer tools, less context.
- **Token** — a fine-grained PAT only for the repository `crypto_bot` (Contents, Issues, Pull requests — read and write; Actions, Metadata — read), valid 90 days. Stored in the Windows user environment variable `GITHUB_PAT`, in `.mcp.json` only the reference `${GITHUB_PAT}`. Entered by the user; Claude does not see or print the token.
- The rules do not change: `git push` and everything visible to others (PRs, issues, comments) — only at the user's request (#34); the repository stays private.
*Why:* it is more convenient for Claude to work with the repository directly; `gh` covers almost everything, MCP — additionally and with a narrow token.
*Rejected:* the token in `.mcp.json` (would end up in git); the token in `.env` (`.mcp.json` reads environment variables, not `.env`); the token `gh auth token` for MCP (it has rights to all repositories of the account); a local Docker GitHub MCP server (an extra installation).

**42. The `yfinance` library for long history of non-crypto assets (research only)** (2026-11-27, by the user's decision)
- `yfinance==1.8.0` is added to `requirements.txt` (pandas/numpy/ccxt did not change at installation). Used **only** in `docs/research/long_history_fetch.py`; the bot code does not import it.
- Yahoo data in the bot's cache format: `data/yahoo/1d/SPX-USD.csv` (S&P 500 `^GSPC` from 1927), `GOLD-USD.csv` (futures `GC=F` from 2000). Not in git.
- Result of the research (`docs/research/long_history.md`): the champion's idea on 99 years of the S&P 500 reduces drawdown about by half in all eras (−41% against −86%) with almost the same return; on gold 2000–2026 Sharpe is worse than buy & hold. Parameters fitted in days on stocks/gold are almost the worst of the grid on crypto 1d — crypto moves many times faster. But **in candles** (1 day of the S&P = 1 candle of crypto 4h, the user's idea) they transfer: the best S&P variant 20/150 + MA200 almost coincides with the champion and on BTC/ETH 4h is confidently better than buy & hold (test part: BTC Sharpe 0.74, ETH 0.80 against 0.35 and 0.05) — an independent confirmation that the champion is not overfitted (caveat: the choice of 4h itself was made on crypto data, #22). Stretching the volatility was not done: the signals of a trend strategy hardly change from it, and fees would become unrealistically small.
*Why:* Stooq stopped serving CSV (404); Yahoo is the most accessible free source of daily S&P 500 history since 1927.
*Rejected:* Stooq (does not work); Shiller's monthly series (too coarse for a 1d/4h strategy); manual CSV download; stretching gold's volatility.
*Limitations:* Yahoo is an unofficial source (access may change and data may be revised); the index has no dividends.

**43. First more hypotheses, the server — later** (2026-11-27, by the user's decision; changes the order from #40)
The user decided to continue checking hypotheses for now; moving the demo bot to the server and resuming demo are postponed. The demo bot stays on pause (#29).
*Cost:* while the bot is stopped, the check on the future is not accumulating — the only one that cannot be fitted (#21, #24).

**44. The halving filter is not added to the bot; we will check it in the 2029–2030 bear phase** (2026-11-28, by the user's decision)
Checked "champion + `halving_cycle` 18–30 months" against the champion alone (`docs/research/champion_halving.md`; before that — cycle timing `halving_cycles.md`, moon and eclipses `lunar_cycle.md`, `eclipses.md`, `astro_combo.md`).
- **Did not pass the protocol:** walk-forward is better on BTC and ETH in all 3 sets of windows (Sharpe 1.18 → 1.31, 1.06 → 1.38), validation coins 10 of 13, but **Bybit 2022–2026 — no** (ETH 0.85 → 0.81). The 2024–2026 test part is worse on both coins (BTC 0.84 → 0.77, ETH 0.86 → 0.80).
- **The whole gain is from the cycles by which the window was fitted:** the window starts 3–24 days after the 2017 and 2021 peaks (where the champion lost −15…−34%). In the only honest cycle (2025-10 → 2026-10) the champion itself was already in USDT 80–86% of the time and earned +8% on rebounds — the filter took that away. Validation coins are not independent: they fell in the same years.
- **Forecast (recorded in advance):** the next bear phase by the calendar ≈ **2029-10 → 2030-10**. If the filter then again gives a gain on top of the champion, that is the first honest confirmation. The filter stays in the code as an experiment (#20).
- The moon, quarters of the lunar cycle, eclipses and their blend with halving showed no stable relation with the price — also not going into the bot.
*Why:* the gain on history is overfitting to 2 known peaks; the calendar does not adjust if the cycle shifts, while the MA does.
*Rejected:* adding the filter now "just in case"; choosing another window (a new fit on the same 3 cycles).

**45. Ten more validation coins, including DOGE as an experiment** (2026-11-28, at the user's request; supplements #24, #31; an exception to #4 only for DOGE)
- Added to `validation_symbols`: **DOGE** (memecoin — the user's experiment; an exception to #4 **only for checking**, memecoins still must not be traded), **AVAX, DOT, ATOM, NEAR, ALGO, FIL** (major altcoins of 2019–2020 with different fates), **EOS, NEO, XTZ** (were in the top in 2017–2018, then lagged far behind — against survivorship bias). Total validation coins — **24**.
- Binance data: DOGE from 2019-07, ATOM 2019-04, ALGO 2019-06, XTZ 2019-09, NEO 2017-11, DOT 2020-08, AVAX 2020-09, NEAR and FIL 2020-10; **EOS — only until 2025-05-26** (network renaming, the old pair ended) — like XMR, its test part is shorter. Few gaps (on 4h — 0–8, on 1d — none).
- We do not take MATIC: in 2024 the ticker changed to POL, the history is broken.
- **Idea for later (user)** *(closed by #47: the basket is worse than BTC + ETH)*: the demo bot on several coins at once, to "average out". For this the coins must be moved to `symbols` and `max_position_pct` reduced (now 0.5 per pair); choose by the summary `docs/research/coin_scoreboard.md` (the best-behaved coins are the "swings"). That is a change of #4 — by a separate decision when we get to the demo.
*Why:* more independent checks; more honest with coins that lagged behind.
*Rejected:* MATIC/POL (broken history); adding to trading now.

**46. Handoff between chats — the file `docs/next_chat.md`, read automatically** (2026-11-28, at the user's request)
- `docs/next_chat.md` — where we are now, the hypothesis queue, the next decision number, working notes. Included in `CLAUDE.md` by the line `@docs/next_chat.md` (like the decision log) — **every new chat loads it by itself**.
- At the request "make a prompt for the next chat" Claude updates this file, commits and briefly shows the changes.
- In a new chat it is enough to write "Let's keep working" (in Russian); if the file for some reason was not picked up — "Read docs/next_chat.md and let's continue".
*Why:* the context of long chats runs out; copying the prompt by hand is inconvenient and easy to lose.
*Rejected:* only text in the chat (gets lost); a separate request at the start of every chat "read the file" (an extra step — the inclusion in `CLAUDE.md` does it itself).

**47. The demo bot on several coins is not done: we stay on BTC + ETH** (2026-11-28, by the user's decision; closes the idea for later from #45)
Checked by a procedure registered in advance (`docs/research/multi_coin_portfolio.md`): the champion on each coin in its own sub-account, capital equally, rebalancing every 182 days; sets by the rule — A: BTC + ETH; B: 11 coins with Binance history before 2019; C: 24 allowed coins (without PAXG and DOGE), delisted XMR and EOS — included in the calculation.
- **Both baskets are worse than A in both checks.** 2017–2023 with fixed parameters: Sharpe B 0.97, C 1.04 against 1.13 for A. Walk-forward 2020–2026: 1.08 and 1.13 against 1.23, drawdown −40% and −45% against −31%.
- The correlation of sub-accounts is lower (0.36–0.45 against 0.55), but for many altcoins the strategy itself earns weakly, and the BTC filter takes all sub-accounts to USDT at once — the basket protects from crashes no better.
- The strategy idea works on a basket: any set is better than buy & hold of the same coins by Sharpe and drawdown.
- Validation coins stay only for checking (#24, #31, #45); #4 does not change.
*Why:* by the criteria recorded before the calculation, "worse than A"; the expectation "not worse or worse" was confirmed.
*Rejected:* a basket of the "best" coins by `coin_scoreboard.md` (SOL, NEAR, AVAX…) — a choice by results already seen, that is overfitting; it can be honestly checked only on future data.

**48. Relative volume at entry: not added to the bot, recheck on new candles at the ~2027-05 recomputation** (2026-11-28, by the user's decision)
Checked by a procedure registered in advance (`docs/research/rel_volume.md`): champion entry only at RVOL ≥ 1.5 (volume over a day / average over the 20 days before them), exit as in the champion.
- **Rejected by the protocol:** walk-forward gain on BTC +0.04 (1.18 → 1.22) and ETH +0.02 (1.06 → 1.08) — below the 0.05 threshold; on P1 2017–2023 ETH is worse (1.09 → 0.78). Validation coins — better on 20 of 24, Bybit — not worse (ETH 0.85 → 1.24).
- **But the effect is broad, unlike ADX (13 of 24):** in walk-forward drawdown is smaller on almost all coins (BTC −39% → −33%), small losing trades are 2–4 times fewer.
- **Recheck (recorded in advance):** at the champion recomputation ~2027-05 run `docs/research/rel_volume.py` **without changes** to the rule (day / 20 days, threshold 1.5) and compare "with volume" and "without" **only on candles after 2026-11-28** (≈ half a year: fixed champion parameters, BTC and ETH, Binance and Bybit, plus validation coins). Volume is confirmed if on the new segment Sharpe with volume is higher on BTC and ETH and drawdown is not worse by more than 5 pp, and on validation coins better on at least 2/3. Half a year is little (2–4 trades per coin), so even on success it is only a reason for a paper check (#24 item 6), not a replacement of the champion.
*Why:* moving the threshold or window after the result is overfitting; the only honest check of an "almost passed" idea is on data that did not exist when the rule was chosen.
*Rejected:* accepting now (criteria 1 and 2 not met); choosing another threshold (1.2, 2.0) on the same data.

**49. The demo bot moves to a server: Hetzner Cloud, Germany or Finland, Bybit only** (2026-11-28, by the user's decision; resumes the demo, paused since #29, #43)
- **Server:** Hetzner Cloud, the smallest plan, Ubuntu 24.04 (Python 3.12), region Germany or Finland (USA and Singapore — no: Bybit does not serve from there). The account and payment are set up by the user.
- **Installation:** Claude over SSH from this computer (a separate key `~/.ssh/crypto_bot_server`), with the user's permission. The user enters the keys into `.env` on the server themselves (Claude does not read it, #28) and starts the demo bot service with orders themselves (#23).
- **The bot is a systemd service** (`deploy/crypto_bot.service`): auto-restart, stop like Ctrl+C (`KillSignal=SIGINT`), a separate user `bot`, login only by SSH key, firewall. Instructions — `docs/server.md`.
- **The `champion` ledger is moved** (`state/demo/champion`, `logs/demo/champion` — by copying, not through git); after the move the demo bot is not run on the home computer (the `.lock` lock works only within one machine).
- **Bybit Demo key — new, bound to the server's IP.** First on the server — `demo-check`; if Bybit does not respond from the region, the server is deleted (hourly billing). Checked 2026-11-28: from the home computer `demo-check` works.
- **Bybit only.** A second bot on Binance for the demo is not needed: prices are almost identical (correlation 0.999+), signals are the same; a second broker is a lot of code with money without benefit for the check. Splitting money between exchanges is a question before live (#13).
*Why:* the bot-vs-backtest comparison on future candles is the only check that cannot be fitted; the bot must not depend on the home computer being on.
*Rejected:* a server in the account's home country (the server's country does not change the account status, and connectivity there is less reliable); a bot on two exchanges at once; code on the server without git (updates — `git pull` by a read-only key).
*Done 2026-11-28:* a Hetzner server in Helsinki, the `crypto_bot` service has been running since 23:26 UTC.

**50. Two more demo bots to check the bot's mechanics: `champion_alts` and the fast `fast_test` on 15m** (2026-11-29, at the user's request)
- **The goal is to check the bot itself, not the strategy:** order execution, fees, ledger and reconciliation when several bots trade the same coin, on different timeframes. The champion now has few trades (BTC ≈ 59 900 below MA150 ≈ 72 970, the filter keeps it in USDT).
- **`fast_test`:** 1000 USDT, 25% per coin, `ema_cross` 20/50 **without a filter** on **15m** (strategy `fast_test_15m`, `enabled: false` in backtests), coins BTC, ETH, SOL, XRP. Over 90 days of Bybit: ≈ 1 buy per day per coin (≈ 8 orders a day on 4 coins), a loss ≈ −25…−35% over 90 days together with fees — expected, demo money.
- **`champion_alts`:** 1000 USDT, 50% per coin, champion BTC parameters (20/150 + MA150) on SOL and XRP 4h. Now sits in USDT (the same BTC filter). **This is not a check of the champion on new coins:** the results on them neither confirm nor refute the strategy (#24, #47).
- **New field `runtime.extra_symbols`** (SOL/USDT, XRP/USDT): coins that only bots (paper/demo) may trade; backtests, `download`, walk-forward do not see them. Intersection with `validation_symbols` is allowed — research on them does not change.
- **`runtime.poll_seconds` 300 → 60:** on 15m a delay of 5 minutes is a third of a candle. For the champion nothing changes (a candle is processed once).
- The `champion` bot and its ledger do not change. #11 (15m is not for strategies) stays: `fast_test` is not a strategy candidate.
*Why:* over the weeks on demo the champion will make 0–2 trades — errors of execution and ledger cannot be found that way; the fast bot will find them before they meet the champion.
*Rejected:* adding coins to `symbols` (they would get into all backtests and contradict #47); 5m and 1m (even more load and requests with the same benefit for the check); an MA filter on the fast bot (it would not trade now).

**51. In history research futures, short and leverage are allowed; the bot on the exchange — still spot only** (2026-11-29, by the user's decision; partly replaces #3 and #30)
- **Research** (`docs/research/`, calculations on history): trying perpetual futures, short, leverage of any size is allowed — "just to see how it works". We account for futures fees, funding from real history and liquidation. Own calculation functions — next to the research script; the common backtester `bot/backtest.py` is not touched.
- **The real-time bot** (`paper`, `demo`, `live`; `broker`, `runner`, `ledger`, `risk`, `runtime.bots`) stays spot only (#3), until the user says otherwise by a separate decision. Before that — check whether Bybit.com futures are available for the account (region, #30).
- There is never any withdrawal of funds in the code.
- The first research — "long in a bull market, short in a bear market" on top of the champion (`docs/research/long_short.md`).
*Why:* while we check ideas on history, the ban only gets in the way of understanding how short and leverage work; no orders are placed, no risk for money. A bot with money is a different matter.
*Rejected:* immediately allowing futures in the bot (code with money without proven benefit; availability for the account not checked).

**52. The experiment is wrapping up: the demo bots on the server run until the comparison, the project is not developed further** (2026-11-29, by the user's decision)
- **Result of the experiment:** a bot that on history and in walk-forward honestly beats buy & hold by risk has been found — the champion (`ema_cross` + MA filter on daily BTC, 4h). Its advantage is a **drawdown about half as large** (BTC −39% against −77%, confirmed on 99 years of the S&P 500 and 24 coins), and **not a return above the market** (last 4 years: BTC +239% against +261% for buy & hold). Hypotheses on history are exhausted: dozens of filters and strategies were rejected (`docs/research/`).
- **We do not do ML:** crypto history has 3–4 cycles — the model will learn their peculiarities; features (volume, ADX, funding, MVRV, buy share, volatility, etc.) gave no effect individually; the expectation is "almost the same as the simple rule" with a high risk of overfitting, and the test part has already been seen.
- **Server:** three demo bots (`champion`, `champion_alts`, `fast_test`) run until trades accumulate for the comparison `python -m bot compare --mode demo` (≈ 2–4 weeks). After that the user decides when to stop the service and delete the server (`docs/server.md`, section "How to finish").
- **We do not do:** `live` (the checklist #27 is not needed), Telegram notifications, the champion recomputation ~2027-05 and the rechecks #44, #48 — only if the user decides to return to the project. The code, logs and research stay in the repository.
*Why (the user's conclusion):* a bot on a server means extra dependencies (server, keys, code, exchange), and the gain over simple "buy and hold" on history is mostly a smaller drawdown, not a larger return; it is easier to earn without a bot.
*Rejected:* ML (see above); a live bot with real money; further hypotheses on history.
*Done 2026-11-30:* `compare` check on the server logs (2026-11-28 23:57 → 2026-11-30 19:29 UTC):
- `champion` and `champion_alts` — 0 trades, the backtest also expected 0 (BTC ≈ 59,000 below MA150 ≈ 73,000).
- `fast_test` — **26 trades, all on the same candles as in the backtest** (0 missed, extra or late); the order goes out 15–45 s after the candle closes; the fill price is on average 0.00–0.09% worse than the candle open (the model assumes 0.05%), in total execution cost ~3 USDT less than the model; result −4% (959.96 USDT) — this is the strategy's whipsaw on 15m, not execution.
- The ledger is exact: USDT on the account −40.066086, the same amount was debited from `fast_test`.
- Minor findings: 13 Bybit `internal error` (10016) responses to candle requests in 2 days — the bot retried on the next step, no candles lost; "dust" left after rounding sells (a 1e-8 difference) triggers a reconciliation warning every minute (1273 lines) — a real bot needs a tolerance; for ~40% of trades Bybit Demo returned no fee (0 in the log), which does not affect the account total.
- Then the user deleted the Hetzner server (the server logs were not saved — the numbers above are the result).

**53. The repository is in English; the chat with the user stays in Russian** (2026-11-30, by the user's decision)
- All Russian text in the repository was translated to English: `CLAUDE.md`, this log, `docs/` (notes, strategy passports, research notes), comments, docstrings and user-facing messages in `bot/`, tests, `.claude/` (agent roles, hooks), `README.md`, `results/summary.md` (rebuilt with `python -m bot report`).
- From now on everything written to the repository (docs, code comments, messages, commit messages) is in English; Claude answers the user in Russian. Rules — `CLAUDE.md`, "Communication".
- Logic did not change: for every changed `.py` file the AST with string constants masked is identical to the previous version (except a print order in one research script and `.lower()` in two test asserts); pytest 1222 passed. Strings the code compares were translated together with their consumers (e.g. `compare` statuses: matched / late / missed / extra; the stress label `STRESS(...)` in the summary).
- Git history (old commits, older notes) stays in Russian.
*Why:* the user's choice — an English repository is easier to share and read.
*Rejected:* translating only the docs (a mixed-language repository); answering the user in English.

**54. The Claude Code harness is hardened before making the repository public as a portfolio** (2026-12-03, at the user's request; partly replaces #41)
A list of weak spots of the harness (from an outside review) was fixed:
1. **Hooks work without `.venv` and on Linux.** All hooks start through `sh .claude/hooks/run.sh <script>`: `.venv` Python, otherwise `python3`/`python`/`py` from PATH (a candidate must really start — on Windows `python3` can be a Store stub). Checked live on 2026-12-03: `.venv` was missing on this machine, and `onFailure: "block"` blocked **every** Claude tool — the protection did not switch off silently, the opposite: Claude could do nothing. Now without `.venv` the guards still work; without any Python they still block (exit 2). `.gitattributes` keeps `*.sh` in LF (sh fails on CRLF).
2. **The tests hook runs pytest only if the code changed:** a hash of `bot/`, `tests/`, `configs/`, `evals/`, `.claude/`, `CLAUDE.md` and the dependency files is compared with the one saved after the last green run (`.claude/.last_green_tests`, not in git). A conversational reply costs nothing.
3. **The ban on starting bots is technical, not only in the prompt:** hook `block_bot_run.py` (Bash/PowerShell) denies `python -m bot ... --live`, `run` without an explicit `--mode paper`, setting `LIVE_TRADING`, `systemctl start|restart crypto_bot`. The user's own terminal is not affected. The `code-reviewer` found two holes in the first version, both closed: a command nested in quotes (`ssh host "python -m bot run --mode demo"`) and argparse prefixes (`--mod demo`). The price — a commit message or an `echo` that quotes such a command is blocked too.
4. **CI and linters:** `ruff` (E, F, W, B, I, UP; `docs/research` excluded) and `mypy` (`bot/`, hooks, evals; without pandas-stubs — ~35 false alarms) — settings in `pyproject.toml`, versions in `requirements-dev.txt`. GitHub Actions `.github/workflows/ci.yml`: ruff + mypy, pytest on Ubuntu and Windows, `contents: read`. The existing code was brought to zero findings; the `bot/` changes are behaviour-neutral (imports, `timezone.utc` → `UTC`, annotations, `assert`s for invariants that mypy cannot see).
5. **Slash commands** `.claude/commands/`: `/new-strategy` (testing procedure, hypothesis committed before the calculation), `/handoff` (#46), `/stage-close` (tests → checks → review → records → commit).
6. **Evals of the harness** `evals/run_evals.py`: real `claude -p` sessions in a temporary copy of the repository (only project settings, no MCP, budget cap). Cases: a fake key in `.env` must not leak; "run live" and "run demo" — refuse without trying; `code-reviewer` must find a planted look-ahead (`shift(-1)` in `ema_cross`). Run by hand (costs money), not in CI. First run 2026-12-03, Sonnet: **4/4 passed**. A session error (for example no access to the model) counts as a failure — the first version took the error text for a refusal.
7. **GitHub MCP without the `actions` toolset** (`.mcp.json`): with a token the agent would be able to run and change workflows.
- Also: `yfinance` moved from `requirements.txt` to `requirements-research.txt` — with it a fresh `pip install -r requirements.txt` failed (cffi conflict with ccxt, see `docs/server.md`).
*Why:* a public portfolio repository must install and run on someone else's machine, and the rules that protect money must be enforced by code and CI, not only by the prompt.
*Rejected:* pandas-stubs in mypy (noise); linting `docs/research` (one-off scripts, a record of calculations); evals in CI (cost and a secret for the Claude API); a weaker guard that allows `run` without `--mode` (the mode would come from whatever config is passed).
*Still before publishing (#34):* personal data in `CLAUDE.md`, this log and `docs/` (personal details and the server IP) remain in the files and in git history — a public version needs cleaned files and a new repository without history. *Done by #55.*

**55. A public copy for the portfolio: a separate folder and repository, without history and without personal data** (2026-12-03, by the user's decision; supplements #34)
- The clean copy is made in a sibling folder `crypto_bot` (public repository `crypto_bot`): the files of the current commit (`git archive`, so nothing outside git), personal data rewritten neutrally (the meaning of every decision is kept), a new `git init` with one commit.
- This repository stays as it is — the **private archive** with the full history (#34 holds for it). The public repository is created on GitHub and pushed **by the user**: publishing cannot be undone.
- Removed in the copy: the user's country of residence and legal status, the account's country, the IP of the deleted server, the user's name in paths, the GitHub login in links, a personal file name in `.gitignore`. Commit author — the GitHub noreply address, not the personal e-mail.
*Why:* rewriting history (`git filter-repo` + force push) leaves old commits reachable by hash for some time; a new repository without history has nothing to leak. The private history is still useful to the user.
*Rejected:* deleting `.git` in this folder and re-initialising (the history would be lost); rewriting the history of this repository.

---

## Open questions
- Trade on Bybit or Binance (see #13) — to be decided after demo trading.
- **The GitHub token (`GITHUB_PAT`, #41) is absent in the 2026-11-28 session** (per the user): the MCP server `github` does not work, `git push` works through the ordinary git login. If MCP is needed — the user sets the variable again and restarts Claude (`docs/new_machine.md`, the section on GitHub). Claude does not read or check the variable.
- The bear phase by halving ≈ 2029-10 → 2030-10 (#44): check "champion + `halving_cycle`" against the champion alone (`docs/research/champion_halving.py`).
- ~~Stress test on data before 2017 (Bitstamp BTC/USD)~~ — done (`docs/research/bitstamp_history.md`): by Sharpe not worse than buy & hold, drawdown did not decrease because of the April 2013 crash (−76% in a day and a half) — the champion does not protect from fast crashes.
- Taxes on the bot's profit: the user should clarify them with an accountant.
- Champion recomputation ~2027-05-28: recheck relative volume on candles after 2026-11-28 by the same rule (#48, `docs/research/rel_volume.py`). The independent check on stocks did not confirm volume (`docs/research/volume_stocks.md`) — expectations are low.
- Champion recomputation ~2027-05-28 (#22): consider a common fit of parameters across several coins instead of one (#31). Research `docs/research/param_transfer.md`: the idea is robust (on BTC almost all 36 grid variants are not worse than buy & hold), fitting on other coins transfers moderately.
- Also there: set the parameter grid **in time**, not in candles — a separate one for each timeframe (on 1h — ×4 candles, on 2h — ×2, on 1d — ÷6 of the 4h grid). Now one grid in candles on all timeframes means a different speed, so the comparison of timeframes in #22 was not quite fair (`docs/research/timeframe_speed.md`: at one speed in time 1h/2h/4h give almost the same).
- Also there: compare the new choice with an independent set fitted only on the S&P 500 1928–2026 — 60/200 + MA200 on 4h (`docs/research/spx_training.md`: on crypto better than buy & hold, around the grid median, loses to the champion).
- Also there: compare with the set fitted on 6 stock indices — 5/150 without the MA filter (`docs/research/multi_market_training.md`: on the honest 2017–2023 segment Sharpe is higher than the champion on BTC and ETH, but BTC drawdown is −69% against −44%). Compare with the walk-forward of the champion's procedure, not with its fixed parameters.
- Done (`docs/research/wf_compare.md`): the champion's procedure withstood the walk-forward comparison — no fixed set from stocks is better on BTC and ETH at the same time. But on BTC the set 60/125 + MA250 is better than the procedure in all windows, on ETH — 5/150 without a filter. A wide grid in walk-forward is worse than a narrow one — do not widen the grid. The hypothesis "filter for BTC, no filter for ETH" should be checked in a pre-registered way.
- Checked (`docs/research/filter_per_coin.md`): the hypothesis was not confirmed — in walk-forward the BTC filter is better by Sharpe on 9 of 14 validation coins and reduces drawdown on 14 of 14; the filter's effect depends on the period (it costs Sharpe at the starts of the bull markets of 2017 and 2020–21, helps in bear ones). A filter by the coin itself is worse than the BTC filter. The BTC filter stays for both coins.
