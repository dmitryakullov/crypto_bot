"""Hypothesis: MVRV helps the champion exit near cycle tops. Procedure and criteria — docs/research/mvrv.md.

Data: the Coin Metrics Community API (free, no key), the CapMVRVCur metric for BTC; cache data/coinmetrics/btc_mvrv.csv
(re-downloaded on every run). Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/mvrv.py
The backtest journal is not written.
"""

import sys
import types
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "research"))

import rel_volume as rv  # noqa: E402  (ma_mask on daily BTC, the champion's grid, cache)
from bot.backtest import run_backtest, simulate  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import align_daily  # noqa: E402
from bot.strategy import STRATEGIES, ema_cross  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402
from grid_vote import stats  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
HONEST_START = "2018-10-01"
HOT, COLD = 3.5, 1.0
CACHE = ROOT / "data" / "coinmetrics" / "btc_mvrv.csv"
URL = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
CHAMP = {"BTC": {"fast": 20, "slow": 150, "ma_period": 150}, "ETH": {"fast": 10, "slow": 150, "ma_period": 200}}
MVRV = {"s": None}


def fetch_mvrv() -> pd.Series:
    rows, params = [], {"assets": "btc", "metrics": "CapMVRVCur", "frequency": "1d", "start_time": "2010-07-01",
                        "page_size": 10000}
    url = URL
    while url:
        r = requests.get(url, params=params, timeout=60)
        r.raise_for_status()
        j = r.json()
        rows += j.get("data", [])
        url, params = j.get("next_page_url"), None
    s = pd.Series({pd.Timestamp(x["time"]).tz_convert("UTC").normalize(): float(x["CapMVRVCur"]) for x in rows
                   if x.get("CapMVRVCur") is not None}).sort_index()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    s.rename("mvrv").to_csv(CACHE, index_label="time")
    return s


def mvrv_mask(candles: pd.DataFrame) -> pd.Series:
    key = ("mvrv", rv.fingerprint(candles))
    if key not in rv._cache:
        ok = (MVRV["s"] <= HOT).astype(float)
        rv._cache[key] = align_daily(candles.index, TF, ok).fillna(1).astype(int)   # no value — the filter does not interfere
    return rv._cache[key]


def signals(candles: pd.DataFrame, *, fast: int, slow: int, ma_period: int, mvrv: bool = False) -> pd.Series:
    base = ema_cross.signals(candles, fast=fast, slow=slow) * rv.ma_mask(candles, ma_period)
    return (base * mvrv_mask(candles)).astype(int) if mvrv else base


STRATEGIES["ema_ma_mvrv"] = types.SimpleNamespace(
    signals=signals, label=lambda p: f"{p['fast']}/{p['slow']} MA{p['ma_period']} mvrv={p.get('mvrv', False)}")


def value_strategy(candles: pd.DataFrame) -> pd.Series:
    """Reference: buy at MVRV < 1, sell at MVRV > 3.5 (the decision is made on the closed day)."""
    m = align_daily(candles.index, TF, MVRV["s"]).to_numpy()
    out, pos = np.zeros(len(m), dtype=int), 0
    for i, v in enumerate(m):
        if not np.isnan(v):
            pos = 1 if v < COLD else 0 if v > HOT else pos
        out[i] = pos
    return pd.Series(out, index=candles.index)


def episodes(s: pd.Series, start: str) -> list[tuple]:
    hot = s[(s.index >= pd.Timestamp(start, tz="UTC")) & (s > HOT)]
    eps = []
    for t in hot.index:
        if eps and (t - eps[-1][1]).days <= 90:
            eps[-1][1] = t
        else:
            eps.append([t, t])
    return [(a, b, int(((hot.index >= a) & (hot.index <= b)).sum())) for a, b in eps]


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['dd']:4.0f}% / {m['ret']:+6.0f}%"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    MVRV["s"] = fetch_mvrv()
    s = MVRV["s"]
    print(f"MVRV BTC: {s.index[0]:%Y-%m-%d} → {s.index[-1]:%Y-%m-%d}, {len(s)} days; now {s.iloc[-1]:.2f}; "
          f"maximum after {HONEST_START}: {s[s.index >= pd.Timestamp(HONEST_START, tz='UTC')].max():.2f}")
    for name, st in (("before 2018-10 (reference)", "2010-07-01"), ("honest segment", HONEST_START)):
        eps = [e for e in episodes(s, st) if name != "before 2018-10 (reference)" or e[0] < pd.Timestamp(HONEST_START, tz="UTC")]
        print(f"  episodes of MVRV > {HOT} {name}: " + ("; ".join(f"{a:%Y-%m-%d} → {b:%Y-%m-%d} ({n} d.)" for a, b, n in eps)
                                                   or "none"))
    eps_honest = episodes(s, HONEST_START)

    ld = lambda sym: load_candles("binance", sym, "1d")  # noqa: E731
    rv.LOADER["daily"] = ld
    res = {}
    # ---------- 0. check ----------
    c = load_candles("binance", "BTC/USDT", TF)
    by_id = {x.get("id", x["name"]): x for x in cfg["strategies"]}
    ref = run_backtest(c, "ema_cross", by_id["champion_btc_4h"]["params"], timeframe=TF, filter=by_id["champion_btc_4h"]["filter"],
                       load_daily=ld, train_ratio=bt["train_ratio"], **kw)
    mine = run_backtest(c, "ema_ma_mvrv", CHAMP["BTC"], timeframe=TF, train_ratio=bt["train_ratio"], **kw)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine.simulation.equity.to_numpy())
    print(f"\nCheck of \"no filter\" against the bot's champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("Baseline does not match — not computing further")

    t0 = pd.Timestamp(HONEST_START, tz="UTC")
    print(f"\n===== 1. Fixed parameters, Binance 4h, {HONEST_START} → end: Sharpe / drawdown / return =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        for flag in (False, True):
            r = run_backtest(c, "ema_ma_mvrv", dict(CHAMP[coin], mvrv=flag), timeframe=TF, train_ratio=bt["train_ratio"], **kw)
            res[("fixed", coin, flag)] = stats(r.simulation.equity[r.simulation.equity.index >= t0])
            print(f"  {coin} {'with MVRV filter' if flag else 'no filter':16} {fmt(res[('fixed', coin, flag)])}")
        print(f"  {coin} {'buy & hold':16} {fmt(stats(r.simulation.buy_hold[r.simulation.buy_hold.index >= t0]))}", flush=True)

    print("\n===== 2. Walk-forward of the procedure (1095/182), trading from 2020-08: Sharpe / drawdown / return =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        for flag in (False, True):
            wf = run_walkforward(c, "ema_ma_mvrv", {"fast": 20, "slow": 150, "ma_period": 200, "mvrv": flag}, None, rv.WF_GRID,
                                 timeframe=TF, train_days=1095, test_days=182, **kw)
            res[("wf", coin, flag)] = stats(wf.curves["chosen"])
            print(f"  {coin} {'with MVRV filter' if flag else 'no filter':16} {fmt(res[('wf', coin, flag)])}", flush=True)

    print("\n===== Reference: the pure value strategy (buy at MVRV < 1, sell at > 3.5) =====")
    for source, sym, start in (("bitstamp", "BTC/USD", "2013-01-01"), ("binance", "BTC/USDT", None)):
        c = load_candles(source, sym, TF, start=start)
        sim = simulate(c, value_strategy(c), **kw)
        print(f"  {source:8} {c.index[0]:%Y-%m} →: strategy {fmt(stats(sim.equity))}, trades {len(sim.trades)} | "
              f"buy & hold {fmt(stats(sim.buy_hold))}")

    k1 = all(res[("fixed", x, True)]["sharpe"] >= res[("fixed", x, False)]["sharpe"] + 0.05
             and res[("fixed", x, True)]["dd"] >= res[("fixed", x, False)]["dd"] - 5 for x in ("BTC", "ETH"))
    k2 = all(res[("wf", x, True)]["sharpe"] >= res[("wf", x, False)]["sharpe"] + 0.05
             and res[("wf", x, True)]["dd"] >= res[("wf", x, False)]["dd"] - 5 for x in ("BTC", "ETH"))
    k3 = len(eps_honest) >= 2
    print("\n===== Criteria (set in advance) =====")
    print(f"  1. fixed, BTC and ETH: Sharpe +0.05, drawdown ±5 pp — {'yes' if k1 else 'no'}")
    print(f"  2. walk-forward, BTC and ETH — {'yes' if k2 else 'no'}")
    print(f"  3. episodes of MVRV > {HOT} on the honest segment: {len(eps_honest)} (need ≥ 2) — {'yes' if k3 else 'no'}")
    verdict = "ACCEPTED AS A CANDIDATE" if k1 and k2 and k3 else "NOT ENOUGH DATA" if k1 and k2 else "REJECTED"
    print(f"  OUTCOME: {verdict}")


if __name__ == "__main__":
    main()
