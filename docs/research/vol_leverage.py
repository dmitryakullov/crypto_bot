"""Leverage by market calmness: position share w = min(Lmax, 40% / 30-day volatility) on top of the champion signal.
The part up to 1x is spot, the part above 1x is a perpetual futures (fee, funding, liquidation).
Procedure and criteria — docs/research/vol_leverage.md (written before the calculation). Funding model — docs/research/long_short.py.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/vol_leverage.py
The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "research"))

import long_short as ls  # noqa: E402
from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import align_daily  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
TARGET, LOOKBACK, THR = 0.40, 30, 0.10
FEE_SPOT, SLIP, FEE_FUT, MAINT = 0.001, 0.0005, 0.00055, 0.005
VARIANTS = {"A champion": None, "B by vol. ≤1x": 1.0, "C by vol. ≤2x": 2.0, "D by vol. ≤3x": 3.0}


def vol_weights(c: pd.DataFrame, coin: str, lmax: float) -> np.ndarray:
    d = load_candles("binance", f"{coin}/USDT", "1d")
    vol = d["close"].pct_change().rolling(LOOKBACK).std() * np.sqrt(365)
    w = (TARGET / vol).clip(upper=lmax)
    return align_daily(c.index, TF, w).fillna(0.0).to_numpy()   # known after the day closes


def simulate(c: pd.DataFrame, target: np.ndarray, rates: np.ndarray, capital: float = 1000.0) -> dict:
    """target[i] — share of capital at the close of candle i (executed at the open of i+1); > 1 — futures above spot."""
    o, l, cl = (c[k].to_numpy(dtype=float) for k in ("open", "low", "close"))
    n = len(c)
    eq = np.empty(n)
    cash, s, f, pm = capital, 0.0, 0.0, o[0]        # s — coins on spot, f — futures long (coins), pm — price of the last revaluation
    dead, funding, lev_time = False, 0.0, 0
    for i in range(n):
        if dead:
            eq[i] = 0.0
            continue
        cash += f * (o[i] - pm)
        pm = o[i]
        e = cash + s * o[i]
        t = target[i - 1] if i > 0 else 0.0
        cur = (s + f) * o[i] / e if e > 0 else 0.0
        if (t == 0 and (s > 0 or f > 0)) or (t > 0 and ((s == 0 and f == 0) or abs(t - cur) > THR)):
            dv = min(t, 1.0) * e - s * o[i]                 # spot: by how many USDT to change
            if dv > 0:
                spend = min(dv, max(cash, 0.0))
                s += spend * (1 - FEE_SPOT) / (o[i] * (1 + SLIP))
                cash -= spend
            elif dv < 0:
                q = min(s, -dv / o[i]) if t > 0 else s
                cash += q * o[i] * (1 - SLIP) * (1 - FEE_SPOT)
                s -= q
            new_f = max(t - 1.0, 0.0) * e / o[i]
            cash -= abs(new_f - f) * o[i] * (FEE_FUT + SLIP)
            f = new_f
        if f > 0:
            pay = f * o[i] * rates[i]
            cash -= pay
            funding += pay
            lev_time += 1
            if cash + f * (l[i] - pm) + s * l[i] <= MAINT * f * l[i]:
                dead, eq[i] = True, 0.0
                continue
        cash += f * (cl[i] - pm)
        pm = cl[i]
        eq[i] = cash + s * cl[i]
    return {"equity": pd.Series(eq, index=c.index), "dead": dead, "funding": funding, "lev_share": lev_time / n}


def run(c, coin, rates, st_bull, lmax, start):
    w = np.ones(len(c)) if lmax is None else vol_weights(c, coin, lmax)
    target = np.where(st_bull, w, 0.0)
    m = c.index >= start
    r = simulate(c[m], target[m], rates[m])
    in_pos = target[m][st_bull[m]]
    r["avg_w"] = float(in_pos.mean()) if len(in_pos) else 0.0
    return r


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    by_id = {x.get("id", x["name"]): x for x in cfg["strategies"]}
    ld = lambda s: load_candles("binance", s, "1d")  # noqa: E731
    res = {}

    # cross-check: A = the bot's champion (over the whole history)
    c = load_candles("binance", "BTC/USDT", TF)
    rates, _ = ls.funding_per_candle(c.index, "BTC")
    bull = ls.states(c, ld, *ls.CHAMP["BTC"]) == 1
    ref = run_backtest(c, "ema_cross", by_id["champion_btc_4h"]["params"], timeframe=TF, filter=by_id["champion_btc_4h"]["filter"],
                       load_daily=ld, initial_capital=1000, fee_rate=FEE_SPOT, slippage_rate=SLIP, train_ratio=0.7)
    mine = run(c, "BTC", rates, bull, None, c.index[0])
    same = np.allclose(ref.simulation.equity.to_numpy(), mine["equity"].to_numpy())
    print(f"Cross-check of A with the bot's champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("The base does not match — not calculating further")

    print("\n===== 1. From the start of funding, Binance 4h, champion parameters. Sharpe / drawdown / return =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        rates, t0 = ls.funding_per_candle(c.index, coin)
        bull = ls.states(c, ld, *ls.CHAMP[coin]) == 1
        print(f"  {coin} (from {t0:%Y-%m-%d}):")
        yrs = {}
        for name, lmax in VARIANTS.items():
            r = run(c, coin, rates, bull, lmax, t0)
            res[(1, coin, name)] = ls.stats(r["equity"])
            yrs[name] = ls.yearly(r["equity"])
            print(f"    {name:16} {ls.fmt(res[(1, coin, name)])} | average share in position {r['avg_w']:.2f}, "
                  f"time with leverage {r['lev_share'] * 100:.0f}%, funding {r['funding'] / 1000 * 100:+.0f}% of start"
                  f"{'  LIQUIDATION' if r['dead'] else ''}", flush=True)
        years = sorted(yrs["A champion"])
        print("    by year:         " + " ".join(f"{y:>6}" for y in years))
        for name in VARIANTS:
            print(f"    {name:16} " + " ".join(f"{yrs[name].get(y, float('nan')):+6.0f}" for y in years))

    print("\n===== 2. Grid of 36 sets: in how many C is better than A by Sharpe =====")
    grid = {}
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        rates, t0 = ls.funding_per_candle(c.index, coin)
        wins, diffs, dd = 0, [], []
        for f_, s_, m_ in ls.GRID:
            bull = ls.states(c, ld, f_, s_, m_) == 1
            a = ls.stats(run(c, coin, rates, bull, None, t0)["equity"])
            b = ls.stats(run(c, coin, rates, bull, 2.0, t0)["equity"])
            wins += b["sharpe"] > a["sharpe"]
            diffs.append(b["sharpe"] - a["sharpe"])
            dd.append(b["dd"] - a["dd"])
        grid[coin] = wins
        print(f"  {coin}: C is better in {wins} of 36; Sharpe difference median {np.median(diffs):+.2f} ({min(diffs):+.2f}…{max(diffs):+.2f}); "
              f"drawdown difference median {np.median(dd):+.0f} pp", flush=True)

    print("\n===== 3. Validation coins (BTC champion parameters, from the coin's funding start): A → C =====")
    better, total = 0, 0
    for sym in cfg["validation_symbols"]:
        coin = sym.split("/")[0]
        if not (ls.FUND_DIR / f"{coin}-USDT.csv").exists():
            print(f"  {coin:5} no funding")
            continue
        c = load_candles("binance", sym, TF)
        rates, t0 = ls.funding_per_candle(c.index, coin)
        if (c.index >= t0).sum() < 500:
            print(f"  {coin:5} too little data")
            continue
        bull = ls.states(c, ld, *ls.CHAMP["BTC"]) == 1
        a = ls.stats(run(c, coin, rates, bull, None, t0)["equity"])
        rc = run(c, coin, rates, bull, 2.0, t0)
        b = ls.stats(rc["equity"])
        better += b["sharpe"] > a["sharpe"]
        total += 1
        print(f"  {coin:5} A {ls.fmt(a)} → C {ls.fmt(b)}{'  LIQUIDATION' if rc['dead'] else ''}", flush=True)

    print("\n===== Criteria for C (set in advance) =====")
    A, C = "A champion", "C by vol. ≤2x"
    k1 = all(res[(1, x, C)]["sharpe"] >= res[(1, x, A)]["sharpe"] + 0.05 and res[(1, x, C)]["dd"] >= res[(1, x, A)]["dd"] - 5
             for x in ("BTC", "ETH"))
    k2 = all(grid[x] >= 24 for x in ("BTC", "ETH"))
    k3 = total > 0 and better >= total * 2 / 3
    print(f"  1. Sharpe +0.05 and drawdown ±5 pp on BTC and ETH — {'yes' if k1 else 'no'}")
    print(f"  2. grid ≥ 24 of 36 on BTC and ETH — {'yes' if k2 else 'no'} (BTC {grid['BTC']}, ETH {grid['ETH']})")
    print(f"  3. validation coins: better on {better} of {total} (need ≥ {int(np.ceil(total * 2 / 3))}) — {'yes' if k3 else 'no'}")
    print(f"  RESULT: {'CANDIDATE' if k1 and k2 and k3 else 'REJECTED'}")


if __name__ == "__main__":
    main()
