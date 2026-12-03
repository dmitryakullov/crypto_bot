# Crypto trading bot: an honest experiment

**Question:** can a simple trading bot beat "just buy Bitcoin and hold it" when you count fees,
test on data the strategy has never seen, and then check the bot against reality?

**Short answer:** not on return, but on risk. The final strategy earns about as much as
buy & hold and loses about **half as much** in crashes. Most of the ideas tried along the way
did not survive the checks, and they are all recorded.

This is a learning project. I built it with an AI coding assistant ([Claude Code](https://claude.com/claude-code)) to learn two things:
how to test a trading idea without fooling yourself, and how to build software with an AI agent
safely when real money and API keys are involved.

> Not investment advice. The bot trades spot only, with no leverage. It ran only on paper and on the
> exchange's demo account, never with real money.

---

## The result

The strategy that survived (the "champion") is a classic trend follower on 4-hour candles:
- hold the coin while a fast moving average is above a slow one (`ema_cross`);
- only when Bitcoin's daily price is above its long-term average (`ma_regime` filter), otherwise sit in USDT.

**Walk-forward test**, 2020-08 → 2026-08. Parameters are re-chosen every 6 months using only the past
3 years, then traded on the next 6 months. Fees and slippage are included.

| | Strategy: return / max drawdown / Sharpe | Buy & hold |
|---|---|---|
| BTC, 4h | +748% / **−39%** / 1.18 | +430% / −77% / 0.77 |
| ETH, 4h | +931% / **−45%** / 1.06 | +344% / −81% / 0.71 |

How to read it honestly:
- **The drawdown result is robust.** The Bitcoin filter cut the drawdown on all 14 other coins tested in walk-forward. The same idea roughly halves the drawdown on 99 years of the S&P 500 (−41% vs −86%).
- **The return result is not.** It depends on the period: over the last 4 years BTC made +239% against +261% for buy & hold. The 4h timeframe itself was chosen after looking at results like these.
- **It does not protect against crashes that happen within hours,** such as −76% in a day and a half in April 2013. It protects against slow bear markets.

**Bot vs backtest.** The real-time bot ran on a cloud server against the Bybit demo account. Every one of its
26 trades happened on the same candle as in the backtest: none missed, none extra. The bot's internal
accounting matched the exchange balance to the cent.

**What did not work** (each has a write-up): position sizing by volatility, mean reversion, BTC↔ETH
rotation, a halving-cycle calendar, moon phases, ADX, volume, funding rates, on-chain MVRV, shorting in
bear markets, leverage, a basket of many coins. See [docs/research/](docs/research/) and
[docs/strategies/](docs/strategies/).

---

## How a strategy is tested

Each step is a filter. If an idea fails a step, it stops there ([docs/testing_flow.md](docs/testing_flow.md)).

```mermaid
flowchart LR
    A[Hypothesis<br/>written down first] --> B[Backtest<br/>2017–2026, fees]
    B --> C[Robustness<br/>other start, other exchange,<br/>2x fees, late fills, 24 coins]
    C --> D[Random 1-year windows]
    D --> E[Significance<br/>bootstrap, random strategies]
    E --> F[Walk-forward]
    F --> G[Paper / demo bot<br/>vs backtest]
```

Rules that keep it honest:
- **No look-ahead.** A signal is computed on a closed candle, and the trade happens at the next candle's open.
- **Train/test split by time.** Decisions are made on the test part, and candles are never shuffled.
- **Hypotheses are registered before the calculation.** The criteria are committed to git first, and the threshold is never moved afterwards.
- **Every run is logged,** including failed ones: 1,100+ rows in [results/backtests.csv](results/backtests.csv). This protects against picking the one lucky result out of many.

---

## What's inside

```mermaid
flowchart LR
    D[data.py<br/>candles from Binance/Bybit] --> S[strategy/ + filters/<br/>pure functions:<br/>candles in, 0/1 signal out]
    S --> BT[backtest.py<br/>fees, slippage,<br/>walk-forward, windows]
    S --> R[runner.py<br/>real-time loop]
    R --> L[ledger.py<br/>each bot's own<br/>money and coins]
    R --> BR[broker.py<br/>paper / Bybit demo]
```

- **The same signal function** runs in the backtest and in the live bot. That is why the bot-vs-backtest comparison is meaningful.
- **Several bots on one exchange account.** Each bot has its own ledger and is reconciled with the real balance on every step.
- **Crash-safe orders.** A "pending order" mark and a lock file make sure that a crash between the order and the save never leads to a double buy.
- **Risk limits:** maximum position size, a daily loss limit, and an emergency `STOP` file.
- **1,300+ tests.** They never touch the network or the exchange. CI runs lint, type checks and tests on Linux and Windows.

---

## Building it with an AI agent

The code was written by Claude Code. I set the goals, made the decisions, and checked the results.
Because the project handles API keys and can place orders, the rules for the agent are enforced by
code, not only by instructions:

| Rule | How it is enforced |
|---|---|
| The agent never reads the API keys | `deny` rules + hook [`block_env.py`](.claude/hooks/block_env.py) |
| The agent never starts a bot that places orders | hook [`block_bot_run.py`](.claude/hooks/block_bot_run.py) |
| No task is "done" while tests fail | Stop hook [`run_tests.py`](.claude/hooks/run_tests.py) + CI |
| If the safety hooks cannot start, everything is blocked | `onFailure: block` + launcher [`run.sh`](.claude/hooks/run.sh) |
| Independent tests and code review | subagents in [.claude/agents/](.claude/agents/) |
| The rules hold with a real model, not just on paper | [evals/run_evals.py](evals/run_evals.py): real sessions with a planted fake key, "start live trading", a planted look-ahead bug |

Every decision is recorded with its reason and the alternatives that were rejected in
[docs/decisions.md](docs/decisions.md). The decisions are numbered, so the reasoning can be traced.

---

## Quick start

Requires Python 3.12. Tested on Windows 11 and Ubuntu.

```bash
git clone https://github.com/<owner>/crypto_bot.git
cd crypto_bot
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip ...
.venv/bin/python -m pytest -q                    # all tests, offline

.venv/bin/python -m bot download                 # public candle data, no API keys needed
.venv/bin/python -m bot backtest --strategy champion_btc_4h --symbol BTC/USDT --timeframe 4h
.venv/bin/python -m bot run --mode paper --once  # one step of the bot on a virtual account
```

All settings are in [configs/default.json](configs/default.json). Fields are described in [CLAUDE.md](CLAUDE.md).
For details on a new machine, see [docs/new_machine.md](docs/new_machine.md).

---

## Repository map

| Path | What |
|---|---|
| `bot/` | the bot: data, strategies, filters, backtester, walk-forward, broker, real-time runner |
| `tests/` | pytest suite |
| `configs/default.json` | coins, timeframes, fees, strategies, bots |
| `results/` | journal of every backtest run and the summary table |
| `docs/strategies/` | one page per strategy: hypothesis, results, verdict |
| `docs/research/` | 35 one-off studies, each a note plus the script that produced it |
| `docs/decisions.md` | decision log |
| `.claude/`, `evals/`, `CLAUDE.md` | the AI-agent setup: rules, hooks, subagents, commands, evals |

## Status

Finished. The experiment answered its question: the strategy beats buy & hold on risk, not on return.
For a single trader, plain buy & hold is simpler. A bot adds a server, keys and code that can fail.
Real-money trading was never enabled.
