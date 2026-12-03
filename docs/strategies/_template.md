# <Strategy name> (`<module_name>`)

**Status:** idea | testing | rejected | demo | live
**Code:** `bot/strategy/<module_name>.py`
**Created:** YYYY-MM-DD  **Updated:** YYYY-MM-DD

## Idea and hypothesis
Why should this strategy work? Which market feature does it exploit?

## Rules
- **Entry:** ...
- **Exit:** ...
- **Position size:** ...
- The signal is computed on the closed candle, the trade happens at the next candle's open.

## Parameters
| Parameter | Default value | Meaning | What was tried |
|---|---|---|---|
| | | | |

## Results
Full numbers are in `results/backtests.csv`. Only the main points here: the **test part** of the data, source binance, fees from the config.

| Coin | Timeframe | Return | Buy & hold | Max drawdown | Sharpe | Trades | Run |
|---|---|---|---|---|---|---|---|
| | | | | | | | `reports/runs/...` |

Check on Bybit data: ...

## Conclusions
- Where it works and why.
- Where it does not work and why.
- Risks: where it may break in the future.

## What to try next
- ...

## Change history
- YYYY-MM-DD: created.
