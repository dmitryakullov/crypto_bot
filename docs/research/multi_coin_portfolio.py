"""Hypothesis: the champion's portfolio on many coins is better than on BTC + ETH. Procedure and criteria —
docs/research/multi_coin_portfolio.md.

Run from the project root (needs 4h and 1d candles: python -m bot download and download --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/multi_coin_portfolio.py
The backtest journal is not written.
"""

import sys
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import YEAR_MS, max_drawdown_pct, run_backtest, sharpe_ratio  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles, timeframe_to_ms  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
P1 = ("2017-08-17", "2023-11-28")
INFO_START = "2023-11-28"          # reference: all coins of set C are already in walk-forward
ANCHOR = pd.Timestamp("2017-08-17", tz="UTC")
REBALANCE_DAYS = 182
WF_GRID = {"fast": [10, 20, 30], "slow": [50, 100, 150], "filter.period": [100, 150, 200, 250]}

SET_A = ["BTC", "ETH"]
SET_B = ["BTC", "ETH", "BNB", "NEO", "LTC", "ADA", "XRP", "EOS", "XLM", "TRX", "ETC"]
EXCLUDED = {"PAXG", "DOGE"}  # not crypto / a memecoin (#4)


def flt(period):
    return {"name": "ma_regime", "params": {"period": period, "reference_symbol": "BTC/USDT"}}


def ts(x) -> pd.Timestamp:
    t = pd.Timestamp(x)
    return t if t.tzinfo else t.tz_localize("UTC")


def portfolio(curves: dict, start, end, cost_rate: float) -> tuple[pd.Series, pd.Series]:
    """curves: coin -> sub-account value curve (any scale). Equal shares, rebalancing every
    REBALANCE_DAYS from ANCHOR; a coin enters at the nearest rebalancing after its first point,
    after its last point its sub-account stands (in USDT at the last price) until the next rebalancing.
    Returns (portfolio value, number of coins in the portfolio) on 4h candles."""
    start, end = ts(start), ts(end)
    cut = {k: v[(v.index >= start) & (v.index < end)] for k, v in curves.items()}
    cut = {k: v for k, v in cut.items() if len(v) > 1}
    index = pd.DatetimeIndex(sorted(set().union(*[set(v.index) for v in cut.values()])))
    first = {k: v.index[0] for k, v in cut.items()}
    last = {k: v.index[-1] for k, v in cut.items()}
    table = pd.DataFrame({k: v.reindex(index).ffill() for k, v in cut.items()})
    ratio = (table / table.shift(1)).fillna(1.0).to_numpy()

    k = int(np.ceil((index[0] - ANCHOR) / pd.Timedelta(days=REBALANCE_DAYS)))
    dates = [index[0]] + [ANCHOR + pd.Timedelta(days=REBALANCE_DAYS * j) for j in range(max(k, 1), 1000)]
    reb_pos = sorted({int(index.searchsorted(d)) for d in dates if d <= index[-1]})
    reb_set = set(reb_pos)

    coins = list(table.columns)
    v = np.zeros(len(coins))
    values, counts = np.empty(len(index)), np.empty(len(index))
    cash = 1000.0  # no coins yet
    for i, t in enumerate(index):
        if i > 0:
            v = v * ratio[i]
        if i in reb_set:
            total = v.sum() + cash
            live = np.array([first[c] <= t < last[c] for c in coins])
            if live.any():
                target = np.where(live, total / live.sum(), 0.0)
                cost = np.abs(target - v).sum() * cost_rate
                target = np.where(live, (total - cost) / live.sum(), 0.0)
                v, cash = target, 0.0
        values[i] = v.sum() + cash
        counts[i] = (v > 0).sum()
    return pd.Series(values, index=index), pd.Series(counts, index=index)


def stats(curve: pd.Series) -> dict:
    arr = curve.to_numpy()
    years = len(arr) * timeframe_to_ms(TF) / YEAR_MS
    total = arr[-1] / arr[0] - 1
    return {"ret": total * 100, "cagr": ((1 + total) ** (1 / years) - 1) * 100,
            "dd": max_drawdown_pct(arr), "sharpe": sharpe_ratio(arr, YEAR_MS / timeframe_to_ms(TF))}


def avg_corr(curves: dict, start, end) -> float:
    start, end = ts(start), ts(end)
    daily = pd.DataFrame({k: v[(v.index >= start) & (v.index < end)].resample("1D").last().pct_change()
                          for k, v in curves.items()})
    c = daily.corr(min_periods=180)
    vals = [c.loc[a, b] for a, b in combinations(c.columns, 2) if not np.isnan(c.loc[a, b])]
    return float(np.mean(vals)) if vals else float("nan")


def half_in_market(curves: dict, start, end) -> float:
    """Share of candles when at least half of the sub-accounts are in the coin (in USDT the curve does not change)."""
    start, end = ts(start), ts(end)
    pos = pd.DataFrame({k: (v.diff() != 0).where(v.index >= v.index[0])
                        for k, v in ((k, v[(v.index >= start) & (v.index < end)]) for k, v in curves.items())
                        if len(v) > 1})
    live = pos.notna().sum(axis=1)
    inpos = pos.fillna(False).astype(bool).sum(axis=1)
    ok = live > 0
    return float((inpos[ok] >= live[ok] / 2).mean() * 100)


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    cost_rate = bt["fee_rate"] + bt["slippage_rate"]
    by_id = {s.get("id", s["name"]): s for s in cfg["strategies"]}
    champ = {"BTC": by_id["champion_btc_4h"], "ETH": by_id["champion_eth_4h"]}
    daily = {}

    def load_daily(sym):
        if sym not in daily:
            daily[sym] = load_candles("binance", sym, "1d")
        return daily[sym]

    set_c = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]
                              if s.split("/")[0] not in EXCLUDED]
    sets = {"A": SET_A, "B": SET_B, "C": set_c}
    print(f"Set C ({len(set_c)}): {', '.join(set_c)}", flush=True)

    fixed_s, fixed_bh, wf_s, wf_bh = {}, {}, {}, {}
    for coin in set_c:
        c = load_candles("binance", f"{coin}/USDT", TF)
        ch = champ.get(coin, champ["BTC"])
        r = run_backtest(c, "ema_cross", ch["params"], timeframe=TF, filter=ch["filter"],
                         load_daily=load_daily, train_ratio=bt["train_ratio"], **kw)
        fixed_s[coin], fixed_bh[coin] = r.simulation.equity, r.simulation.buy_hold
        res = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, flt(200), WF_GRID, timeframe=TF,
                              train_days=1095, test_days=182, load_daily=load_daily, **kw)
        wf_s[coin], wf_bh[coin] = res.curves["chosen"], res.curves["buy_hold"]
        print(f"  {coin:5} data {c.index[0]:%Y-%m} → {c.index[-1]:%Y-%m}; walk-forward from "
              f"{wf_s[coin].index[0]:%Y-%m}, Sharpe {res.summary['chosen_sharpe']:.2f}", flush=True)

    wf_start = wf_s["BTC"].index[0]
    end = max(v.index[-1] for v in fixed_s.values()) + pd.Timedelta(hours=4)
    checks = {"P1": (fixed_s, fixed_bh, *P1),
              "WF": (wf_s, wf_bh, wf_start, end),
              "WF from 2023-11 (reference)": (wf_s, wf_bh, INFO_START, end)}

    results = {}
    for cname, (cs, cb, s, e) in checks.items():
        print(f"\n===== {cname}: {pd.Timestamp(s):%Y-%m-%d} → {pd.Timestamp(e):%Y-%m-%d} =====")
        print(f"  {'set':6} {'coins':>5} | {'strategy: return / drawdown / Sharpe':38} | "
              f"{'B&H of the same coins':30} | corr. | ≥½ in the coin")
        rows = {"BTC alone": ["BTC"], **sets}
        for name, coins in rows.items():
            ps, n = portfolio({k: cs[k] for k in coins}, s, e, cost_rate)
            pb, _ = portfolio({k: cb[k] for k in coins}, s, e, cost_rate)
            a, b = stats(ps), stats(pb)
            corr = avg_corr({k: cs[k] for k in coins}, s, e) if len(coins) > 1 else float("nan")
            half = half_in_market({k: cs[k] for k in coins}, s, e)
            results[(cname, name)] = (a, b)
            print(f"  {name:6} {int(n.iloc[-1]):>3}/{len(coins):<2}| {a['ret']:+9.0f}% / {a['dd']:5.0f}% / {a['sharpe']:5.2f}"
                  f"{'':10} | {b['ret']:+8.0f}% / {b['dd']:5.0f}% / {b['sharpe']:5.2f} | "
                  f"{corr:5.2f} | {half:4.0f}%")

    print("\n===== Criteria (set in advance) =====")
    for x in ("B", "C"):
        verdicts = []
        for cname in ("P1", "WF"):
            ax, _ = results[(cname, "A")]
            sx, bx = results[(cname, x)]
            better = sx["sharpe"] >= ax["sharpe"] + 0.05 and sx["dd"] >= ax["dd"] - 5
            not_worse = sx["sharpe"] >= ax["sharpe"] - 0.05 and sx["dd"] >= ax["dd"] - 5
            verdicts.append("better" if better else "not worse" if not_worse else "worse")
            beats_bh = sx["sharpe"] > bx["sharpe"] and sx["dd"] > bx["dd"]
            print(f"  {x} vs A, {cname}: Sharpe {sx['sharpe']:.2f} vs {ax['sharpe']:.2f}, "
                  f"drawdown {sx['dd']:.0f}% vs {ax['dd']:.0f}% → {verdicts[-1]}; "
                  f"better than B&H of the same coins (Sharpe and drawdown) — {'yes' if beats_bh else 'no'}")
        final = ("BETTER THAN A" if all(v == "better" for v in verdicts)
                 else "NOT WORSE THAN A" if all(v in ("better", "not worse") for v in verdicts) else "WORSE THAN A")
        print(f"  Outcome for set {x}: {final}")


if __name__ == "__main__":
    main()
