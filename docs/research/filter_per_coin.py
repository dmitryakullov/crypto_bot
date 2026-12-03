"""Hypothesis: the MA filter helps BTC, but not ETH and altcoins. Procedure and criteria —
docs/research/filter_per_coin.md.

Run from the project root (needs 4h and 1d candles: python -m bot download and download --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/filter_per_coin.py
The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest, segment_metrics  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
P1 = ("2017-08-17", "2023-11-28")
PAIRS = [(20, 150), (5, 150)]
FILTERS = ("N", "B", "O")
WF_GRID = {"fast": [10, 20, 30], "slow": [50, 100, 150]}
WF_MA = [100, 150, 200, 250]


def flt(kind, coin, period=200):
    if kind == "N":
        return None
    ref = "BTC/USDT" if kind == "B" else coin
    return {"name": "ma_regime", "params": {"period": period, "reference_symbol": ref}}


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    daily = {}

    def load_daily(sym):
        if sym not in daily:
            daily[sym] = load_candles("binance", sym, "1d")
        return daily[sym]

    coins = ["BTC/USDT", "ETH/USDT"] + cfg["validation_symbols"]
    fixed, wf = {}, {}
    for coin in coins:
        c = load_candles("binance", coin, "4h")
        s = int(c.index.searchsorted(pd.Timestamp(P1[0], tz="UTC")))
        e = int(c.index.searchsorted(pd.Timestamp(P1[1], tz="UTC")))
        name = coin.split("/")[0]
        line = []
        for f, sl in PAIRS:
            for kind in FILTERS:
                r = run_backtest(c, "ema_cross", {"fast": f, "slow": sl}, timeframe="4h", filter=flt(kind, coin),
                                 load_daily=load_daily, train_ratio=bt["train_ratio"], **kw)
                p1 = segment_metrics(r.simulation, s, e, "4h") if e - s > 2 else None
                fixed[(coin, (f, sl), kind)] = {"full": r.segments["full"], "test": r.segments["test"], "P1": p1}
            line.append(f"{f}/{sl}: " + " ".join(
                f"{k} {fixed[(coin, (f, sl), k)]['full']['sharpe']:.2f}" for k in FILTERS))
        # walk-forward of the procedure with each filter type
        for kind in FILTERS:
            try:
                if kind == "N":
                    res = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, None, WF_GRID,
                                          timeframe="4h", train_days=1095, test_days=182,
                                          load_daily=load_daily, **kw)
                else:
                    res = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, flt(kind, coin),
                                          dict(WF_GRID, **{"filter.period": WF_MA}), timeframe="4h",
                                          train_days=1095, test_days=182, load_daily=load_daily, **kw)
                wf[(coin, kind)] = res.summary
            except ValueError:
                wf[(coin, kind)] = None
        w = " ".join(f"{k} {wf[(coin, k)]['chosen_sharpe']:.2f}/{wf[(coin, k)]['chosen_max_dd_pct']:.0f}%"
                     if wf[(coin, k)] else f"{k} —" for k in FILTERS)
        print(f"{name:5} full period Sharpe | {' | '.join(line)} || walk-forward Sharpe/drawdown: {w}", flush=True)

    # ---------- tables by segment ----------
    for part in ("P1", "test", "full"):
        print(f"\n===== Fixed parameters, segment {part}: Sharpe (drawdown) N / B / O =====")
        for coin in coins:
            cells = []
            for pair in PAIRS:
                m = [fixed[(coin, pair, k)][part] for k in FILTERS]
                if m[0] is None:
                    cells.append(f"{pair[0]}/{pair[1]}: no data")
                    continue
                cells.append(f"{pair[0]}/{pair[1]}: " + " / ".join(
                    f"{x['sharpe']:.2f} ({x['max_dd_pct']:.0f}%)" for x in m))
            bh = fixed[(coin, PAIRS[0], "N")][part]
            bhs = f"B&H {bh['bh_sharpe']:.2f} ({bh['bh_max_dd_pct']:.0f}%)" if bh else ""
            print(f"  {coin.split('/')[0]:5} {bhs:18} | " + " | ".join(cells))

    # ---------- criteria ----------
    val = cfg["validation_symbols"]

    def share(pred, items):
        ok = [pred(x) for x in items]
        ok = [x for x in ok if x is not None]
        return sum(ok), len(ok)

    def wf_sh(coin, k):
        return wf[(coin, k)]["chosen_sharpe"] if wf[(coin, k)] else None

    c1 = (wf_sh("BTC/USDT", "B") > wf_sh("BTC/USDT", "N")
          and all(fixed[("BTC/USDT", p, "B")]["P1"]["sharpe"] > fixed[("BTC/USDT", p, "N")]["P1"]["sharpe"]
                  for p in PAIRS))
    n_wf, t_wf = share(lambda c: None if wf_sh(c, "N") is None or wf_sh(c, "B") is None
                       else wf_sh(c, "N") > wf_sh(c, "B"), val)
    p1_ok = []
    for p in PAIRS:
        k, t = share(lambda c: None if fixed[(c, p, "N")]["P1"] is None
                     else fixed[(c, p, "N")]["P1"]["sharpe"] > fixed[(c, p, "B")]["P1"]["sharpe"], val)
        p1_ok.append((k, t))
    c2 = t_wf and n_wf >= 2 * t_wf / 3 and all(t and k >= 2 * t / 3 for k, t in p1_ok)
    o_vs_n, t_on = share(lambda c: None if wf_sh(c, "O") is None or wf_sh(c, "N") is None
                         else wf_sh(c, "O") >= wf_sh(c, "N") - 0.05, val)
    o_vs_b, t_ob = share(lambda c: None if wf_sh(c, "O") is None or wf_sh(c, "B") is None
                         else wf_sh(c, "O") > wf_sh(c, "B"), val)
    dd_b, t_dd = share(lambda c: None if wf[(c, "N")] is None or wf[(c, "B")] is None
                       else wf[(c, "B")]["chosen_max_dd_pct"] > wf[(c, "N")]["chosen_max_dd_pct"], val)
    print("\n===== Criteria (set in advance) =====")
    print(f"  BTC: B beats N (walk-forward and P1 of both pairs) — {'yes' if c1 else 'no'}")
    print(f"  validation coins: N beats B in walk-forward on {n_wf} of {t_wf}; on P1: "
          + ", ".join(f"{p[0]}/{p[1]} — {k} of {t}" for p, (k, t) in zip(PAIRS, p1_ok)))
    print(f"  H1 confirmed — {'YES' if c1 and c2 else 'no'}")
    print(f"  validation coins: O no worse than N (−0.05) on {o_vs_n} of {t_on}; O beats B on {o_vs_b} of {t_ob}")
    print(f"  H2 confirmed — {'YES' if t_on and o_vs_n >= 2 * t_on / 3 and o_vs_b >= 2 * t_ob / 3 else 'no'}")
    print(f"  drawdown in walk-forward: with filter B it is smaller than without a filter on {dd_b} of {t_dd} validation coins")
    eth = {k: wf[("ETH/USDT", k)] for k in FILTERS}
    print("  ETH walk-forward: " + ", ".join(f"{k} Sharpe {v['chosen_sharpe']:.2f} drawdown {v['chosen_max_dd_pct']:.0f}%"
                                             for k, v in eth.items()))


if __name__ == "__main__":
    main()
