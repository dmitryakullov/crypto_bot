"""Entry point: python -m bot [--config path] [command]

Commands:
  check     validate the config and show a short summary (default)
  download  download or top up historical candles for all coins and timeframes from the config
  backtest  run strategies over the history (filters: --strategy, --symbol, --timeframe,
            --source, --start, --end; --no-save - do not write to the journal;
            --no-plot - do not draw equity.png, also works for walkforward)
  report    rebuild the results/summary.md summary from the run journal
  windows   random windows (--window-days, --count, --seed, --part all|test), the same filters
            as backtest; journal results/windows.csv
  walkforward  parameter selection over the strategy's grid with a rolling shift (--train-days,
            --test-days, --metric); journal results/walkforward.csv
  rotation  rotation of two coins by relative strength (section rotations, decision #38): the same
            filters and stress flags as backtest, plus --via-usdt; --validation - BTC<->each
            validation coin
  combo     step 5a: correlation of a strategy (or rotation) with the champion bot and a 50/50 blend
            (--strategy, --symbol, --timeframe, --bot); journal results/combos.csv
  significance  Sharpe bootstrap and comparison with random strategies (--part, --count,
            --block-days, --random-count); journal results/significance.csv
  run       bots in real time (runtime.bots): --mode paper|demo, --bot <name>, --once
  status    for each bot: equity, own cash and coins, signals, trades; reconciliation with the account
  demo-check  check the Bybit Demo Trading keys (only reads the balance)
"""

import argparse
import sys
from datetime import UTC

from bot.config import DEFAULT_CONFIG_PATH, ConfigError, load_config


def cmd_check(config: dict) -> int:
    from bot.config import strategy_id
    enabled = [strategy_id(s) for s in config["strategies"] if s["enabled"]]
    print("Config is OK.")
    print(f"  Exchange:   {config['exchange']['id']} ({config['exchange']['market_type']})")
    print(f"  Coins:      {', '.join(config['symbols'])}")
    print(f"  Timeframes: {', '.join(config['timeframes'])}")
    print(f"  History:    from {config['history']['start']} to {config['history']['end'] or 'today'}"
          f" ({', '.join(config['history']['sources'])})")
    print(f"  Backtest:   {config['backtest']['data_source']}")
    print(f"  Strategies: {', '.join(enabled) or 'none enabled'}")
    print(f"  Mode:       {config['runtime']['mode']}")
    return 0


def cmd_download(config: dict, args=None) -> int:
    """Candles of all coins and timeframes. With --validation - the validation coins (validation_symbols)
    only from the backtest exchange (backtest.data_source)."""
    from bot.data import create_exchange, update_cache

    history = config["history"]
    failed = 0
    validation = bool(args and getattr(args, "validation", False))
    sources = [config["backtest"]["data_source"]] if validation else history["sources"]
    symbols = config.get("validation_symbols", []) if validation else config["symbols"]
    if not symbols:
        print("The coin list is empty (validation_symbols in the config)")
        return 1

    for exchange_id in sources:
        try:
            exchange = create_exchange(exchange_id)
        except Exception as e:
            failed += 1
            print(f"[{exchange_id}] ERROR creating the exchange: {type(e).__name__}: {e}")
            continue
        for symbol in symbols:
            for timeframe in config["timeframes"]:
                print(f"[{exchange_id}] {symbol} {timeframe}: downloading...", flush=True)
                try:
                    stats = update_cache(exchange, exchange_id, symbol, timeframe,
                                         history["start"], history["end"])
                except Exception as e:
                    failed += 1
                    print(f"  ERROR: {type(e).__name__}: {e}")
                    continue
                if stats["rows"] == 0:
                    print("  no data")
                    continue
                print(f"  candles: {stats['rows']} (new: {stats['new_rows']}), "
                      f"from {stats['first']} to {stats['last']}")
                if stats["gaps"]:
                    missing = sum(n for _, n in stats["gaps"])
                    print(f"  gaps: {len(stats['gaps'])} (total missing candles: {missing})")
                print(f"  file: {stats['path']}")

    if failed:
        print(f"Done with errors: {failed} not downloaded.")
        return 1
    print("Done.")
    return 0


def _pct(value: float) -> str:
    return f"{value:+.1f}%"


def print_result(result, meta: dict) -> None:
    seg_names = {"full": "full period", "train": "train", "test": "test"}
    full = result.segments["full"]
    print(f"\n=== {meta['strategy']} ({meta['label']}) | {meta['symbol']} {meta['timeframe']} | "
          f"{meta['data_source']} | {full['start']:%Y-%m-%d} → {full['end']:%Y-%m-%d} ===")
    print(f"{'':13}{'Return':>10}{'B&H':>10}{'Annual':>9}{'Drawdown':>10}{'B&H DD':>10}"
          f"{'Sharpe':>8}{'B&H Sh.':>8}{'Trades':>8}{'Win rate':>8}{'In pos.':>8}")
    for key in ("full", "train", "test"):
        m = result.segments[key]
        print(f"{seg_names[key]:13}{_pct(m['return_pct']):>10}{_pct(m['buy_hold_pct']):>10}"
              f"{_pct(m['cagr_pct']):>9}{m['max_dd_pct']:>9.1f}%{m['bh_max_dd_pct']:>9.1f}%"
              f"{m['sharpe']:>8.2f}{m['bh_sharpe']:>8.2f}{m['n_trades']:>8}"
              f"{m['win_rate_pct']:>7.0f}%{m['exposure_pct']:>7.0f}%")
    print(f"Test part starts {result.split_time:%Y-%m-%d}.")
    print("By year (strategy / buy & hold):")
    cells = [f"{y['year']}: {_pct(y['return_pct'])} / {_pct(y['buy_hold_pct'])}" for y in result.years]
    for i in range(0, len(cells), 4):
        print("  " + "   ".join(cells[i:i + 4]))
    if result.simulation.open_trade:
        t = result.simulation.open_trade
        print(f"Open position at the end of the data: entry {t['entry_time']:%Y-%m-%d %H:%M} "
              f"at {t['entry_price']:.2f}")


def cmd_backtest(config: dict, args) -> int:
    from bot.runs import save_run

    failed = 0
    try:
        runs = list(_iter_backtests(config, args))
    except ValueError as e:
        print(e)
        return 1
    for item in runs:
        if "error" in item:
            failed += 1
            print(f"\n{item['name']}: ERROR: {item['error']}")
            continue
        result, meta, gaps = item["result"], item["meta"], item["gaps"]
        print_result(result, meta)
        if gaps:
            print(f"Warning: the data has {len(gaps)} gaps "
                  f"({sum(n for _, n in gaps)} candles). A signal before a gap "
                  f"is executed at the price of the first candle after it.")
        if result.sizing_weights is not None:
            print(f"Total orders (with add-on buys and partial sells): "
                  f"{result.simulation.orders}; 'In pos.' is the average share of capital in the coin.")
        if not args.no_save:
            try:
                run_dir = save_run(result, meta, plot=not getattr(args, "no_plot", False))
            except (OSError, ValueError) as e:
                failed += 1
                print(f"ERROR writing to the journal: {e}")
                continue
            print(f"Saved: {run_dir}")

    if not args.no_save:
        from bot.runs import write_summary
        print(f"\nSummary updated: {write_summary()}")
    return 1 if failed else 0


def _iter_backtests(config: dict, args):
    """Runs the selected strategies x coins x timeframes. For each combination yields
    {"result", "meta", "gaps"} or {"name", "error"}. Unknown --strategy -> ValueError."""
    from bot.backtest import run_backtest
    from bot.config import strategy_id
    from bot.data import find_gaps, load_candles
    from bot.filters import filter_label
    from bot.sizing import sizing_label
    from bot.strategy import strategy_label

    bt = config["backtest"]
    source = args.source or bt["data_source"]
    start = args.start or config["history"]["start"]
    end = args.end or config["history"]["end"]
    strategies = [s for s in config["strategies"] if s["enabled"]]
    if args.strategy:
        strategies = [s for s in config["strategies"] if strategy_id(s) == args.strategy]
        if not strategies:
            raise ValueError(f"Strategy {args.strategy!r} is not in the config")
    default_symbols = config.get("validation_symbols", []) if args.validation else config["symbols"]
    symbols = [args.symbol] if args.symbol else default_symbols
    timeframes = [args.timeframe] if args.timeframe else config["timeframes"]
    if args.fee_mult < 0 or args.slippage_mult < 0 or args.delay < 0:
        raise ValueError("--fee-mult, --slippage-mult and --delay cannot be negative")
    fee_rate = bt["fee_rate"] * args.fee_mult
    slippage_rate = bt["slippage_rate"] * args.slippage_mult
    stress = {k: v for k, v in (("fee_mult", args.fee_mult), ("slippage_mult", args.slippage_mult),
                                ("delay", args.delay))
              if v != (0 if k == "delay" else 1.0)}

    daily_cache = {}

    def load_daily(symbol):
        # daily candles for the filters: the whole history of the source (to warm up the averages), without cutting by start
        if symbol not in daily_cache:
            daily_cache[symbol] = load_candles(source, symbol, "1d")
        return daily_cache[symbol]

    for strat in strategies:
        for symbol in symbols:
            for timeframe in timeframes:
                try:
                    candles = load_candles(source, symbol, timeframe, start, end)
                    if len(candles) < 2:
                        raise ValueError("too few candles for this period")
                    gaps = find_gaps(candles.reset_index(drop=True), timeframe)
                    result = run_backtest(
                        candles, strat["name"], strat["params"], timeframe=timeframe,
                        initial_capital=bt["initial_capital"], fee_rate=fee_rate,
                        slippage_rate=slippage_rate, train_ratio=bt["train_ratio"],
                        filter=strat.get("filter"), load_daily=load_daily, delay=args.delay,
                        sizing=strat.get("sizing"))
                except (FileNotFoundError, ValueError) as e:
                    yield {"name": f"{strategy_id(strat)} {symbol} {timeframe}", "error": str(e)}
                    continue
                params = dict(strat["params"])
                label = strategy_label(strat["name"], strat["params"])
                if strat.get("filter"):
                    params["filter"] = strat["filter"]
                    label = f"{label} + {filter_label(strat['filter'])}"
                if strat.get("sizing"):
                    params["sizing"] = strat["sizing"]
                    label = f"{label} × {sizing_label(strat['sizing'])}"
                if stress:
                    # stress runs are separate from regular ones in the journal (their own row in the summary)
                    params["stress"] = stress
                    label = f"{label} [stress: " + ", ".join(f"{k}={v:g}" for k, v in stress.items()) + "]"
                meta = {
                    "strategy": strategy_id(strat), "params": params, "label": label,
                    "symbol": symbol, "timeframe": timeframe, "data_source": source,
                    "start": start, "end": end, "initial_capital": bt["initial_capital"],
                    "fee_rate": fee_rate, "slippage_rate": slippage_rate,
                    "train_ratio": bt["train_ratio"],
                }
                yield {"result": result, "meta": meta, "gaps": gaps, "candles": candles}


def cmd_windows(config: dict, args) -> int:
    """Random continuous windows (decision #18): how much the result depends on the start date."""
    from bot.windows import part_range, random_windows, save_windows, summarize, window_length, window_table

    failed = 0
    try:
        runs = list(_iter_backtests(config, args))
    except ValueError as e:
        print(e)
        return 1
    print(f"Windows of {args.window_days} days, {args.count} pcs, part: {args.part}, seed {args.seed}")
    print(f"{'Strategy':42}{'tf':>4}{'Coin':>10}{'Beat B&H':>14}{'Positive':>9}"
          f"{'Median':>9}{'B&H med.':>10}{'Worst':>9}{'B&H worst':>10}{'Median DD':>15}"
          f"{'B&H':>7}")
    for item in runs:
        if "error" in item:
            failed += 1
            print(f"{item['name']}: ERROR: {item['error']}")
            continue
        result, meta = item["result"], item["meta"]
        sim = result.simulation
        try:
            length = window_length(args.window_days, meta["timeframe"])
            lo, hi = part_range(len(sim.equity), args.part, meta["train_ratio"])
            windows = random_windows(lo, hi, length, args.count, args.seed)
        except ValueError as e:
            failed += 1
            print(f"{meta['strategy']} {meta['symbol']} {meta['timeframe']}: ERROR: {e}")
            continue
        table = window_table(sim, windows, meta["timeframe"])
        s = summarize(table)
        name = f"{meta['strategy']} ({meta['label']})"
        print(f"{name[:41]:42}{meta['timeframe']:>4}{meta['symbol'].split('/')[0]:>10}"
              f"{s['beat_bh_pct']:>13.0f}%{s['positive_pct']:>8.0f}%"
              f"{s['median_return_pct']:>+8.0f}%{s['median_bh_pct']:>+9.0f}%"
              f"{s['worst_return_pct']:>+8.0f}%{s['worst_bh_pct']:>+9.0f}%"
              f"{s['median_dd_pct']:>14.0f}%{s['median_bh_dd_pct']:>6.0f}%")
        if not args.no_save:
            wmeta = {**meta, "part": args.part, "window_days": args.window_days,
                     "count": args.count, "seed": args.seed,
                     "range_start": f"{sim.equity.index[lo]:%Y-%m-%d}",
                     "range_end": f"{sim.equity.index[hi - 1]:%Y-%m-%d}"}
            try:
                save_windows(s, table, wmeta)
            except (OSError, ValueError) as e:
                failed += 1
                print(f"  ERROR writing to the journal: {e}")
    if not args.no_save:
        print("Journal: results/windows.csv, all windows: reports/runs/*_windows/")
    return 1 if failed else 0


def cmd_report(config: dict, args) -> int:
    from bot.runs import write_summary
    path = write_summary()
    print(f"Summary: {path}")
    print(path.read_text(encoding="utf-8"))
    return 0


def cmd_significance(config: dict, args) -> int:
    """Bootstrap and comparison with random strategies (decision #24, step 3b)."""
    import json
    from datetime import datetime

    from bot.backtest import split_index
    from bot.runs import git_commit
    from bot.significance import MIN_ENTRIES_FOR_RANDOM, block_bootstrap, random_strategies, save_significance

    failed = 0
    try:
        items = list(_iter_backtests(config, args))
    except ValueError as e:
        print(e)
        return 1
    print(f"Significance: part {args.part}, bootstrap {args.count} x blocks of {args.block_days} d, "
          f"random strategies {args.random_count}, seed {args.seed}")
    print(f"{'Strategy':36}{'tf':>4}{'Coin':>7}{'Sharpe [5%–95%]':>22}{'B&H Sh.':>9}"
          f"{'P(>B&H)':>9}{'Excess/yr [5%–95%]':>24}{'Sh. fresh':>11}{'Entries':>8}"
          f"{'Beat rnd':>13}")
    for item in items:
        if "error" in item:
            failed += 1
            print(f"{item['name']}: ERROR: {item['error']}")
            continue
        result, meta, candles = item["result"], item["meta"], item["candles"]
        sim = result.simulation
        n = len(sim.equity)
        lo = split_index(n, meta["train_ratio"]) if args.part == "test" else 0
        try:
            boot = block_bootstrap(sim, lo, n, meta["timeframe"], n=args.count,
                                   block_days=args.block_days, seed=args.seed)
            rnd = random_strategies(candles, result.signals, lo, n, meta["timeframe"],
                                    initial_capital=meta["initial_capital"],
                                    fee_rate=meta["fee_rate"], slippage_rate=meta["slippage_rate"],
                                    n=args.random_count, seed=args.seed,
                                    sizing_weights=result.sizing_weights,
                                    rebalance_threshold=result.rebalance_threshold)
        except ValueError as e:
            failed += 1
            print(f"{meta['strategy']} {meta['symbol']} {meta['timeframe']}: ERROR: {e}")
            continue
        name = meta["strategy"]
        print(f"{name[:35]:36}{meta['timeframe']:>4}{meta['symbol'].split('/')[0]:>7}"
              f"{boot['sharpe']:>7.2f} [{boot['sharpe_p05']:>5.2f}–{boot['sharpe_p95']:<5.2f}]"
              f"{boot['bh_sharpe']:>9.2f}{boot['p_sharpe_above_bh']:>8.0f}%"
              f"{boot['excess_cagr_p50']:>+8.0f}% [{boot['excess_cagr_p05']:>+4.0f}…{boot['excess_cagr_p95']:<+4.0f}]"
              f"{rnd['sharpe']:>11.2f}{rnd['entries']:>8}"
              f"{rnd['sharpe_percentile']:>11.0f}%"
              + ("  ⚠ few entries" if rnd["entries"] < MIN_ENTRIES_FOR_RANDOM else ""))
        if not args.no_save:
            row = {
                "run_time": f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S}",
                "git_commit": git_commit(), "strategy": name,
                "params": json.dumps(meta["params"], sort_keys=True), "symbol": meta["symbol"],
                "timeframe": meta["timeframe"], "data_source": meta["data_source"],
                "part": args.part, "range_start": f"{sim.equity.index[lo]:%Y-%m-%d}",
                "range_end": f"{sim.equity.index[-1]:%Y-%m-%d}",
                **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in boot.items()},
                **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in rnd.items()
                   if k != "sharpe"},
                "sharpe_scratch": round(rnd["sharpe"], 4),
            }
            try:
                save_significance(row)
            except (OSError, ValueError) as e:
                failed += 1
                print(f"  ERROR writing to the journal: {e}")
    print("Sharpe [5%–95%] and P(>B&H) - from a run through the whole history (the position at the start of the part "
          "is carried over). P(>B&H) is the share of bootstrap histories where the strategy's Sharpe is above that of buy & hold; "
          "it is a measure of spread, not the probability that 'the strategy is better'.")
    print("'Sh. fresh', 'Entries', 'Beat rnd' - a run of the part from scratch, as for the random strategies "
          "(the same number of entries and time in the position). 'Beat rnd' is the share of random ones with a lower Sharpe. "
          f"Fewer than {MIN_ENTRIES_FOR_RANDOM} entries - few permutation variants, the percentile is coarse.")
    if not args.no_save:
        print("Journal: results/significance.csv")
    return 1 if failed else 0


def cmd_walkforward(config: dict, args) -> int:
    """Walk-forward with parameter selection over the strategy's `grid` (decisions #18, #21)."""
    from bot.config import strategy_id
    from bot.data import load_candles
    from bot.walkforward import run_walkforward, save_walkforward

    bt = config["backtest"]
    source = args.source or bt["data_source"]
    start = args.start or config["history"]["start"]
    end = args.end or config["history"]["end"]
    strategies = [s for s in config["strategies"] if "grid" in s]
    if args.strategy:
        strategies = [s for s in config["strategies"] if strategy_id(s) == args.strategy]
        if not strategies:
            print(f"Strategy {args.strategy!r} is not in the config")
            return 1
        if "grid" not in strategies[0]:
            print(f"Strategy {args.strategy!r} has no parameter grid (grid) in the config")
            return 1
    if not strategies:
        print("No strategy in the config has a parameter grid (grid)")
        return 1
    if args.delay:
        print("--delay is not supported in walkforward: check the delay with the backtest/windows command")
        return 1
    if args.fee_mult < 0 or args.slippage_mult < 0:
        print("--fee-mult and --slippage-mult cannot be negative")
        return 1
    fee_rate = bt["fee_rate"] * args.fee_mult
    slippage_rate = bt["slippage_rate"] * args.slippage_mult
    stress = {k: v for k, v in (("fee_mult", args.fee_mult), ("slippage_mult", args.slippage_mult))
              if v != 1.0}
    default_symbols = config.get("validation_symbols", []) if args.validation else config["symbols"]
    symbols = [args.symbol] if args.symbol else default_symbols
    timeframes = [args.timeframe] if args.timeframe else config["timeframes"]
    daily_cache = {}

    def load_daily(symbol):
        if symbol not in daily_cache:
            daily_cache[symbol] = load_candles(source, symbol, "1d")
        return daily_cache[symbol]

    failed = 0
    for strat in strategies:
        for symbol in symbols:
            for timeframe in timeframes:
                name = f"{strategy_id(strat)} {symbol} {timeframe}"
                try:
                    candles = load_candles(source, symbol, timeframe, start, end)
                    result = run_walkforward(
                        candles, strat["name"], strat["params"], strat.get("filter"),
                        strat["grid"], timeframe=timeframe,
                        initial_capital=bt["initial_capital"], fee_rate=fee_rate,
                        slippage_rate=slippage_rate, train_days=args.train_days,
                        test_days=args.test_days, metric=args.metric, load_daily=load_daily,
                        sizing=strat.get("sizing"))
                except (FileNotFoundError, ValueError) as e:
                    failed += 1
                    print(f"\n{name}: ERROR: {e}")
                    continue
                s = result.summary
                print(f"\n=== Walk-forward: {name} | {source} | train {args.train_days} d, "
                      f"step {args.test_days} d, metric {args.metric}"
                      + (" | stress: " + ", ".join(f"{k}={v:g}" for k, v in stress.items())
                         if stress else "") + " ===")
                print(f"Steps: {s['folds']}, parameter combinations: {s['combos']}, "
                      f"test {s['period_start']:%Y-%m-%d} → {s['period_end']:%Y-%m-%d}")
                print(f"{'':28}{'Return':>10}{'Annual':>9}{'Drawdown':>10}{'Sharpe':>8}")
                for key, title in (("chosen", "selected (walk-forward)"),
                                   ("baseline", "fixed from the config"),
                                   ("buy_hold", "buy & hold")):
                    print(f"{title:28}{_pct(s[key + '_return_pct']):>10}{_pct(s[key + '_cagr_pct']):>9}"
                          f"{s[key + '_max_dd_pct']:>9.1f}%{s[key + '_sharpe']:>8.2f}")
                print(f"Selection beat the fixed ones in {s['chosen_beat_baseline_folds_pct']:.0f}% of steps; "
                      f"the fixed ones beat B&H in {s['baseline_beat_bh_folds_pct']:.0f}% of steps.")
                print("Warning: the fixed parameters were chosen with the whole history in view, this is not "
                      "a fair test. The fair comparison is selection vs buy & hold.")
                print("How often the parameters were chosen:")
                for combo, count in list(result.choice_counts.items())[:6]:
                    print(f"  {count:>3} × {combo}")
                if not args.no_save:
                    params = dict(strat["params"])
                    if strat.get("filter"):
                        params["filter"] = strat["filter"]  # so that the journal row can be repeated
                    if strat.get("sizing"):
                        params["sizing"] = strat["sizing"]
                    if stress:
                        params["stress"] = stress
                    meta = {"strategy": strategy_id(strat), "params": params,
                            "filter": strat.get("filter"), "grid": strat["grid"],
                            "symbol": symbol, "timeframe": timeframe, "data_source": source,
                            "train_days": args.train_days, "test_days": args.test_days,
                            "metric": args.metric}
                    try:
                        run_dir = save_walkforward(result, meta,
                                                   plot=not getattr(args, "no_plot", False))
                        print(f"Saved: {run_dir}")
                    except (OSError, ValueError) as e:
                        failed += 1
                        print(f"ERROR writing to the journal: {e}")
    return 1 if failed else 0


def _make_trading(config: dict, mode: str):
    """Creates (broker, market) for the paper or demo mode. live is never created here."""
    from bot.broker import BybitDemoBroker, PaperBroker, create_demo_exchange, load_demo_keys
    from bot.config import validate_bots
    from bot.data import create_exchange
    from bot.runner import STATE_DIR, MarketData

    validate_bots(config)
    exchange_id = config["exchange"]["id"]
    market = MarketData(create_exchange(exchange_id), exchange_id, config["history"]["start"])
    broker: PaperBroker | BybitDemoBroker
    if mode == "paper":
        bt = config["backtest"]
        # a common virtual account of all bots; on creation = the sum of their capitals (decision #25)
        initial = sum(b["capital_usdt"] for b in config["runtime"]["bots"])
        broker = PaperBroker(STATE_DIR / "paper" / "account.json", market.price,
                             initial_usdt=initial, fee_rate=bt["fee_rate"],
                             slippage_rate=bt["slippage_rate"], quote=config["quote_currency"])
    elif mode == "demo":
        if exchange_id != "bybit":
            raise ValueError("The demo mode is currently supported only for Bybit")
        broker = BybitDemoBroker(create_demo_exchange(*load_demo_keys()), config["quote_currency"])
    else:
        raise ValueError(f"Unknown mode {mode!r}")
    return broker, market


def _check_mode(config: dict, args) -> str | None:
    mode = args.mode or config["runtime"]["mode"]
    if args.live or mode == "live":
        print("Real trading (live) is not implemented yet and is started only by the user "
              "(decisions #7 and #23). The paper and demo modes are available.")
        return None
    return mode


def cmd_run(config: dict, args) -> int:
    """Bots in real time: all enabled (or --bot <name>); --once - one step."""
    from bot.broker import BrokerError
    from bot.config import ConfigError, enabled_bots
    from bot.runner import run_loop, run_once

    mode = _check_mode(config, args)
    if mode is None:
        return 1
    try:
        bots = enabled_bots(config, args.bot)
        if not bots:
            raise ConfigError("There are no enabled bots in runtime.bots")
        broker, market = _make_trading(config, mode)
    except (BrokerError, ConfigError, ValueError) as e:
        print(f"START ERROR: {e}")
        return 1
    print(f"Mode {mode}, bots: " + ", ".join(f"{b['name']} ({b['capital_usdt']} "
                                               f"{config['quote_currency']})" for b in bots))

    def step():
        return run_once(config, mode=mode, broker=broker, market=market, bots=bots)

    if args.once:
        try:
            result = step()
        except Exception as e:  # network, exchange unavailable - a clear message instead of a traceback
            print(f"Step ERROR: {type(e).__name__}: {e}")
            return 1
        errors = 0
        for name, s in result["bots"].items():
            for skipped in s.get("skipped", []):
                print(f"  {skipped}")
            errors += len(s.get("errors", []))
            if s.get("equity") is not None:
                print(f"Bot {name}: equity {s['equity']:.2f} {config['quote_currency']}")
        return 1 if errors else 0
    try:
        run_loop(step, config["runtime"]["poll_seconds"])
    except KeyboardInterrupt:
        print("Stopped (Ctrl+C).")
    return 0


def cmd_status(config: dict, args) -> int:
    """For each bot: equity, own cash and coins, signals, latest trades; account reconciliation."""
    import csv as _csv

    from bot.broker import BrokerError
    from bot.config import ConfigError, enabled_bots
    from bot.ledger import reconcile
    from bot.runner import LOG_DIR, account_equity, ledger_path, load_ledger, load_state

    mode = _check_mode(config, args)
    if mode is None:
        return 1
    quote = config["quote_currency"]
    try:
        bots = enabled_bots(config, args.bot) if args.bot else config["runtime"]["bots"]
        broker, market = _make_trading(config, mode)
        balances = broker.balances()
        symbols = sorted({p["symbol"] for b in config["runtime"]["bots"] for p in b["pairs"]})
        prices = {s.split("/")[0]: market.price(s) for s in symbols}
    except (BrokerError, ConfigError, ValueError) as e:
        print(f"ERROR: {e}")
        return 1
    print(f"Mode: {mode}")
    print("Account: " + ", ".join(f"{k} {v:,.6f}".rstrip("0").rstrip(".")
                               for k, v in balances.items() if k in (quote, *prices))
          + f"; total {account_equity(balances, prices, quote):,.2f} {quote}")
    for bot in bots:
        name = bot["name"]
        exists = ledger_path(mode, name).exists()
        ledger = load_ledger(mode, bot)
        bot_prices = {p["symbol"].split("/")[0]: prices[p["symbol"].split("/")[0]] for p in bot["pairs"]}
        equity = ledger.equity(bot_prices)
        flag = "" if bot.get("enabled", True) else " [disabled]"
        print(f"\nBot {name}{flag}: equity {equity:.2f} {quote} "
              f"(start {ledger.initial_capital:g}, {(equity / ledger.initial_capital - 1) * 100:+.2f}%)"
              + ("" if exists else " - not started yet"))
        own = ", ".join(f"{b} {q:.8f}" for b, q in ledger.positions.items() if q > 0) or "none"
        print(f"  own cash: {ledger.cash:.2f} {quote}; own coins: {own}")
        state = load_state(mode, name)
        if state.get("pending"):
            print(f"  ⚠ pending order: {state['pending']['side']} {state['pending']['pair']} "
                  f"({state['pending']['time']}) - will be checked on the next step")
        for p in bot["pairs"]:
            key = f"{p['strategy']}|{p['symbol']}|{p['timeframe']}"
            s = state["pairs"].get(key)
            print(f"  {key}: " + (f"last candle {s['last_candle']}, signal {s['last_signal']}"
                                  if s else "not started yet"))
        trades = LOG_DIR / mode / name / "trades.csv"
        if trades.exists():
            with open(trades, encoding="utf-8", newline="") as f:
                rows = list(_csv.DictReader(f))
            print(f"  trades in total: {len(rows)}. Latest:")
            for r in rows[-5:]:
                print(f"    {r['time']} {r['symbol']} {r['side']} {float(r['amount']):.6f} at "
                      f"{float(r['price']):.2f} ({r['reason']})")
    ledgers = {b["name"]: load_ledger(mode, b) for b in config["runtime"]["bots"]
               if ledger_path(mode, b["name"]).exists()}
    warnings = reconcile(ledgers, balances, quote)
    print("\nReconciliation with the exchange: " + ("all consistent" if not warnings else "; ".join(warnings)))
    return 0


def cmd_compare(config: dict, args) -> int:
    """Bot-vs-backtest comparison on the same candles: only the bot's logs and the candle cache, no network."""
    from bot.compare import compare_bot, format_report
    from bot.config import ConfigError, enabled_bots
    from bot.runner import LOG_DIR

    mode = _check_mode(config, args)
    if mode is None:
        return 1
    try:
        bots = enabled_bots(config, args.bot) if args.bot else config["runtime"]["bots"]
    except ConfigError as e:
        print(f"ERROR: {e}")
        return 1
    print(f"Mode: {mode}. Comparison over the candle cache data/{config['exchange']['id']}/ "
          f"(on the server the bot updates it itself; at home run python -m bot download first).")
    problems = 0
    for bot in bots:
        try:
            result = compare_bot(config, bot, mode, log_dir=LOG_DIR, since=args.start)
        except Exception as e:  # a broken log or cache: one bot's error does not prevent comparing the others
            print(f"\nBot {bot['name']}: ERROR: {type(e).__name__}: {e}")
            problems += 1
            continue
        print()
        print("\n".join(format_report(bot["name"], result, config)))
        for p in result["pairs"].values():
            problems += sum(r["status"] in ("missed", "extra") or r.get("signal_ok") is False
                            for r in p["rows"]) + bool(p.get("stale"))
    print("\nResult: " + ("everything matched the backtest" if not problems
                        else f"discrepancies: {problems} - see the lines above and the bots' events.log"))
    return 0


def cmd_demo_check(config: dict, args) -> int:
    """Check of the Demo Trading keys: only reads the balance, no orders."""
    from bot.broker import BrokerError, BybitDemoBroker, create_demo_exchange, load_demo_keys

    try:
        broker = BybitDemoBroker(create_demo_exchange(*load_demo_keys()), config["quote_currency"])
        balances = broker.balances()
    except BrokerError as e:
        print(f"ERROR: {e}")
        return 1
    except Exception as e:  # authorization error, network, region
        print(f"ERROR connecting to Bybit Demo: {type(e).__name__}: {e}")
        return 1
    print("The connection to Bybit Demo Trading works (the keys are not printed).")
    shown = {k: v for k, v in balances.items() if k in ("USDT", "USDC", "BTC", "ETH")}
    print("Demo account balance: " + (", ".join(f"{k} {v:g}" for k, v in shown.items()) or "empty"))
    return 0


def cmd_rotation(config: dict, args) -> int:
    """Rotation of two coins by relative strength (decision #38). Journal - results/backtests.csv,
    the coin looks like BTC+ETH. With --validation the second coin is each of validation_symbols."""
    from bot.data import find_gaps, load_candles
    from bot.rotation import run_rotation
    from bot.runs import save_run, write_summary

    rotations = [r for r in config.get("rotations", []) if r["enabled"]]
    if args.strategy:
        rotations = [r for r in config.get("rotations", []) if r["id"] == args.strategy]
        if not rotations:
            print(f"Rotation {args.strategy!r} is not in the config (section rotations)")
            return 1
    if not rotations:
        print("No enabled rotations: specify --strategy <id> from the rotations section")
        return 1
    if args.fee_mult < 0 or args.slippage_mult < 0 or args.delay < 0:
        print("--fee-mult, --slippage-mult and --delay cannot be negative")
        return 1
    bt = config["backtest"]
    source = args.source or bt["data_source"]
    start = args.start or config["history"]["start"]
    end = args.end or config["history"]["end"]
    timeframes = [args.timeframe] if args.timeframe else config["timeframes"]
    fee_rate = bt["fee_rate"] * args.fee_mult
    slippage_rate = bt["slippage_rate"] * args.slippage_mult
    stress = {k: v for k, v in (("fee_mult", args.fee_mult), ("slippage_mult", args.slippage_mult),
                                ("delay", args.delay)) if v != (0 if k == "delay" else 1.0)}
    if args.via_usdt:
        stress["via_usdt"] = 1

    failed = 0
    for rot in rotations:
        base = rot["assets"][0]
        others = config.get("validation_symbols", []) if args.validation else [rot["assets"][1]]
        if args.symbol:
            others = [args.symbol]
        direct = bool(rot.get("direct_switch", True)) and not args.via_usdt
        for other in others:
            if other == base:
                continue
            pair = f"{base.split('/')[0]}+{other.split('/')[0]}"
            for timeframe in timeframes:
                name = f"{rot['id']} {pair} {timeframe}"
                try:
                    a = load_candles(source, base, timeframe, start, end)
                    b = load_candles(source, other, timeframe, start, end)
                    res = run_rotation(a, b, timeframe=timeframe, lookback_days=rot["lookback_days"],
                                       cash_filter=rot["cash_filter"], direct_switch=direct,
                                       initial_capital=bt["initial_capital"], fee_rate=fee_rate,
                                       slippage_rate=slippage_rate, train_ratio=bt["train_ratio"],
                                       delay=args.delay)
                except (FileNotFoundError, ValueError) as e:
                    failed += 1
                    print(f"\n{name}: ERROR: {e}")
                    continue
                params = {"assets": [base, other], "lookback_days": rot["lookback_days"],
                          "cash_filter": rot["cash_filter"], "direct_switch": direct}
                label = (f"rotation {rot['lookback_days']}d"
                         + (" + USDT" if rot["cash_filter"] else "")
                         + ("" if direct else ", via USDT"))
                if stress:
                    params["stress"] = stress
                    label += " [stress: " + ", ".join(f"{k}={v:g}" for k, v in stress.items()) + "]"
                meta = {"strategy": rot["id"], "params": params, "label": label, "symbol": pair,
                        "timeframe": timeframe, "data_source": source, "start": start, "end": end,
                        "initial_capital": bt["initial_capital"], "fee_rate": fee_rate,
                        "slippage_rate": slippage_rate, "train_ratio": bt["train_ratio"]}
                print_result(res.backtest, meta)
                b_name, a_name = other.split("/")[0], base.split("/")[0]
                for part, title in (("full", "full period"), ("test", "test")):
                    bm, ts = res.benchmarks[part], res.time_share[part]
                    print(f"  {title}: B&H {b_name} {_pct(bm['bh_b']['return_pct'])} "
                          f"(DD {bm['bh_b']['max_dd_pct']:.1f}%, Sh {bm['bh_b']['sharpe']:.2f}); "
                          f"50/50 {_pct(bm['fifty']['return_pct'])} "
                          f"(DD {bm['fifty']['max_dd_pct']:.1f}%, Sh {bm['fifty']['sharpe']:.2f}); "
                          f"time: {a_name} {ts['a']:.0f}%, {b_name} {ts['b']:.0f}%, USDT {ts['cash']:.0f}%")
                print(f"  Switches {a_name}↔{b_name}: {res.n_switches}, total orders: "
                      f"{res.backtest.simulation.orders}. The B&H column is buy & hold {a_name}.")
                for a_gaps, sym in ((a, base), (b, other)):
                    gaps = find_gaps(a_gaps.reset_index(drop=True), timeframe)
                    if gaps:
                        print(f"  Warning: {sym} has {len(gaps)} gaps (only the common candles are counted).")
                if not args.no_save:
                    try:
                        run_dir = save_run(res.backtest, meta, plot=not args.no_plot)
                    except (OSError, ValueError) as e:
                        failed += 1
                        print(f"ERROR writing to the journal: {e}")
                        continue
                    print(f"Saved: {run_dir}")
    if not args.no_save:
        print(f"\nSummary updated: {write_summary()}")
    return 1 if failed else 0


def cmd_combo(config: dict, args) -> int:
    """Step 5a (decision #39): correlation of a strategy with the champion and a 50/50 blend. Journal results/combos.csv."""
    import json
    from datetime import datetime

    from bot.backtest import run_backtest
    from bot.combo import average_returns, compare, daily_returns, is_candidate, save_combo
    from bot.config import strategy_id
    from bot.data import load_candles
    from bot.rotation import run_rotation
    from bot.runs import git_commit

    if not args.strategy:
        print("Specify --strategy <id> (from strategies or rotations)")
        return 1
    bt = config["backtest"]
    source = args.source or bt["data_source"]
    start = args.start or config["history"]["start"]
    end = args.end or config["history"]["end"]
    kw = dict(initial_capital=bt["initial_capital"], fee_rate=bt["fee_rate"],
              slippage_rate=bt["slippage_rate"], train_ratio=bt["train_ratio"])
    strategies = {strategy_id(s): s for s in config["strategies"]}
    rotations = {r["id"]: r for r in config.get("rotations", [])}
    if args.strategy not in strategies and args.strategy not in rotations:
        print(f"Strategy or rotation {args.strategy!r} is not in the config")
        return 1
    bot_name = args.bot or "champion"
    bots = [b for b in config["runtime"]["bots"] if b["name"] == bot_name]
    if not bots:
        print(f"Bot {bot_name!r} is not in runtime.bots (the champion for comparison is set with --bot)")
        return 1

    daily_cache = {}

    def load_daily(symbol):
        if symbol not in daily_cache:
            daily_cache[symbol] = load_candles(source, symbol, "1d")
        return daily_cache[symbol]

    def strategy_equity(strat, symbol, timeframe):
        candles = load_candles(source, symbol, timeframe, start, end)
        res = run_backtest(candles, strat["name"], strat["params"], timeframe=timeframe,
                           filter=strat.get("filter"), load_daily=load_daily,
                           sizing=strat.get("sizing"), **kw)
        return res.simulation.equity

    try:
        champion = average_returns([
            daily_returns(strategy_equity(strategies[p["strategy"]], p["symbol"], p["timeframe"]))
            for p in bots[0]["pairs"]])
    except (FileNotFoundError, ValueError, KeyError) as e:
        print(f"Champion ({bot_name}): ERROR: {e}")
        return 1

    items: list[tuple] = []  # (symbol for the journal, timeframe, params, curve function)
    timeframes = [args.timeframe] if args.timeframe else config["timeframes"]
    if args.strategy in rotations:
        rot = rotations[args.strategy]
        pair = "+".join(s.split("/")[0] for s in rot["assets"])
        for tf in timeframes:
            def curve(tf=tf, rot=rot):
                a = load_candles(source, rot["assets"][0], tf, start, end)
                b = load_candles(source, rot["assets"][1], tf, start, end)
                return run_rotation(a, b, timeframe=tf, lookback_days=rot["lookback_days"],
                                    cash_filter=rot["cash_filter"],
                                    direct_switch=bool(rot.get("direct_switch", True)),
                                    **kw).backtest.simulation.equity
            items.append((pair, tf, {k: v for k, v in rot.items() if k not in ("id", "enabled")}, curve))
    else:
        strat = strategies[args.strategy]
        params = dict(strat["params"])
        for key in ("filter", "sizing"):
            if strat.get(key):
                params[key] = strat[key]
        symbols = [args.symbol] if args.symbol else config["symbols"]
        for symbol in symbols:
            for tf in timeframes:
                items.append((symbol, tf, params,
                              lambda strat=strat, symbol=symbol, tf=tf: strategy_equity(strat, symbol, tf)))

    failed = 0
    print(f"Comparison with bot {bot_name!r} (pairs: "
          + ", ".join(f"{p['strategy']} {p['symbol']} {p['timeframe']}" for p in bots[0]["pairs"])
          + "), daily returns, 50/50 blend.")
    print("Remember: the champion's parameters were selected on 2023-2026 - its test part is not a fair one.")
    for symbol, tf, params, curve in items:
        name = f"{args.strategy} {symbol} {tf}"
        try:
            result = compare(champion, daily_returns(curve()), train_ratio=bt["train_ratio"])
        except (FileNotFoundError, ValueError) as e:
            failed += 1
            print(f"\n{name}: ERROR: {e}")
            continue
        print(f"\n=== {name} | {source} ===")
        print(f"{'':13}{'days':>6}{'Sharpe':>8}{'Drawdown':>10}{'Corr.':>7}{'Champ. Sh':>10}"
              f"{'Champ. DD':>12}{'Blend Sh':>10}{'Blend DD':>12}")
        for part, title in (("full", "full period"), ("test", "test")):
            m = result[part]
            print(f"{title:13}{m['days']:>6}{m['sharpe']:>8.2f}{m['max_dd_pct']:>9.1f}%{m['corr']:>7.2f}"
                  f"{m['champ_sharpe']:>10.2f}{m['champ_max_dd_pct']:>11.1f}%{m['mix_sharpe']:>10.2f}"
                  f"{m['mix_max_dd_pct']:>11.1f}%")
        verdict = is_candidate(result)
        print("Blend candidate with the champion: " + ("YES" if verdict else "no")
              + " (required: Sharpe > 0 and correlation < 0.3 over the full period, the blend better than the champion"
                " by Sharpe both over the full period and on the test part)")
        if not args.no_save:
            now = f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S}"
            commit = git_commit()
            rows = [{"run_time": now, "git_commit": commit, "strategy": args.strategy,
                     "params": json.dumps(params, sort_keys=True), "symbol": symbol, "timeframe": tf,
                     "data_source": source, "bot": bot_name, "part": part,
                     "start": f"{m['start']:%Y-%m-%d}", "end": f"{m['end']:%Y-%m-%d}", "days": m["days"],
                     **{k: round(float(m[k]), 4) for k in ("sharpe", "max_dd_pct", "corr", "champ_sharpe",
                                                           "champ_max_dd_pct", "mix_sharpe",
                                                           "mix_max_dd_pct")}}
                    for part, m in result.items()]
            try:
                save_combo(rows)
            except (OSError, ValueError) as e:
                failed += 1
                print(f"ERROR writing to the journal: {e}")
    return 1 if failed else 0


COMMANDS = {
    "check": lambda config, args: cmd_check(config),
    "combo": cmd_combo,
    "rotation": cmd_rotation,
    "download": cmd_download,
    "backtest": cmd_backtest,
    "report": cmd_report,
    "windows": cmd_windows,
    "walkforward": cmd_walkforward,
    "significance": cmd_significance,
    "run": cmd_run,
    "status": cmd_status,
    "compare": cmd_compare,
    "demo-check": cmd_demo_check,
}


def main(argv: list[str] | None = None) -> int:
    # The Windows console and redirection to a file may not be UTF-8: do not crash on the arrow and the check mark
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="python -m bot", description="Learning crypto bot")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="path to the JSON config")
    parser.add_argument("command", nargs="?", default="check", choices=sorted(COMMANDS),
                        help="what to do (default check)")
    bt = parser.add_argument_group("backtest")
    bt.add_argument("--strategy", help="only this strategy from the config")
    bt.add_argument("--symbol", help="only this coin, for example BTC/USDT")
    bt.add_argument("--timeframe", help="only this timeframe, for example 4h")
    bt.add_argument("--source", help="data of which exchange (default backtest.data_source)")
    bt.add_argument("--start", help="start of the period YYYY-MM-DD (default history.start)")
    bt.add_argument("--end", help="end of the period YYYY-MM-DD, exclusive")
    bt.add_argument("--no-save", action="store_true", help="do not write to the run journal")
    bt.add_argument("--no-plot", action="store_true",
                    help="do not draw equity.png (the journal and other files are written; "
                         "faster when checking many coins)")
    bt.add_argument("--validation", action="store_true",
                    help="validation coins (validation_symbols) instead of the trading ones, decision #24")
    stress = parser.add_argument_group("stress tests (decision #24)")
    stress.add_argument("--fee-mult", type=float, default=1.0, help="fee × N (for example 2)")
    stress.add_argument("--slippage-mult", type=float, default=1.0,
                        help="slippage × N (for example 3)")
    stress.add_argument("--delay", type=int, default=0,
                        help="execute the signal N candles later (for example 1)")
    stress.add_argument("--via-usdt", action="store_true",
                        help="rotation: switch the coin via USDT (two fees) instead of the cross pair")
    win = parser.add_argument_group("windows")
    win.add_argument("--window-days", type=int, default=365, help="window length in days (365)")
    win.add_argument("--count", type=int, default=200, help="how many windows (200)")
    win.add_argument("--seed", type=int, default=42, help="generator seed, for repeatability (42)")
    win.add_argument("--part", choices=["all", "test"], default="all",
                     help="where to take windows from: the whole history or only the test part")
    sg = parser.add_argument_group("significance")
    sg.add_argument("--block-days", type=int, default=30, help="bootstrap block length in days (30)")
    sg.add_argument("--random-count", type=int, default=500,
                    help="how many random strategies to compare with (500)")
    wf = parser.add_argument_group("walkforward")
    wf.add_argument("--train-days", type=int, default=1095, help="training length in days (1095)")
    wf.add_argument("--test-days", type=int, default=182, help="test length and step in days (182)")
    wf.add_argument("--metric", choices=["sharpe", "return_pct"], default="sharpe",
                    help="which metric to select parameters by on the training part (sharpe)")
    rn = parser.add_argument_group("run / status")
    rn.add_argument("--mode", choices=["paper", "demo"], help="mode (default runtime.mode)")
    rn.add_argument("--once", action="store_true", help="one step and exit (for a scheduler)")
    rn.add_argument("--live", action="store_true", help=argparse.SUPPRESS)
    rn.add_argument("--bot", help="only this bot from runtime.bots (default all enabled)")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as e:
        print(f"Config error: {e}")
        return 1

    return COMMANDS[args.command](config, args)


if __name__ == "__main__":
    sys.exit(main())
