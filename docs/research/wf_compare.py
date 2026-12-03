"""Walk-forward: the champion procedure against fixed parameters from stock indices.
Procedure and criteria — docs/research/wf_compare.md.

Run from the project root (BTC/ETH 4h and BTC 1d candles needed: python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/wf_compare.py
The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from bot.backtest import segment_metrics, simulate  # noqa: E402
from bot.config import load_config, strategy_id  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import compute_filter  # noqa: E402
from bot.strategy import compute_signals  # noqa: E402
from bot.walkforward import _curve_stats, _stitch, fold_ranges, run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
WINDOWS = [(1095, 182), (730, 91), (1460, 365)]
FIXED = {
    "F6 (5/150 no filter)": (5, 150, None),
    "F6f (60/125+MA250)": (60, 125, 250),
    "FS (60/200+MA200)": (60, 200, 200),
}
CHAMP_FIXED = {"BTC/USDT": (20, 150, 150), "ETH/USDT": (10, 150, 200)}
WIDE = {"fast": [5, 10, 15, 20, 30, 40, 50, 60], "slow": [50, 75, 100, 125, 150, 200, 250, 300],
        "filter.period": [50, 100, 150, 200, 250, 300]}


def flt(ma):
    return None if ma is None else {"name": "ma_regime", "params": {"period": ma, "reference_symbol": "BTC/USDT"}}


def wide_walkforward(c, train, test, kw) -> dict:
    """The same procedure as run_walkforward (selection by training Sharpe, stitching of tests), but over
    a wide grid of valid variants only (fast < slow): run_walkforward iterates over the full
    product of the grid and crashes on fast >= slow."""
    sims = []
    for f in WIDE["fast"]:
        for sl in WIDE["slow"]:
            if f >= sl:
                continue
            sig = compute_signals("ema_cross", c, {"fast": f, "slow": sl})
            for ma in WIDE["filter.period"]:
                s = sig * compute_filter(flt(ma), c, "4h", kw["load_daily"])
                sims.append(simulate(c, s, initial_capital=kw["initial_capital"],
                                     fee_rate=kw["fee_rate"], slippage_rate=kw["slippage_rate"]))
    folds = fold_ranges(c.index, "4h", train, test)
    chosen, ranges = [], []
    for tr_s, tr_e, te_s, te_e in folds:
        scores = [segment_metrics(sim, tr_s, tr_e, "4h")["sharpe"] for sim in sims]
        chosen.append(sims[int(np.argmax(scores))])
        ranges.append((te_s, te_e))
    stats = _curve_stats(_stitch(chosen, ranges, "equity", kw["initial_capital"]), kw["initial_capital"], "4h")
    return {f"chosen_{k}": v for k, v in stats.items()} | {"combos": len(sims)}


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    base = next(s for s in cfg["strategies"] if strategy_id(s) == "ema_cross_ma200")
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
              load_daily=lambda s: load_candles("binance", s, "1d"), timeframe="4h")
    table = {}
    for coin in ("BTC/USDT", "ETH/USDT"):
        c = load_candles("binance", coin, "4h")
        for train, test in WINDOWS:
            wkw = dict(kw, train_days=train, test_days=test)
            res = run_walkforward(c, "ema_cross", base["params"], base["filter"], base["grid"], **wkw)
            s = res.summary
            rows = {"W (procedure, 36)": ("chosen", s), "buy & hold": ("buy_hold", s)}
            if (train, test) == (1095, 182):
                # wide grid: main windows only (expensive)
                wide = wide_walkforward(c, train, test, kw)
                rows[f"W{wide['combos']} (procedure, wide)"] = ("chosen", wide)
            fixed = dict(FIXED, **{"FC (champion fixed)": CHAMP_FIXED[coin]})
            for name, (f, sl, ma) in fixed.items():
                r = run_walkforward(c, "ema_cross", {"fast": f, "slow": sl}, flt(ma), {"fast": [f]}, **wkw)
                rows[name] = ("chosen", r.summary)
            print(f"\n=== {coin} 4h, windows {train}/{test} days, test {s['period_start']:%Y-%m-%d} → "
                  f"{s['period_end']:%Y-%m-%d} ({s['folds']} steps) ===")
            print(f"  {'':28}{'Return':>10}{'Annual':>9}{'Drawdown':>10}{'Sharpe':>8}")
            for name, (key, summ) in rows.items():
                print(f"  {name:28}{summ[key + '_return_pct']:>+9.0f}%{summ[key + '_cagr_pct']:>+8.1f}%"
                      f"{summ[key + '_max_dd_pct']:>9.1f}%{summ[key + '_sharpe']:>8.2f}")
                table[(coin, train, name)] = (summ[key + "_sharpe"], summ[key + "_max_dd_pct"])

    print("\n=== Criteria (set in advance) ===")
    for name in FIXED:
        comp = better_cnt = 0
        dd_ok = True
        comp_all = True
        for coin in ("BTC/USDT", "ETH/USDT"):
            wins = 0
            for train, _ in WINDOWS:
                fs, fd = table[(coin, train, name)]
                ws, wd = table[(coin, train, "W (procedure, 36)")]
                comp_all &= fs >= ws - 0.05 and fd >= wd - 5
                dd_ok &= fd >= wd - 5
                wins += int(fs > ws)
            better_cnt += int(wins >= 2)
        comp = comp_all
        better = better_cnt == 2 and dd_ok
        print(f"  {name}: competitive with the procedure — {'YES' if comp else 'no'}; better than the procedure — {'YES' if better else 'no'}")


if __name__ == "__main__":
    main()
