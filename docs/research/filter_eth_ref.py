"""Hypothesis: for altcoins the filter on ETH is better than the filter on BTC. Procedure and criteria —
docs/research/filter_eth_ref.md.

Run from the project root (needs 4h and 1d candles: python -m bot download and download --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/filter_eth_ref.py
The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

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
REF = {"E": "ETH/USDT", "B": "BTC/USDT", "N": None}
WF_GRID = {"fast": [10, 20, 30], "slow": [50, 100, 150]}
WF_MA = [100, 150, 200, 250]


def flt(kind, period=200):
    ref = REF[kind]
    return None if ref is None else {"name": "ma_regime", "params": {"period": period, "reference_symbol": ref}}


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    daily = {}

    def load_daily(sym):
        if sym not in daily:
            daily[sym] = load_candles("binance", sym, "1d")
        return daily[sym]

    coins = cfg["validation_symbols"] + ["BTC/USDT"]
    wf, fixed = {}, {}
    print(f"{'coin':6} | walk-forward Sharpe / drawdown: E (ETH) | B (BTC) | N (none) || fixed P1 Sharpe 20/150 and 5/150: E / B / N")
    for coin in coins:
        c = load_candles("binance", coin, "4h")
        s = int(c.index.searchsorted(pd.Timestamp(P1[0], tz="UTC")))
        e = int(c.index.searchsorted(pd.Timestamp(P1[1], tz="UTC")))
        for kind in REF:
            try:
                if kind == "N":
                    res = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, None, WF_GRID, timeframe="4h",
                                          train_days=1095, test_days=182, load_daily=load_daily, **kw)
                else:
                    res = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, flt(kind),
                                          dict(WF_GRID, **{"filter.period": WF_MA}), timeframe="4h",
                                          train_days=1095, test_days=182, load_daily=load_daily, **kw)
                wf[(coin, kind)] = res.summary
            except ValueError:
                wf[(coin, kind)] = None
            for f, sl in PAIRS:
                r = run_backtest(c, "ema_cross", {"fast": f, "slow": sl}, timeframe="4h", filter=flt(kind),
                                 load_daily=load_daily, train_ratio=bt["train_ratio"], **kw)
                fixed[(coin, (f, sl), kind)] = {
                    "P1": segment_metrics(r.simulation, s, e, "4h") if e - s > 2 else None,
                    "test": r.segments["test"], "full": r.segments["full"]}
        w = " | ".join(f"{wf[(coin, k)]['chosen_sharpe']:.2f} / {wf[(coin, k)]['chosen_max_dd_pct']:.0f}%"
                       if wf[(coin, k)] else "—" for k in REF)
        p = " ; ".join(" / ".join(f"{fixed[(coin, pr, k)]['P1']['sharpe']:.2f}" if fixed[(coin, pr, k)]['P1'] else "—"
                                  for k in REF) for pr in PAIRS)
        print(f"{coin.split('/')[0]:6} | {w} || {p}", flush=True)

    val = cfg["validation_symbols"]
    have = [c for c in val if wf[(c, "E")] and wf[(c, "B")]]
    e_better = sum(wf[(c, "E")]["chosen_sharpe"] > wf[(c, "B")]["chosen_sharpe"] for c in have)
    dd_ok = sum(wf[(c, "E")]["chosen_max_dd_pct"] >= wf[(c, "B")]["chosen_max_dd_pct"] - 5 for c in have)
    e_vs_n = sum(wf[(c, "E")]["chosen_sharpe"] > wf[(c, "N")]["chosen_sharpe"] for c in have if wf[(c, "N")])
    print("\n===== Fixed parameters: on how many validation coins E beats B by Sharpe =====")
    for part in ("P1", "test", "full"):
        cells = []
        for pr in PAIRS:
            items = [c for c in val if fixed[(c, pr, "E")][part] is not None]
            k = sum(fixed[(c, pr, "E")][part]["sharpe"] > fixed[(c, pr, "B")][part]["sharpe"] for c in items)
            cells.append(f"{pr[0]}/{pr[1]} — {k} of {len(items)}")
        print(f"  {part:5}: " + ", ".join(cells))
    print("\n===== Criteria (set in advance), walk-forward =====")
    print(f"  E beats B by Sharpe: {e_better} of {len(have)}; E drawdown no worse than B by more than 5 pp: {dd_ok} of {len(have)}")
    print(f"  E beats N by Sharpe: {e_vs_n} of {len(have)}")
    ok = e_better >= 2 * len(have) / 3 and dd_ok >= 2 * len(have) / 3
    print(f"  Hypothesis confirmed — {'YES' if ok else 'no'}")


if __name__ == "__main__":
    main()
