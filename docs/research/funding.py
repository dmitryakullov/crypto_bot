"""Funding: an overheating filter for the champion (part A) and the income of "spot + short futures" (part B).
Procedure and criteria — docs/research/funding.md. Data first: docs/research/funding_fetch.py.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/funding.py
The backtest journal is not written.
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

import rel_volume as rv  # noqa: E402
from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import align_daily  # noqa: E402
from bot.strategy import STRATEGIES, ema_cross  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402
from grid_vote import stats  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
HOT_DAILY = 0.0015     # 0.15% per day = 0.05% per 8 hours
WINDOW = 7
CHAMP = {"BTC": {"fast": 20, "slow": 150, "ma_period": 150}, "ETH": {"fast": 10, "slow": 150, "ma_period": 200}}
DATA = ROOT / "data" / "funding" / "binance"
FUND = {"daily": None}


def daily_funding(coin: str) -> pd.Series:
    df = pd.read_csv(DATA / f"{coin}-USDT.csv")
    t = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df["funding_rate"].groupby(t.dt.floor("D")).sum()


def hot_flag(daily: pd.Series) -> pd.Series:
    return daily.rolling(WINDOW).mean() > HOT_DAILY


def fund_mask(candles: pd.DataFrame) -> pd.Series:
    key = ("fund", rv.fingerprint(candles))
    if key not in rv._cache:
        ok = (~hot_flag(FUND["daily"])).astype(float)
        rv._cache[key] = align_daily(candles.index, TF, ok).fillna(1).astype(int)   # before funding starts the filter does not interfere
    return rv._cache[key]


def signals(candles: pd.DataFrame, *, fast: int, slow: int, ma_period: int, fund: bool = False) -> pd.Series:
    base = ema_cross.signals(candles, fast=fast, slow=slow) * rv.ma_mask(candles, ma_period)
    return (base * fund_mask(candles)).astype(int) if fund else base


STRATEGIES["ema_ma_fund"] = types.SimpleNamespace(
    signals=signals, label=lambda p: f"{p['fast']}/{p['slow']} MA{p['ma_period']} fund={p.get('fund', False)}")


def episodes(flag: pd.Series) -> list[tuple]:
    eps = []
    for t in flag[flag].index:
        if eps and (t - eps[-1][1]).days <= 90:
            eps[-1][1] = t
        else:
            eps.append([t, t])
    return [(a, b, int(flag[(flag.index >= a) & (flag.index <= b)].sum())) for a, b in eps]


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['dd']:4.0f}% / {m['ret']:+6.0f}%"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    ld = lambda sym: load_candles("binance", sym, "1d")  # noqa: E731
    rv.LOADER["daily"] = ld
    res, eps = {}, {}

    # ---------- part B: "spot + short futures" ----------
    print("===== Part B: income of \"spot + short futures\" without fees (sum of funding, % of the position) =====")
    for coin in ("BTC", "ETH"):
        d = daily_funding(coin)
        years = d.groupby(d.index.year).agg(["sum", "count"])
        line = ", ".join(f"{y}: {r['sum'] * 100:+.1f}%" + (f" (over {r['count']} d.)" if r["count"] < 360 else "")
                         for y, r in years.iterrows())
        worst30 = d.rolling(30).sum().min() * 100
        print(f"  {coin}: {line}")
        print(f"      on average {d.mean() * 365 * 100:+.1f}% per year; days with negative funding {(d < 0).mean() * 100:.0f}%; "
              f"worst 30 days in a row {worst30:+.2f}%; \"overheating\" days (7 d. > 0.15%/day) {hot_flag(d).mean() * 100:.0f}%")
        eps[coin] = episodes(hot_flag(d))
        print(f"      overheating episodes: " + "; ".join(f"{a:%Y-%m-%d} → {b:%Y-%m-%d} ({n} d.)" for a, b, n in eps[coin]))
    print("  fees (estimate): entry and exit once a year ≈ 0.3% of the position; liquidation risk of the short leg and exchange risk are not included")

    # ---------- part A ----------
    c = load_candles("binance", "BTC/USDT", TF)
    by_id = {x.get("id", x["name"]): x for x in cfg["strategies"]}
    FUND["daily"] = daily_funding("BTC")
    ref = run_backtest(c, "ema_cross", by_id["champion_btc_4h"]["params"], timeframe=TF, filter=by_id["champion_btc_4h"]["filter"],
                       load_daily=ld, train_ratio=bt["train_ratio"], **kw)
    mine = run_backtest(c, "ema_ma_fund", CHAMP["BTC"], timeframe=TF, train_ratio=bt["train_ratio"], **kw)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine.simulation.equity.to_numpy())
    print(f"\nCheck that \"no filter\" matches the bot's champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("The base does not match — not computing further")

    print("\n===== Part A: overheating filter. Sharpe / drawdown / return =====")
    for coin in ("BTC", "ETH"):
        FUND["daily"] = daily_funding(coin)
        rv._cache.clear()
        t0 = FUND["daily"].index[0]
        c = load_candles("binance", f"{coin}/USDT", TF)
        for flag in (False, True):
            r = run_backtest(c, "ema_ma_fund", dict(CHAMP[coin], fund=flag), timeframe=TF, train_ratio=bt["train_ratio"], **kw)
            res[("fixed", coin, flag)] = stats(r.simulation.equity[r.simulation.equity.index >= t0])
            wf = run_walkforward(c, "ema_ma_fund", {"fast": 20, "slow": 150, "ma_period": 200, "fund": flag}, None, rv.WF_GRID,
                                 timeframe=TF, train_days=1095, test_days=182, **kw)
            res[("wf", coin, flag)] = stats(wf.curves["chosen"])
            name = "with filter" if flag else "no filter"
            print(f"  {coin} {name:12} fixed from {t0:%Y-%m}: {fmt(res[('fixed', coin, flag)])} | "
                  f"walk-forward from 2020-08: {fmt(res[('wf', coin, flag)])}", flush=True)

    def better(kind):
        return all(res[(kind, x, True)]["sharpe"] >= res[(kind, x, False)]["sharpe"] + 0.05
                   and res[(kind, x, True)]["dd"] >= res[(kind, x, False)]["dd"] - 5 for x in ("BTC", "ETH"))

    k1, k2 = better("fixed"), better("wf")
    k3 = all(len(eps[x]) >= 3 for x in ("BTC", "ETH"))
    print("\n===== Part A criteria (set in advance) =====")
    print(f"  1. fixed, BTC and ETH: Sharpe +0.05, drawdown ±5 pp — {'yes' if k1 else 'no'}")
    print(f"  2. walk-forward, BTC and ETH — {'yes' if k2 else 'no'}")
    print(f"  3. overheating episodes ≥ 3: BTC {len(eps['BTC'])}, ETH {len(eps['ETH'])} — {'yes' if k3 else 'no'}")
    verdict = "ACCEPTED AS A CANDIDATE" if k1 and k2 and k3 else "NOT ENOUGH DATA" if k1 and k2 else "REJECTED"
    print(f"  RESULT: {verdict}")


if __name__ == "__main__":
    main()
