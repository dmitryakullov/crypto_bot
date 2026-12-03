# Crypto trading bot (experiment)

## About the project
- A learning experiment: the user is learning vibe coding and is trying to build a trading bot for cryptocurrencies.
- Exchange: **Bybit.com** (global). On the exchange the bot trades **spot only**; in history-based research anything may be tried — futures, short, leverage (decision #51).
- Goal: a bot that, on history and in demo mode, honestly beats simple buy & hold of BTC. If it does not beat it, that is also a result.
- OS: Windows 11, shell: PowerShell.

## Current state (update when the champion or the stage changes)
- **Champion** (decision #22): `ema_cross` + `ma_regime` filter on **4h**. In the config: `champion_btc_4h` (20/150 + MA150), `champion_eth_4h` (10/150 + MA200). Parameters are recomputed every 182 days on the last 1095 days (the `walkforward` command), next recomputation ~2027-05-28.
- The only honest evaluation of the champion is walk-forward (`docs/strategies/regime_filters.md`). A backtest with the current parameters over the whole history is in-sample: the parameters were chosen on 2023–2026.
- **Stages:** 1–4 are done. Stage 5 (real-time bots, decisions #23, #25): `paper` and `demo` work. The `champion` bot (1000 USDT, BTC and ETH 4h) traded on Bybit Demo from 2026-11-27, stopped by the user on 2026-11-27 (decision #29); **since 2026-11-28 23:26 UTC it runs again — on the server** (service `crypto_bot`, the ledger was moved). **Do not run the demo bot at home** (two copies of one ledger). Several bots on one account — each has its own ledger. Three strategies of a different type were checked (#21): volatility-based position size (`vol_target`, #35–36), mean reversion (`bb_reversion`, #37), BTC↔ETH rotation (`rotation`, #38, #40) — none is better than the champion and none improves it in a blend (#39). A multi-coin champion portfolio is worse than BTC + ETH — the demo stays on BTC + ETH (#47). ADX rejected; relative volume at entry — recheck on new candles at the recomputation ~2027-05 (#48). The halving filter on top of the champion was not accepted (#44, recheck ~2029-10 → 2030-10); moon and eclipses — no effect (`docs/research/`). **Now (#49):** the demo bot runs on a Hetzner server in Helsinki (login `ssh -i ~/.ssh/crypto_bot_server bot@<server-ip>`, Bybit only; instructions and check commands — `docs/server.md`). The main goal of the demo is the bot-vs-backtest comparison on the same candles. Next to `champion` on the same account run `champion_alts` (champion parameters on SOL, XRP 4h) and `fast_test` (15m, many trades) — **only a check of the bot's mechanics**, not of strategies (#50). Hypotheses on history are exhausted: the list from #21 and dozens of filters were rejected (`docs/research/`). **The experiment is finished (#52):** the `compare` check on 2026-11-30 — all 26 `fast_test` trades matched the backtest, the ledger is exact; **the server was deleted on 2026-11-30**, there are no demo bots anywhere now (do not run them at home: the ledger in `state/demo/` is outdated). ML, Telegram, `live` and the ~2027-05 recomputation are not done until the user decides to come back.

## Where things are recorded (so nothing gets lost between chats)
| What | Where |
|---|---|
| Decisions from discussions: what was decided, why, what was rejected | `docs/decisions.md` (included below, read automatically) |
| Strategy testing procedure (steps 0–7, commands, where things are recorded) | `docs/testing_flow.md` — check every new strategy by it; update the file when the procedure changes |
| What to do before real money (security, live, server, key) | `docs/live_checklist.md` — do not enable `live` until all items are done (decision #27) |
| The project on a new computer after `git clone` (environment, candles, `.env`, moving `state/`) | `docs/new_machine.md`; update when the installation or folders outside git change |
| Demo bot server (Hetzner, systemd, SSH, update, moving `state/`) | `docs/server.md`, service file `deploy/crypto_bot.service` (decision #49) |
| One-off market research, not strategies (for example the daily rhythm of volatility) | `docs/research/<topic>.md` + script `<topic>.py` next to it (run from the project root) |
| Working rules, stack, structure, security | this file `CLAUDE.md` |
| Parameters (coins, timeframes, fees, risk) | `configs/default.json` |
| Subagent roles (`test-writer`, `code-reviewer`, `strategy-researcher`) | `.claude/agents/*.md`; when to use them — section "When to use subagents" below |
| Automatic checks | `.claude/settings.json` (hooks, launcher `.claude/hooks/run.sh`); CI `.github/workflows/ci.yml` (ruff, mypy, pytest on Windows and Linux); linter settings `pyproject.toml` (decision #54) |
| Slash commands `/new-strategy`, `/handoff`, `/stage-close` | `.claude/commands/*.md` (decision #54) |
| Evals of the harness itself (does Claude keep the rules: secrets, bot runs, review) | `evals/run_evals.py`, run by hand, costs money (decision #54) |
| Connecting Claude to GitHub (MCP server `github`, token — variable `GITHUB_PAT`) | `.mcp.json` (decision #41); installation — `docs/new_machine.md` item 7 |
| Handoff between chats: where we are now, the hypothesis queue, how we work | `docs/next_chat.md` (included below, read automatically; decision #46) |

**Rule:** when a decision is made in a discussion with the user, in the same reply:
1. add an entry to the end of `docs/decisions.md` (next number, date, decision, why, what was rejected). If the decision changes an old one, do not delete the old one, mark it "replaced by #N";
2. if the decision changes the working rules — update `CLAUDE.md`, if a parameter — the config;
3. tell the user in one line what was recorded and where.

Do not record minor technical implementation details in the log: the code and git history are for that.

**Handoff rule between chats (decision #46):** when the user asks "make a prompt for the next chat" (or similar: "the context is running out", "hand over to a new chat"), update `docs/next_chat.md`: where we are now, what was done and decided in this chat, the hypothesis queue, the next decision number, working notes; set the "Updated" date, commit, and briefly show the user what changed. At the start of a new chat this file is already loaded (included below) — start from the section "How to start a new chat".

@docs/decisions.md

@docs/next_chat.md

## Communication
- Answer the user **in Russian**, simply and clearly: the user is learning. Briefly explain what new code does and why.
- Everything written to the repository — docs, research notes, code comments, docstrings, user-facing messages, commit messages — is **in English**.
- Before big changes, briefly describe the plan. Work in small steps, check each step by running it.
- Comments, docstrings and messages in code are in English. Variable and function names are in English too.

## Stack
- Python 3.12, virtual environment `.venv` in the project root.
- `ccxt` for working with the exchange, `pandas` / `numpy` for data, `matplotlib` or `plotly` for charts, `python-dotenv` for settings, `pytest` for tests.
- Dependencies are in `requirements.txt` (bot and tests), `requirements-dev.txt` (ruff, mypy), `requirements-research.txt` (`yfinance`, research only; separate because of a `cffi` conflict with `ccxt`). Add a new library only when really needed.

## Planned structure
```
bot/
  config.py      # loading configs/*.json and .env, validating values
  data.py        # downloading and caching candles (OHLCV)
  strategy/      # strategies: candles in, signals out
  backtest.py    # backtester with fees and slippage
  risk.py        # risk limits, position size
  broker.py      # ccxt wrapper: paper / demo / live
  runner.py      # main real-time bot loop
  notify.py      # notifications (Telegram, later)
configs/
  default.json   # main config (in git)
data/            # downloaded candles (not in git)
  bybit/         #   exchange folder
    1h/ 4h/ 1d/  #     a folder per timeframe
      BTC-USDT.csv  #    a file per coin
reports/runs/    # details of every run: params.json, trades.csv, equity.png (not in git)
results/
  backtests.csv  # journal of ALL runs, one row per backtest (in git, written automatically)
  summary.md     # summary strategy × coin × timeframe (python -m bot report)
docs/
  decisions.md   # decision log
  strategies/    # passport of every strategy: <name>.md, template _template.md
configs/experiments/  # experiment sets (config copies)
tests/
```

### Strategy bookkeeping (decision #15 in docs/decisions.md)
- A new strategy is immediately two files: code `bot/strategy/<name>.py` and passport `docs/strategies/<name>.md` from the template `_template.md`.
- Every backtest automatically appends a row to `results/backtests.csv`. Do not delete or edit rows by hand, even for failed runs.
- After a series of runs, update the status and the "Conclusions" section in the passport and rebuild `results/summary.md`.
- Make strategy decisions on the **test** part of the data, not on the train part.
- In a new chat, to understand the state of the strategies, first read `results/summary.md` and the passports, not the whole `backtests.csv`.

## Configuration
- All settings (except secrets) are in `configs/*.json`. Main file: `configs/default.json`. For experiments you can make copies (`configs/experiment_xxx.json`) and run with the `--config` flag.
- Secrets (API keys, Telegram token) are stored only in `.env`, never in JSON.
- JSON has no comments, so the fields are described here. When adding a new field to the config, add it to this list.
- `config.py` validates the config on load and fails with a clear error if a field is missing or a value is invalid.

| Field | Meaning |
|---|---|
| `exchange.id` | exchange for ccxt (`bybit`) |
| `exchange.market_type` | `spot` only |
| `quote_currency` | the bot's "money", capital is counted in it (`USDT`) |
| `symbols` | coins for backtests |
| `validation_symbols` | coins only for checking a strategy, not for fitting and trading (decisions #24, #31); downloaded with `download --validation`, checked with the `--validation` flag |
| `timeframes` | candle timeframes for backtests (`1h`, `4h`, `1d`, ...) |
| `history.sources` | which exchanges to download candles from (`binance`, `bybit`). Each into its own folder `data/<exchange>/` |
| `history.start` / `history.end` | history period (`end: null` means until today). If the exchange has no data from that date, it returns from the first available |
| `backtest.data_source` | which exchange's data to run the backtest on (must be in `history.sources`) |
| `backtest.initial_capital` | starting capital in `quote_currency` |
| `backtest.fee_rate` | fee per trade (0.001 = 0.1%) |
| `backtest.slippage_rate` | slippage (0.0005 = 0.05%) |
| `backtest.train_ratio` | share of history for fitting parameters, the rest goes to testing |
| `backtest.benchmark` | what we compare with (`buy_and_hold`) |
| `strategies[]` | list of strategies: `name` (module name in `bot/strategy/`), `enabled`, `params`; optional `id` (unique variant name), `filter` ({name, params} — regime filter from `bot/filters/`), `sizing` ({name, params} — position-size layer from `bot/sizing/`, share 0..1; common parameter `rebalance_threshold`, default 0.10; backtest only, forbidden in `runtime.bots` — decision #35), `grid` (parameter grid for walkforward, keys `fast` or `filter.period`; `sizing.*` is not part of the grid) |
| `rotations` | rotation variants of two coins (decision #38), backtest only, command `rotation`: `id` (must not coincide with strategies), `enabled`, `assets` (two coins against `quote_currency`, the first is the base one, its buy & hold goes in the journal), `lookback_days`, `cash_filter` (exit to USDT if the leader falls), optional `direct_switch` (switch coins in one trade through a cross pair, default true). Bots cannot reference them |
| `risk.max_position_pct` | maximum share of capital in one position (not used in the backtest, which uses 100%) |
| `risk.daily_loss_limit_pct` | daily loss as a share of capital at the start of the UTC day, after which buying is forbidden until the end of the day |
| `risk.stop_file` | if this file exists, the bot does nothing (emergency stop) |
| `runtime.mode` | real-time mode: `paper` or `demo` (`live` is forbidden in the config) |
| `runtime.bots` | list of bots (decision #25): `name`, `capital_usdt` (own starting capital), `pairs` (list of {`strategy` (id), `symbol`, `timeframe`}; within a bot a coin appears once, different bots may trade the same coin), optional `max_position_pct` and `enabled`. Each bot has its own ledger (`state/<mode>/<name>/ledger.json`) and logs (`logs/<mode>/<name>/`). The paper account at creation = sum of capitals |
| `runtime.extra_symbols` | coins that **only bots** (paper/demo) may trade, not backtests and not `download` (decision #50); currently SOL/USDT, XRP/USDT. Optional |
| `runtime.poll_seconds` | how often the bot checks the market in the loop (`run` without `--once`); 60 s — because of the 15m bot (#50) |

### Coins
- Use only liquid coins: **BTC/USDT** (main) and **ETH/USDT** (check that the strategy is not fitted to one coin).
- Do not use small coins and memecoins. SOL and XRP may be added later as an experiment.

## Stages
1. Skeleton: `.venv`, `requirements.txt`, `.gitignore`, git.
2. Data: loader of historical candles from Bybit (public API, no keys), disk cache.
3. Backtester and the first simple strategy (trend following), comparison with buy & hold. Together with it — the run journal `results/backtests.csv`, details in `reports/runs/`, the `python -m bot report` command and strategy passports.
4. Improvements:
   - parameter fitting with walk-forward and random 1-year windows (decision #18);
   - market regime filters (decision #19): main — daily BTC above its 200-day average; for comparison — the halving cycle phase (marked "small sample");
   - then ML if desired.
5. Real-time demo trading: `paper` mode (virtual account on real prices) and `demo` mode (Demo Trading on Bybit).
6. Real trading `live`: started only by the user.

**Futures, short and leverage** (decisions #30, #51): **allowed in history research** — scripts in `docs/research/`, with own calculation functions next to the script. Into the bot (`broker`, `runner`, `ledger`, `risk`, `runtime.bots`) — only by a separate decision of the user.

### Data (`bot/data.py`) and known limitations
- **Binance** (main source for backtests): BTC/USDT and ETH/USDT from 2017-08-17. There are gaps in 2017–2019, caused by exchange maintenance (the biggest — 33 hours on 2018-02-08). On 1d there are no gaps, on 4h there are 8, on 1h — 28. From 2020 there are no gaps.
- **Bybit** (where we trade): spot from 2021-07-05. In the first months volumes are very small, so it is better to compare and test from 2022.
- Binance vs Bybit comparison since 2022: close prices differ by 0.01% on average (99% of candles by less than 0.05–0.08%), return correlation 0.999+. Volume on Binance is about 3 times larger, so in strategies use only relative volume. Candle wicks sometimes differ a lot (up to 3–10% on rare "spikes"), so strategies with stop-losses must also be tested on Bybit data.
- Gaps in the middle of the cache are not backfilled, they are only shown in `gaps`. A backtest must check for gaps (`find_gaps`) and warn about them.
- "Candle is closed" is determined by the computer clock. For a real-time bot use the exchange time or add a margin of a few seconds.

## Security rules (mandatory)
- **API keys** are stored only in `.env`, which the user fills in by themselves. Do not read, print or log the contents of `.env` and of the keys. The repository holds only `.env.example` with empty values.
- The ban on reading `.env` is enforced technically (decision #28): deny rules in `.claude/settings.json` and the hook `.claude/hooks/block_env.py`. Do not bypass it (with scripts, assembling the name from parts, etc.). To check the keys, run `python -m bot demo-check`.
- `.env`, `data/`, `reports/`, `logs/` and `.venv/` are always in `.gitignore`.
- This repository is the **public** portfolio copy (decision #55): no git history and no personal data. Do not add personal data (country, legal status, names, e-mails, IP addresses) to it. The full history is kept in a private archive (#34). `git push` only at the user's request.
- GitHub (decision #41): Claude works through `gh` and the MCP `github`. Creating PRs, issues, comments and changing repository settings — only at the user's request. Do not read or print the `GITHUB_PAT` token (`gh auth token`, `$env:GITHUB_PAT`, etc.); in `.mcp.json` only the reference `${GITHUB_PAT}`.
- **Claude never runs the bot in `live` mode and never sends real orders.** Claude may run only `backtest`, `paper` and `demo`.
- The default mode is `paper`. In the config `runtime.mode` allows only `paper` and `demo`. `live` mode is enabled only if `LIVE_TRADING=yes` is set in `.env` and the `--live` launch flag is given at the same time, and at start the bot prints a warning.
- The real-time bot (`paper`, `demo`, `live`) is spot only: no leverage, futures or margin until the user separately decides otherwise. In history research futures, short and leverage are allowed (#51) — that is a calculation, there are no orders. **There is never any withdrawal of funds in the code.**
- The user is recommended to use an API key **without withdrawal rights** and with IP binding.
- `risk.py` must have: maximum position size, daily loss limit (after it the bot stops) and an emergency stop (the `STOP` file or a command).

## Honest backtest
- Always account for the fee (Bybit spot ~0.1% per trade, check the current one) and slippage.
- No peeking into the future: the signal is computed on a closed candle, the trade happens at the price of the next candle.
- Split the data into train (first 70% by time) and test (last 30%). Fit parameters only on train. Never shuffle candles.
- In the backtest the position is 100% of capital (decision #16), start from 2017-08-17 (#17). The report includes a breakdown by calendar years with buy & hold for each year (#18).
- Every report compares the strategy with buy & hold. Metrics: return, maximum drawdown, Sharpe, number of trades, share of profitable trades.

## Definition of Done (a task is done only if)
1. New or changed logic is covered by tests in `tests/` (`test_<module>.py`). Minimum: a normal case, a boundary case, and an error or invalid input.
2. Tests do not go to the network or to the exchange. Test data are small tables created right in the test, or files in `tests/fixtures/`.
3. `pytest` passes completely (all tests green). Do not delete or skip (`skip`) failing tests to get green: fix the code or, if a test is outdated, explain to the user why the test changes.
4. The changed command is run manually and works (for example `python -m bot`).
5. The user is briefly told what was done and what was checked.

### Who writes tests
- **Subagent `test-writer`** (`.claude/agents/test-writer.md`, model Sonnet) writes tests for new or noticeably changed modules: `data`, `backtest`, `risk`, `broker`, strategies. Give it: which module, which functions and what they must do (the contract), without retelling the implementation.
- **You yourself (the main model)** write tests for small changes: one config field, a one-line fix, a rename.
- After the subagent's work: check `git diff --stat` that it changed only `tests/`; read its report; if it found a bug, fix the code, not the test; then run `pytest` yourself.
- Do not use Haiku for tests: tests of financial logic must catch subtle errors.

### When to use subagents (decision #26)
The goal is to save the main chat's context: in it — discussions, decisions and short summaries.
- **Through a subagent:** big and "noisy" tasks with a clear result:
  - running a strategy through `docs/testing_flow.md` — `strategy-researcher` (`.claude/agents/strategy-researcher.md`, Sonnet; does not change code, does not run bots);
  - tests — `test-writer`, review — `code-reviewer`;
  - broad search through code or library documentation.
- **In the main chat:** discussions and decisions with the user, small changes (a few lines, one function), analysing results and choosing the next step, everything that needs the user's answer.
- **Keep the downsides of subagents in mind:**
  - each starts "from scratch" and re-reads the code — on small tasks this is **more expensive**, not cheaper;
  - while a subagent works you cannot discuss with it along the way — so the task must be formulated fully in advance (what to check, which parameters, what to return), and debatable forks must be resolved before launch.
- Check the subagent's result (`git diff --stat`, numbers selectively), do not take it on faith. Record decisions in `docs/decisions.md` in the main chat.

### Code review
- **Subagent `code-reviewer`** (`.claude/agents/code-reviewer.md`, model Sonnet, read-only) looks at changes before commit.
- Call it: at the end of every stage; **always** for changes in `broker`, `runner`, `ledger`, `risk`, `config` and `.claude/` (money and security are there). Not needed for small changes.
- The reviewer may prove findings with short scripts via stdin (no file writes and no network); every finding has a confidence label (decision #33).
- Fix findings labelled `critical` and `important` before commit. Findings labelled `minor` may be left unfixed, but tell the user.
- If the reviewer was wrong (a finding is not confirmed by the code), explain to the user why and do not fix.
- Order at the end of a stage: code → tests (`test-writer`) → `pytest` → review (`code-reviewer`) → fixes → commit.

This is backed by a hook: at the end of every Claude reply `pytest` is run automatically (`.claude/hooks/run_tests.py`) — but only if `bot/`, `tests/`, `configs/`, `evals/`, `.claude/`, `CLAUDE.md` or the dependency files changed since the last green run. If the tests fail, the hook does not let the reply finish until they are fixed. CI (`.github/workflows/ci.yml`) checks every push independently of Claude: `ruff check .`, `mypy`, `pytest` (decision #54).

### Hooks (decisions #28, #54)
- All hooks start through `sh .claude/hooks/run.sh <script>`: `.venv` Python if it exists, otherwise Python from PATH, so they work on a fresh clone and on Linux. No Python at all — the guards block every tool (fail closed).
- `block_env.py` — no access to `.env` (Read/Edit/Write/Grep/Glob/NotebookEdit/Bash/PowerShell).
- `block_bot_run.py` — Claude cannot start a bot that places orders: `python -m bot ... --live`, `run` without an explicit `--mode paper`, setting `LIVE_TRADING`, `systemctl start|restart crypto_bot`. Commands nested in quotes (`ssh host "..."`, `bash -c '...'`) and argparse prefixes (`--mod demo`, `--liv`) are caught too. Paper runs, `status`, `compare`, `demo-check` are allowed.
- Both guards check the whole command text, so a command that only *mentions* `.env` or `run --mode demo` (for example in a heredoc) is blocked too — write such text with Edit/Write instead.
- Protection against accidents, not against deliberate bypass. Their behaviour together with the model is checked by `evals/run_evals.py`.

## Code style
- Simple and short modules, no unnecessary abstractions.
- Write strategies as pure functions (candles in, signals out), so that the same code works in the backtest and live.
- Tests for the logic of strategies, risk and the backtester (`pytest`).

## Commands (to be extended)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest                 # all tests
ruff check .           # linter (pyproject.toml; docs/research is excluded)
mypy                   # types (bot/, .claude/hooks/, evals/)
python evals/run_evals.py --model sonnet   # harness evals: real Claude sessions in a temp copy, costs money; --case NAME
python -m bot          # check the config (you can pass --config configs/other.json)
python -m bot download # download/top up candles into data/ (public data, no keys)
python -m bot backtest # all enabled strategies × coins × timeframes, writes to the journal
python -m bot backtest --strategy ema_cross --symbol BTC/USDT --timeframe 4h --source bybit --start 2022-01-01
python -m bot backtest --no-save   # run without writing to the journal (for debugging)
python -m bot backtest --strategy champion_btc_4h --timeframe 4h --validation --no-plot   # without equity.png: ~3 times faster on many coins (and for walkforward)
python -m bot report   # rebuild results/summary.md
python -m bot windows --strategy ema_cross --timeframe 4h --part test   # random windows (journal results/windows.csv)
python -m bot rotation --strategy rotation_90_cash --timeframe 1d       # rotation of two coins (section rotations, #38)
python -m bot combo --strategy bb_reversion_ma200 --symbol BTC/USDT --timeframe 1d   # step 5a: correlation with the champion and 50/50 blend (results/combos.csv, #39)
python -m bot run --mode paper --once   # one step of all enabled bots (can be run often: a candle is processed once)
python -m bot run --mode paper          # bots in a loop; stop: Ctrl+C, file STOP (all) or STOP.<name> (one bot)
python -m bot run --mode paper --bot champion   # only one bot
python -m bot status --mode paper       # per bot: capital, own money and coins, signals, trades; reconciliation
python -m bot demo-check                # check the Bybit Demo keys (reads the balance only)
python -m bot compare --mode demo       # bot-vs-backtest comparison on the same candles (logs + cache, no network); --bot, --start YYYY-MM-DD
# python -m bot run --mode demo        — demo bot with orders on the exchange: started by the USER
```
- Without activating the environment: `.\.venv\Scripts\python.exe -m pytest`.
- Do not run `pip install --upgrade pip` inside `.venv`: on this machine the antivirus blocks files and pip breaks. If it breaks anyway, delete `.venv` and recreate it.
- Versions in `requirements.txt` are pinned. Install a new library and immediately add it there with a version.
