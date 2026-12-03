"""Bot-vs-backtest comparison on the same candles (the main goal of the demo, decisions #21, #49).

Read-only: the bot's logs (logs/<mode>/<name>/trades.csv, equity.csv) and the candle cache
(data/<exchange>/...). No network, no keys, no orders. On the server the cache is fresh - the bot updates it itself.

For each bot pair:
1. The backtest signal by the same function (strategy + filter) over all cached candles.
2. Which trades the backtest expects while the bot was running: a signal change on a closed candle
   (the bot starts without its own coins, so signal 1 on the first candle is also an expected buy).
3. Matching with the bot's real trades: matched / late by N candles / missed / extra;
   the backtest signal on the candle of the bot's trade (buy must be 1, sell must be 0).
4. Execution: the bot's price vs the open of the next candle (the backtest price without slippage),
   delay after the candle close, fee - and how much this cost beyond the backtest model.
"""

import csv
from pathlib import Path

import pandas as pd

from bot.config import strategy_id
from bot.data import load_candles, timeframe_to_ms

FRESH_MARGIN = pd.Timedelta(minutes=2)   # a candle that closed right before the last step may not have arrived from the exchange yet


def read_rows(path: Path) -> list[dict]:
    """CSV rows; incomplete ones (the bot is just writing the row, or the file is truncated) are skipped."""
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            if None in r or any(v is None for v in r.values()):
                continue
            try:
                _ts(r["time"])
            except (KeyError, ValueError):
                continue
            rows.append(r)
        return rows


def _ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def processed_candles(index: pd.DatetimeIndex, timeframe: str, steps: list[pd.Timestamp],
                      end: pd.Timestamp | None = None) -> pd.DatetimeIndex:
    """Which candles the bot really saw: at each step, the last candle closed by that moment.
    After a pause the bot takes only the last closed candle, it does not see the candles inside the pause.
    Candles that closed less than FRESH_MARGIN before end (the last step) are not taken: the exchange may not have returned them yet."""
    step = pd.Timedelta(milliseconds=timeframe_to_ms(timeframe))
    closes = index + step
    seen = set()
    for t in steps:
        k = closes.searchsorted(t, side="right") - 1   # last candle with close <= t
        if k >= 0 and (end is None or closes[k] <= end - FRESH_MARGIN):
            seen.add(index[k])
    return pd.DatetimeIndex(sorted(seen))


def pauses(steps: list[pd.Timestamp], min_gap: pd.Timedelta) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Gaps in the bot's work: between adjacent steps more than min_gap."""
    s = sorted(steps)
    return [(a, b) for a, b in zip(s[:-1], s[1:]) if b - a > min_gap]


def pair_signals(config: dict, pair: dict, candles: pd.DataFrame, load_daily) -> pd.Series:
    """Signal 0/1 on each candle - the same function as in the backtest and in the bot (compute_target)."""
    from bot.filters import compute_filter
    from bot.strategy import compute_signals

    strat = next(s for s in config["strategies"] if strategy_id(s) == pair["strategy"])
    signals = compute_signals(strat["name"], candles, strat["params"])
    if strat.get("filter"):
        signals = signals * compute_filter(strat["filter"], candles, pair["timeframe"], load_daily)
    return signals.fillna(0).astype(int)


def expected_trades(signals: pd.Series, timeframe: str, start: pd.Timestamp,
                    end: pd.Timestamp, initial: int = 0,
                    seen: pd.DatetimeIndex | None = None) -> list[tuple[pd.Timestamp, str]]:
    """Trades the backtest expects: candles where the signal changed. Candles that closed
    in (start - 1 candle, end] are taken: the bot's first step processes the last candle closed by its start.
    seen - if given, only these candles (the ones the bot really saw, see processed_candles).
    initial - the bot's position before start (0 - no own coins). Returns [(signal candle, 'buy'/'sell')]."""
    if initial not in (0, 1):
        raise ValueError(f"initial must be 0 or 1, got {initial!r}")
    step = pd.Timedelta(milliseconds=timeframe_to_ms(timeframe))
    closes = signals.index + step
    window = signals[(closes > start - step) & (closes <= end)]
    if seen is not None:
        window = window[window.index.isin(seen)]
    out, prev = [], initial
    for t, s in window.items():
        if s != prev:
            out.append((t, "buy" if s == 1 else "sell"))
            prev = s
    return out


def match_trades(expected: list[tuple[pd.Timestamp, str]], actual: list[dict],
                 timeframe: str) -> list[dict]:
    """Matches expected trades with real ones in order.
    A real trade fits an expected one if the side is the same and its signal candle is not earlier than
    the expected one and earlier than the next expected one. Returns rows with a status:
    'matched', 'late', 'missed' (expected, but the bot did not trade), 'extra' (the bot traded without a reason)."""
    step = pd.Timedelta(milliseconds=timeframe_to_ms(timeframe))
    acts = sorted(actual, key=lambda r: _ts(r["signal_candle"]))
    used = [False] * len(acts)
    rows = []
    for k, (t, side) in enumerate(expected):
        nxt = expected[k + 1][0] if k + 1 < len(expected) else None
        hit = None
        for j, r in enumerate(acts):
            sc = _ts(r["signal_candle"])
            if used[j] or r["side"] != side or sc < t or (nxt is not None and sc >= nxt):
                continue
            hit = j
            break
        if hit is None:
            rows.append({"status": "missed", "expected_candle": t, "side": side, "trade": None, "late": None})
        else:
            used[hit] = True
            late = int(round((_ts(acts[hit]["signal_candle"]) - t) / step))
            rows.append({"status": "matched" if late == 0 else "late", "expected_candle": t,
                         "side": side, "trade": acts[hit], "late": late})
    for j, r in enumerate(acts):
        if not used[j]:
            rows.append({"status": "extra", "expected_candle": None, "side": r["side"], "trade": r, "late": None})
    return rows


def execution(trade: dict, candles: pd.DataFrame, timeframe: str) -> dict | None:
    """Execution of a real trade vs the backtest. None - if the next candle is not in the cache yet.
    adverse_pct - how much worse the bot's price is than the open of the next candle (+ worse, - better);
    fee_pct - fee as a share of the trade amount; delay_s - seconds from the signal candle close to the trade record."""
    step = pd.Timedelta(milliseconds=timeframe_to_ms(timeframe))
    exec_candle = _ts(trade["signal_candle"]) + step
    if exec_candle not in candles.index:
        return None
    open_px = float(candles.loc[exec_candle, "open"])
    price, amount, fee = float(trade["price"]), float(trade["amount"]), float(trade["fee"])
    value = price * amount
    adverse = price / open_px - 1 if trade["side"] == "buy" else 1 - price / open_px
    return {"open": open_px, "adverse_pct": adverse * 100, "fee_pct": fee / value * 100 if value else 0.0,
            "delay_s": (_ts(trade["time"]) - exec_candle).total_seconds(), "value": value}


def compare_bot(config: dict, bot: dict, mode: str, *, log_dir: Path, data_dir: Path | None = None,
                since: str | None = None) -> dict:
    """Comparison for one bot. Returns {'pairs': {key: {...}}, 'start', 'end', 'note'}."""
    exchange_id = config["exchange"]["id"]
    bot_dir = Path(log_dir) / mode / bot["name"]
    trades = read_rows(bot_dir / "trades.csv")
    equity = read_rows(bot_dir / "equity.csv")
    if not equity and not trades:
        return {"pairs": {}, "start": None, "end": None, "note": "the bot has not run yet (no logs)"}
    times = [_ts(r["time"]) for r in equity] + [_ts(r["time"]) for r in trades]
    start, end = min(times), max(times)
    if since:
        start = max(start, _ts(since))
    steps = sorted(t for t in times if t >= start)   # bot steps: each step writes a row to equity.csv
    poll = config.get("runtime", {}).get("poll_seconds", 60)
    gaps = pauses(steps, max(pd.Timedelta(minutes=10), pd.Timedelta(seconds=5 * poll)))
    load_daily = lambda s: load_candles(exchange_id, s, "1d", data_dir=data_dir)  # noqa: E731
    bt = config["backtest"]
    out = {}
    for pair in bot["pairs"]:
        key = f"{pair['strategy']}|{pair['symbol']}|{pair['timeframe']}"
        base = pair["symbol"].split("/")[0]
        candles = load_candles(exchange_id, pair["symbol"], pair["timeframe"], data_dir=data_dir)
        sig = pair_signals(config, pair, candles, load_daily)
        # position before start: from the pair's last trade, or, if there were no trades, from the last equity.csv record
        before = [r for r in trades if r.get("pair") == key and _ts(r["time"]) < start]
        eq_before = [r for r in equity if _ts(r["time"]) < start]
        if before:
            initial = 1 if before[-1]["side"] == "buy" else 0
        elif eq_before:
            initial = 1 if _held(eq_before[-1], base) else 0
        else:
            initial = 0
        actual = [r for r in trades if r.get("pair") == key and _ts(r["time"]) >= start]
        seen = processed_candles(candles.index, pair["timeframe"], steps, end)
        # candles the bot traded on it certainly saw (even if they closed right before the last step)
        seen = seen.union(pd.DatetimeIndex([_ts(r["signal_candle"]) for r in actual]))
        exp = expected_trades(sig, pair["timeframe"], start, end, initial, seen)
        rows = match_trades(exp, actual, pair["timeframe"])
        extra_cost = 0.0
        for row in rows:
            r = row["trade"]
            row["signal_ok"] = None
            row["exec"] = None
            if r is None:
                continue
            sc = _ts(r["signal_candle"])
            if sc in sig.index:
                row["signal_ok"] = int(sig.loc[sc]) == (1 if r["side"] == "buy" else 0)
            row["exec"] = execution(r, candles, pair["timeframe"])
            if row["exec"]:
                e = row["exec"]
                model = (bt["slippage_rate"] + bt["fee_rate"]) * 100
                extra_cost += e["value"] * (e["adverse_pct"] + e["fee_pct"] - model) / 100
            row["late_pct"] = None
            if row["status"] == "late" and row["expected_candle"] is not None:
                # what the delay cost: the bot's price vs the open of the candle the backtest would have traded on
                exp_exec = execution({**r, "signal_candle": f"{row['expected_candle']:%Y-%m-%d %H:%M}"},
                                     candles, pair["timeframe"])
                if exp_exec:
                    row["late_pct"] = exp_exec["adverse_pct"]
        step = pd.Timedelta(milliseconds=timeframe_to_ms(pair["timeframe"]))
        # the cache has no candles that had already closed by the last log record - the comparison is incomplete
        stale = candles.index[-1] + 2 * step <= end
        out[key] = {"rows": rows, "extra_cost": extra_cost, "last_candle": candles.index[-1], "stale": stale}
    return {"pairs": out, "start": start, "end": end, "note": None, "pauses": gaps}


def _held(equity_row: dict, base: str) -> bool:
    import json
    try:
        return float(json.loads(equity_row.get("positions") or "{}").get(base, 0)) > 0
    except (ValueError, TypeError, AttributeError):
        return False


def format_report(name: str, result: dict, config: dict) -> list[str]:
    q = config["quote_currency"]
    bt = config["backtest"]
    lines = [f"Bot {name}"]
    if result["note"]:
        return lines + [f"  {result['note']}"]
    lines.append(f"  logs: {result['start']:%Y-%m-%d %H:%M} → {result['end']:%Y-%m-%d %H:%M} UTC; "
                 f"backtest model: slippage {bt['slippage_rate'] * 100:.3f}% + fee {bt['fee_rate'] * 100:.3f}%")
    for a, b in result.get("pauses", []):
        lines.append(f"  the bot was not running from {a:%Y-%m-%d %H:%M} to {b:%Y-%m-%d %H:%M} UTC - the bot did not see the candles inside the pause, they are not expected")
    for key, p in result["pairs"].items():
        rows = p["rows"]
        counts = {s: sum(r["status"] == s for r in rows) for s in ("matched", "late", "missed", "extra")}
        lines.append(f"  {key} (cache up to {p['last_candle']:%Y-%m-%d %H:%M}): expected {counts['matched'] + counts['late'] + counts['missed']}, "
                     + ", ".join(f"{k} {v}" for k, v in counts.items()))
        if p.get("stale"):
            lines.append("    ⚠ the candle cache is older than the logs - the comparison is incomplete: update candles (python -m bot download) and repeat")
        execs = [r["exec"] for r in rows if r.get("exec")]
        for r in rows:
            t = r["trade"]
            when = f"{r['expected_candle']:%m-%d %H:%M}" if r["expected_candle"] is not None else "—"
            if t is None:
                lines.append(f"    {r['side']:4} candle {when}: MISSED (see events.log: daily limit, exchange minimum, error?)")
                continue
            e = r.get("exec")
            ex = (f"price {float(t['price']):.4f} vs open {e['open']:.4f} ({e['adverse_pct']:+.3f}% against us), "
                  f"fee {e['fee_pct']:.3f}%, after {e['delay_s']:.0f} s" if e else "the next candle is not in the cache yet")
            flag = "" if r.get("signal_ok") in (True, None) else " ⚠ BACKTEST SIGNAL DIFFERS"
            late = f" by {r['late']} candles" if r["status"] == "late" else ""
            if r.get("late_pct") is not None:
                late += f" (price vs the backtest candle {r['late_pct']:+.2f}%)"
            lines.append(f"    {r['side']:4} {r['status']}{late} (bot candle {t['signal_candle'][5:]}): {ex}{flag}")
        if execs:
            n = len(execs)
            lines.append(f"    on average: against us {sum(e['adverse_pct'] for e in execs) / n:+.3f}%, fee "
                         f"{sum(e['fee_pct'] for e in execs) / n:.3f}%, delay {sum(e['delay_s'] for e in execs) / n:.0f} s; "
                         f"execution cost {p['extra_cost']:+.2f} {q} beyond the backtest model")
    return lines
