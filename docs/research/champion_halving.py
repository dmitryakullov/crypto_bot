"""The champion with the halving filter (H) and without it. Protocol and conclusions — docs/research/champion_halving.md.

Run from the project root (needs Binance/Bybit 4h candles and BTC 1d: python -m bot download, --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/champion_halving.py
The backtest journal is not written.
"""

import itertools
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from bot.backtest import segment_metrics, simulate, split_index  # noqa: E402
from bot.config import load_config, strategy_id  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import compute_filter  # noqa: E402
from bot.filters.halving_cycle import bear_windows  # noqa: E402
from bot.strategy import compute_signals  # noqa: E402
from bot.walkforward import _curve_stats, _stitch, fold_ranges, run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
HALVING = {"name": "halving_cycle", "params": {"bear_start_months": 18, "bear_end_months": 30}}
WINDOWS = [(1095, 182), (730, 91), (1460, 365)]
CHAMP = {"BTC/USDT": (20, 150, 150), "ETH/USDT": (10, 150, 200)}
BYBIT_START = pd.Timestamp("2022-01-01", tz="UTC")


def ma(period: int) -> dict:
    return {"name": "ma_regime", "params": {"period": period, "reference_symbol": "BTC/USDT"}}


def signal(c: pd.DataFrame, fast: int, slow: int, period: int, load_daily, with_h: bool) -> pd.Series:
    s = compute_signals("ema_cross", c, {"fast": fast, "slow": slow}) * compute_filter(ma(period), c, TF, load_daily)
    if with_h:
        s = s * compute_filter(HALVING, c, TF, None)
    return s


def walkforward(c, grid, train, test, kw, with_h: bool) -> dict:
    """The same procedure as run_walkforward: selection by training Sharpe, stitching the test pieces."""
    sims = [simulate(c, signal(c, f, s, p, kw["load_daily"], with_h), initial_capital=kw["capital"],
                     fee_rate=kw["fee"], slippage_rate=kw["slip"])
            for f, s, p in itertools.product(grid["fast"], grid["slow"], grid["filter.period"])]
    chosen, ranges = [], []
    for tr_s, tr_e, te_s, te_e in fold_ranges(c.index, TF, train, test):
        scores = [segment_metrics(sim, tr_s, tr_e, TF)["sharpe"] for sim in sims]
        chosen.append(sims[int(np.argmax(scores))])
        ranges.append((te_s, te_e))
    return _curve_stats(_stitch(chosen, ranges, "equity", kw["capital"]), kw["capital"], TF)


def fixed(c, fast, slow, period, kw, with_h: bool, start=None) -> dict:
    sig = signal(c, fast, slow, period, kw["load_daily"], with_h)
    if start is not None:
        keep = c.index >= start
        c, sig = c[keep], sig[keep]
    sim = simulate(c, sig, initial_capital=kw["capital"], fee_rate=kw["fee"], slippage_rate=kw["slip"])
    n = len(c)
    return {"full": segment_metrics(sim, 0, n, TF), "test": segment_metrics(sim, split_index(n, 0.7), n, TF)}


def fmt(m: dict, pre: str = "") -> str:
    return (f"{m[pre + 'return_pct']:>+8.0f}% {m[pre + 'max_dd_pct']:>6.1f}% {m[pre + 'sharpe']:>5.2f}")


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    grid = next(s for s in cfg["strategies"] if strategy_id(s) == "ema_cross_ma200")["grid"]
    kw = dict(capital=1000, fee=bt["fee_rate"], slip=bt["slippage_rate"],
              load_daily=lambda s: load_candles("binance", s, "1d"))
    res = {}

    # 0. where H changes anything at all
    print("=== Where the calendar changes the champion's position (fixed parameters, Binance) ===")
    for coin, (f, s, p) in CHAMP.items():
        c = load_candles("binance", coin, TF)
        base = signal(c, f, s, p, kw["load_daily"], False)
        for st, en in bear_windows(18, 30):
            m = (c.index >= st) & (c.index < en)
            if m.any():
                print(f"  {coin} {st.date()} → {en.date()}: champion in position {base[m].mean() * 100:.0f}% of the time"
                      f" (H closes these candles); price over the window {c['close'][m].iloc[-1] / c['close'][m].iloc[0] * 100 - 100:+.0f}%")

    # 1. walk-forward
    print("\n=== 1. Walk-forward (return / drawdown / Sharpe) ===")
    for coin in CHAMP:
        c = load_candles("binance", coin, TF)
        for train, test in WINDOWS:
            a = walkforward(c, grid, train, test, kw, False)
            b = walkforward(c, grid, train, test, kw, True)
            res[("wf", coin, train)] = (a, b)
            print(f"  {coin} {train}/{test}:  champion {fmt(a)}   + halving {fmt(b)}")
        if True:  # check our own procedure against run_walkforward on the main windows
            ref = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 50}, ma(200), grid, timeframe=TF,
                                  initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
                                  train_days=1095, test_days=182, load_daily=kw["load_daily"]).summary
            print(f"    check against run_walkforward 1095/182: Sharpe {ref['chosen_sharpe']:.2f}")

    # 2. fixed parameters, Binance
    print("\n=== 2. The champion's fixed parameters, Binance (full history | test part 30%) ===")
    for coin, (f, s, p) in CHAMP.items():
        c = load_candles("binance", coin, TF)
        a, b = fixed(c, f, s, p, kw, False), fixed(c, f, s, p, kw, True)
        print(f"  {coin}: champion {fmt(a['full'])} | {fmt(a['test'])}")
        print(f"  {'':9} + halving {fmt(b['full'])} | {fmt(b['test'])}   (buy & hold full: {a['full']['buy_hold_pct']:+.0f}%)")

    # 3. Bybit
    print("\n=== 3. Bybit 2022 → (fixed parameters; filters on Bybit daily BTC) ===")
    kw_by = dict(kw, load_daily=lambda s: load_candles("bybit", s, "1d"))
    for coin, (f, s, p) in CHAMP.items():
        c = load_candles("bybit", coin, TF)
        a, b = fixed(c, f, s, p, kw_by, False, BYBIT_START), fixed(c, f, s, p, kw_by, True, BYBIT_START)
        res[("bybit", coin)] = (a["full"], b["full"])
        print(f"  {coin}: champion {fmt(a['full'])}   + halving {fmt(b['full'])}")

    # 4. validation coins
    print("\n=== 4. Validation coins, champion_btc_4h parameters, full history ===")
    f, s, p = CHAMP["BTC/USDT"]
    wins = 0
    coins = [x for x in cfg["validation_symbols"] if not x.startswith("PAXG")]
    for coin in coins:
        c = load_candles("binance", coin, TF)
        a, b = fixed(c, f, s, p, kw, False)["full"], fixed(c, f, s, p, kw, True)["full"]
        wins += int(b["sharpe"] > a["sharpe"])
        print(f"  {coin:<10} champion {fmt(a)}   + halving {fmt(b)}   {'H better' if b['sharpe'] > a['sharpe'] else ''}")
    print(f"  H better by Sharpe on {wins} of {len(coins)}")

    # criteria
    print("\n=== Criteria (written in advance) ===")
    wf_ok = True
    for coin in CHAMP:
        n_better = sum(res[("wf", coin, t)][1]["sharpe"] > res[("wf", coin, t)][0]["sharpe"] for t, _ in WINDOWS)
        dd_ok = all(res[("wf", coin, t)][1]["max_dd_pct"] >= res[("wf", coin, t)][0]["max_dd_pct"] - 5 for t, _ in WINDOWS)
        print(f"  walk-forward {coin}: H better by Sharpe in {n_better} of 3, drawdown no worse by 5 pp: {'yes' if dd_ok else 'no'}")
        wf_ok &= n_better >= 2 and dd_ok
    by_ok = all(res[("bybit", coin)][1]["sharpe"] > res[("bybit", coin)][0]["sharpe"] for coin in CHAMP)
    val_ok = wins >= 9
    print(f"  walk-forward: {'YES' if wf_ok else 'no'};  Bybit: {'YES' if by_ok else 'no'};"
          f"  validation coins ({wins}/13 ≥ 9): {'YES' if val_ok else 'no'}")
    print(f"  RESULT: H {'BETTER (a candidate, needs a check on the future)' if wf_ok and by_ok and val_ok else 'not better than the champion'}")


if __name__ == "__main__":
    main()
