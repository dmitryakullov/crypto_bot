"""Hypothesis: a fast exit on a crash (ATR stop from the peak) protects the champion. Procedure and criteria —
docs/research/atr_stop.md.

Run from the project root (needs Binance 4h and 1d candles, including --validation, Bybit BTC/ETH and Bitstamp BTC/USD):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/atr_stop.py
The backtest journal is not written. The stop lives only in this script: the strategy is registered for the duration of the run.
"""

import sys
import types
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "research"))

import rel_volume as rv  # noqa: E402  (ma_mask on daily BTC, cache, the champion's grid)
from bot.backtest import run_backtest, segment_metrics  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import align_daily  # noqa: E402
from bot.strategy import STRATEGIES, ema_cross  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
P1 = ("2017-08-17", "2023-11-28")
BYBIT_START = "2022-01-01"
ATR_N, ATR_K = 22, 3.0
THREE_DAYS = 18  # 4h candles
STOPS = {"none": "no stop", "main": "stop 3 ATR (daily)",
         "newsig": "stop, entry on a new signal (reference)", "atr4h": "stop 3 ATR 4h (reference)"}
CHAMP = {"BTC": {"fast": 20, "slow": 150, "ma_period": 150},
         "ETH": {"fast": 10, "slow": 150, "ma_period": 200}}
SELF_DAILY = {"df": None}   # daily candles of the coin being computed now (for the daily ATR)


def wilder_atr(c: pd.DataFrame, n: int) -> pd.Series:
    prev = c["close"].shift(1)
    tr = pd.concat([c["high"] - c["low"], (c["high"] - prev).abs(), (c["low"] - prev).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    atr.iloc[:n] = np.nan
    return atr


def stop_distance(candles: pd.DataFrame, mode: str) -> np.ndarray:
    key = ("atr", rv.fingerprint(candles), mode)
    if key not in rv._cache:
        if mode == "atr4h":
            atr = wilder_atr(candles, ATR_N)
        else:  # daily ATR, known after the close of the day
            atr = align_daily(candles.index, TF, wilder_atr(SELF_DAILY["df"], ATR_N))
        rv._cache[key] = (ATR_K * atr).to_numpy(dtype=float)
    return rv._cache[key]


def apply_stop(base: np.ndarray, close: np.ndarray, dist: np.ndarray, reenter_on_high: bool):
    """Position with an exit on the stop "peak of closes − dist". Returns (signals 0/1, number of stop triggers)."""
    out = np.zeros(len(base), dtype=int)
    in_pos, blocked, peak, block_level, stops = False, False, 0.0, 0.0, 0
    for i in range(len(base)):
        if in_pos:
            peak = max(peak, close[i])
            if base[i] == 0:
                in_pos = False
            elif not np.isnan(dist[i]) and close[i] < peak - dist[i]:
                in_pos, blocked, block_level, stops = False, True, peak, stops + 1
        else:
            if base[i] == 0:
                blocked = False
            elif not blocked or (reenter_on_high and close[i] > block_level):
                in_pos, blocked, peak = True, False, close[i]
        out[i] = int(in_pos)
    return out, stops


def signals_with_stops(candles: pd.DataFrame, fast: int, slow: int, ma_period: int, stop: str):
    base = ema_cross.signals(candles, fast=fast, slow=slow) * rv.ma_mask(candles, ma_period)
    if stop == "none":
        return base, 0
    sig, n = apply_stop(base.to_numpy(), candles["close"].to_numpy(dtype=float),
                        stop_distance(candles, stop), reenter_on_high=(stop != "newsig"))
    return pd.Series(sig, index=candles.index), n


def signals(candles: pd.DataFrame, *, fast: int, slow: int, ma_period: int, stop: str = "none") -> pd.Series:
    return signals_with_stops(candles, fast, slow, ma_period, stop)[0]


STRATEGIES["ema_ma_stop"] = types.SimpleNamespace(
    signals=signals, label=lambda p: f"{p['fast']}/{p['slow']} MA{p['ma_period']} {p.get('stop', 'none')}")


def worst_3d(equity: pd.Series) -> float:
    return float((equity / equity.shift(THREE_DAYS) - 1).min() * 100)


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['max_dd_pct']:4.0f}%"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    tr = bt["train_ratio"]

    def set_source(source, quote, coin):
        store = {}

        def load(sym):
            if sym not in store:
                store[sym] = load_candles(source, sym, "1d")
            return store[sym]
        rv.LOADER["daily"] = (lambda s: load(f"BTC/{quote}"))
        SELF_DAILY["df"] = load(f"{coin}/{quote}")
        rv._cache.clear()

    res = {}
    # ---------- 0. check: "no stop" = the bot's champion ----------
    by_id = {s.get("id", s["name"]): s for s in cfg["strategies"]}
    set_source("binance", "USDT", "BTC")
    c = load_candles("binance", "BTC/USDT", TF)
    ref = run_backtest(c, "ema_cross", by_id["champion_btc_4h"]["params"], timeframe=TF, train_ratio=tr,
                       filter=by_id["champion_btc_4h"]["filter"], load_daily=lambda s: load_candles("binance", s, "1d"), **kw)
    mine = run_backtest(c, "ema_ma_stop", CHAMP["BTC"], timeframe=TF, train_ratio=tr, **kw)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine.simulation.equity.to_numpy())
    print(f"Check that \"no stop\" matches the bot's champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("The base does not match — not computing further")

    def fixed_block(source, quote, coin, candles, segs, title):
        set_source(source, quote, coin)
        print(f"\n  {coin} — {title}")
        for stop, name in STOPS.items():
            r = run_backtest(candles, "ema_ma_stop", dict(CHAMP.get(coin, CHAMP["BTC"]), stop=stop), timeframe=TF,
                             train_ratio=tr, **kw)
            _, nstops = signals_with_stops(candles, **CHAMP.get(coin, CHAMP["BTC"]), stop=stop)
            m = {k: (segment_metrics(r.simulation, s, e, TF) if isinstance(s, int) else r.segments[s])
                 for k, (s, e) in segs.items()}
            res[(source, coin, stop)] = dict(m, worst3=worst_3d(r.simulation.equity))
            line = " | ".join(f"{k} {fmt(v)}" for k, v in m.items())
            print(f"    {name:38} {line} | worst 3 days {res[(source, coin, stop)]['worst3']:5.0f}% | "
                  f"trades {len(r.simulation.trades)}, stops {nstops}")
        bh = res[(source, coin, "none")]
        k0 = list(segs)[0]
        print(f"    {'buy & hold':38} {k0} Sharpe {bh[k0]['bh_sharpe']:.2f} / {bh[k0]['bh_max_dd_pct']:.0f}% | "
              f"worst 3 days {worst_3d(r.simulation.buy_hold):5.0f}%", flush=True)

    # ---------- 1. fixed parameters, Binance ----------
    print("\n===== 1. Fixed parameters, Binance 4h: Sharpe / drawdown =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        s = int(c.index.searchsorted(pd.Timestamp(P1[0], tz="UTC")))
        e = int(c.index.searchsorted(pd.Timestamp(P1[1], tz="UTC")))
        fixed_block("binance", "USDT", coin, c, {"all": ("full", None), "P1": (s, e), "test": ("test", None)},
                    "Binance, full period / P1 2017–2023 / test part")

    # ---------- 4. Bybit ----------
    print(f"\n===== 4. Bybit {BYBIT_START} → end =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("bybit", f"{coin}/USDT", TF, start=BYBIT_START)
        fixed_block("bybit", "USDT", coin, c, {"all": ("full", None)}, "Bybit 2022–2026")

    # ---------- 5. Bitstamp (reference) ----------
    print("\n===== 5. Bitstamp BTC/USD 2013-01 → 2017-08 (reference, the idea comes from here) =====")
    c = load_candles("bitstamp", "BTC/USD", TF, start="2013-01-01", end="2017-08-17")
    fixed_block("bitstamp", "USD", "BTC", c, {"all": ("full", None)}, "Bitstamp 2013–2017")

    # ---------- 2–3. walk-forward ----------
    print("\n===== 2–3. Walk-forward (1095/182): Sharpe / drawdown, no stop → stop 3 ATR (daily) =====", flush=True)
    coins = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]]
    for coin in coins:
        set_source("binance", "USDT", coin)
        c = load_candles("binance", f"{coin}/USDT", TF)
        line = []
        for stop in ("none", "main"):
            try:
                wf = run_walkforward(c, "ema_ma_stop", {"fast": 20, "slow": 150, "ma_period": 200, "stop": stop}, None,
                                     rv.WF_GRID, timeframe=TF, train_days=1095, test_days=182, **kw)
                res[("wf", coin, stop)] = wf.summary
                line.append(f"{wf.summary['chosen_sharpe']:5.2f} / {wf.summary['chosen_max_dd_pct']:4.0f}%")
            except ValueError:
                res[("wf", coin, stop)] = None
                line.append("not enough data")
        print(f"  {coin:5} {line[0]}  →  {line[1]}", flush=True)

    # ---------- criteria ----------
    def wf(coin, stop):
        return res[("wf", coin, stop)]

    print("\n===== Criteria (set in advance) =====")
    for x in ("BTC", "ETH"):
        a, b = wf(x, "main"), wf(x, "none")
        print(f"  {x} walk-forward: Sharpe {b['chosen_sharpe']:.2f} → {a['chosen_sharpe']:.2f}, "
              f"drawdown {b['chosen_max_dd_pct']:.0f}% → {a['chosen_max_dd_pct']:.0f}%")
    k1 = all(wf(x, "main")["chosen_sharpe"] >= wf(x, "none")["chosen_sharpe"] - 0.05
             and wf(x, "main")["chosen_max_dd_pct"] >= wf(x, "none")["chosen_max_dd_pct"] + 3 for x in ("BTC", "ETH"))
    k2 = all(res[("binance", x, "main")]["worst3"] > res[("binance", x, "none")]["worst3"] for x in ("BTC", "ETH"))
    k3 = all(res[("binance", x, "main")]["P1"]["sharpe"] >= res[("binance", x, "none")]["P1"]["sharpe"] - 0.05
             for x in ("BTC", "ETH"))
    val = [s.split("/")[0] for s in cfg["validation_symbols"]]
    pairs = [(wf(x, "main"), wf(x, "none")) for x in val if wf(x, "main") and wf(x, "none")]
    dd_ok = sum(a["chosen_max_dd_pct"] > b["chosen_max_dd_pct"] for a, b in pairs)
    sh_ok = sum(a["chosen_sharpe"] >= b["chosen_sharpe"] - 0.05 for a, b in pairs)
    k4 = dd_ok >= 2 * len(pairs) / 3 and sh_ok >= 2 * len(pairs) / 3
    k5 = all(res[("bybit", x, "main")]["all"]["sharpe"] >= res[("bybit", x, "none")]["all"]["sharpe"] - 0.05
             for x in ("BTC", "ETH"))
    for x in ("BTC", "ETH"):
        print(f"  {x} worst 3 days: {res[('binance', x, 'none')]['worst3']:.0f}% → {res[('binance', x, 'main')]['worst3']:.0f}%; "
              f"P1 Sharpe {res[('binance', x, 'none')]['P1']['sharpe']:.2f} → {res[('binance', x, 'main')]['P1']['sharpe']:.2f}; "
              f"Bybit Sharpe {res[('bybit', x, 'none')]['all']['sharpe']:.2f} → {res[('bybit', x, 'main')]['all']['sharpe']:.2f}")
    print(f"  1. walk-forward BTC and ETH: Sharpe ≥ −0.05 and drawdown smaller by 3 pp — {'yes' if k1 else 'no'}")
    print(f"  2. worst 3 days smaller on BTC and ETH — {'yes' if k2 else 'no'}")
    print(f"  3. P1 Sharpe ≥ −0.05 on BTC and ETH — {'yes' if k3 else 'no'}")
    print(f"  4. validation coins: drawdown smaller on {dd_ok} of {len(pairs)}, Sharpe no worse (−0.05) on {sh_ok} of {len(pairs)} "
          f"(need ≥ 2/3) — {'yes' if k4 else 'no'}")
    print(f"  5. Bybit Sharpe ≥ −0.05 on BTC and ETH — {'yes' if k5 else 'no'}")
    print(f"  RESULT: {'ACCEPTED AS A CANDIDATE' if k1 and k2 and k3 and k4 and k5 else 'REJECTED'}")


if __name__ == "__main__":
    main()
