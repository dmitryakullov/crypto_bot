"""Rebound after a crash: return 3/7/14/30 days after a day with a fall ≤ −3σ (σ over the previous 60 days) versus the base.
Procedure and criteria — docs/research/crash_rebound.md (written before the calculation).

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/crash_rebound.py
The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402

warnings.filterwarnings("ignore")
SIGMA_DAYS, Z, GAP, HOLD = 60, 3.0, 7, 7
HORIZONS = (3, 7, 14, 30)
FEE_SPOT, SLIP, FEE_FUT, LEV, MAINT = 0.001, 0.0005, 0.00055, 3.0, 0.005
NEUTRAL_DAILY = 0.0003       # 0.01% × 3 payments a day — before the funding history starts
FUND_DIR = ROOT / "data" / "funding" / "binance"


def daily_funding(coin: str, index: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """(sum of funding per day, whether there is real history on that day)."""
    path = FUND_DIR / f"{coin}-USDT.csv"
    if not path.exists():
        return np.full(len(index), NEUTRAL_DAILY), np.zeros(len(index), dtype=bool)
    df = pd.read_csv(path)
    t = pd.to_datetime(df["timestamp"], unit="ms", utc=True).dt.floor("D")
    s = df["funding_rate"].groupby(t).sum()
    real = index >= s.index[0]
    vals = s.reindex(index).fillna(0.0).to_numpy().copy()
    vals[~real] = NEUTRAL_DAILY
    return vals, real


def episodes(flag: np.ndarray) -> list[int]:
    out = []
    for i in np.flatnonzero(flag):
        if not out or i - out[-1] >= GAP:
            out.append(int(i))
    return out


def fwd(o: np.ndarray, c: np.ndarray, i: int, n: int) -> float | None:
    return c[i + n] / o[i + 1] - 1 if i + n < len(c) else None


def trade_spot(o, c, i) -> float:
    qty = (1 - FEE_SPOT) / (o[i + 1] * (1 + SLIP))
    return qty * c[i + HOLD] * (1 - SLIP) * (1 - FEE_SPOT) - 1


def trade_fut(o, l, c, fund, i) -> tuple[float, bool]:
    p0 = o[i + 1] * (1 + SLIP)
    q = LEV / p0
    eq = 1 - LEV * FEE_FUT
    for k in range(i + 1, i + HOLD + 1):
        eq -= q * o[k] * fund[k]                       # a long pays when the rate is positive
        if eq + q * (l[k] - p0) <= MAINT * q * l[k]:
            return -1.0, True
    px = c[i + HOLD] * (1 - SLIP)
    return eq + q * (px - p0) - q * px * FEE_FUT - 1, False


def analyze(sym: str) -> dict:
    coin = sym.split("/")[0]
    d = load_candles("binance", sym, "1d")
    o, l, c = (d[k].to_numpy(dtype=float) for k in ("open", "low", "close"))
    r = d["close"].pct_change()
    sigma = r.shift(1).rolling(SIGMA_DAYS).std()
    crash = (r <= -Z * sigma).to_numpy()
    fund, real = daily_funding(coin, d.index)
    eps = episodes(crash)
    eps_f = episodes(crash & real & (fund < 0))
    valid = np.arange(len(d)) >= SIGMA_DAYS
    res = {"coin": coin, "n": len(eps), "n_f": len(eps_f), "start": d.index[0], "h": {}, "dates": []}
    for n in HORIZONS:
        ev = [x for x in (fwd(o, c, i, n) for i in eps) if x is not None]
        evf = [x for x in (fwd(o, c, i, n) for i in eps_f) if x is not None]
        base = [x for x in (fwd(o, c, i, n) for i in np.flatnonzero(valid)) if x is not None]
        res["h"][n] = {"ev": np.array(ev), "evf": np.array(evf), "base": np.array(base)}
    trades = [(i, trade_spot(o, c, i), *trade_fut(o, l, c, fund, i)) for i in eps if i + HOLD < len(c)]
    res["trades"] = trades
    res["dates"] = [(d.index[i], r.iloc[i], fwd(o, c, i, HOLD)) for i in eps]
    return res


def m(a: np.ndarray) -> str:
    if not len(a):
        return "     —"
    return f"{a.mean() * 100:+6.1f}% / {np.median(a) * 100:+6.1f}% / {(a > 0).mean() * 100:3.0f}%"


def trade_line(trades) -> str:
    if not trades:
        return "no trades"
    s = np.array([t[1] for t in trades])
    f = np.array([t[2] for t in trades])
    liq = sum(t[3] for t in trades)
    return (f"spot: {len(s)} trades, profitable {(s > 0).mean() * 100:.0f}%, together {(np.prod(1 + s) - 1) * 100:+.0f}%, "
            f"worst {s.min() * 100:+.0f}% | 3x: together {(np.prod(1 + f) - 1) * 100:+.0f}%, worst {f.min() * 100:+.0f}%, "
            f"liquidations {liq}")


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    main_res = {}
    print("Mean / median / share positive; from the open of the next day to the close N days later")
    for sym in ("BTC/USDT", "ETH/USDT"):
        res = analyze(sym)
        main_res[res["coin"]] = res
        print(f"\n===== {res['coin']} (from {res['start']:%Y-%m-%d}): crash episodes {res['n']}, of them with negative funding {res['n_f']} =====")
        for n in HORIZONS:
            h = res["h"][n]
            print(f"  {n:2} d.: crash {m(h['ev'])} | with funding < 0 {m(h['evf'])} | base {m(h['base'])}")
        print(f"  7-day trade: {trade_line(res['trades'])}")
        print("  episodes (day, fall, return over 7 days): " + "; ".join(
            f"{t:%Y-%m-%d} {rr * 100:+.0f}% → {(f7 * 100 if f7 is not None else float('nan')):+.0f}%" for t, rr, f7 in res["dates"]))

    print("\n===== Validation coins: 7 days, crash versus base (mean return) =====")
    wins, total, rows = 0, 0, []
    for sym in cfg["validation_symbols"]:
        try:
            res = analyze(sym)
        except FileNotFoundError:
            print(f"  {sym}: no candles")
            continue
        h = res["h"][7]
        if not len(h["ev"]):
            print(f"  {res['coin']:5} no episodes")
            continue
        better = h["ev"].mean() > h["base"].mean()
        wins += better
        total += 1
        rows.append(res)
        print(f"  {res['coin']:5} episodes {res['n']:2}: crash {m(h['ev'])} | base {m(h['base'])} {'better' if better else 'worse'} | "
              f"{trade_line(res['trades'])}", flush=True)
    all_ev = np.concatenate([r["h"][7]["ev"] for r in rows]) if rows else np.array([])
    print(f"  all validation coins together: {len(all_ev)} episodes, {m(all_ev)}")

    print("\n===== Criteria (set in advance) =====")
    k1 = all(main_res[x]["h"][7]["ev"].mean() >= main_res[x]["h"][7]["base"].mean() + 0.02
             and (main_res[x]["h"][7]["ev"] > 0).mean() > (main_res[x]["h"][7]["base"] > 0).mean() for x in ("BTC", "ETH"))
    k2 = total > 0 and wins >= total * 2 / 3
    k3 = all(main_res[x]["n"] >= 15 for x in ("BTC", "ETH"))
    for x in ("BTC", "ETH"):
        h = main_res[x]["h"][7]
        print(f"  {x}: 7 days after a crash {h['ev'].mean() * 100:+.1f}% versus base {h['base'].mean() * 100:+.1f}% "
              f"(difference {(h['ev'].mean() - h['base'].mean()) * 100:+.1f} pp), share positive "
              f"{(h['ev'] > 0).mean() * 100:.0f}% versus {(h['base'] > 0).mean() * 100:.0f}%")
    print(f"  1. BTC and ETH: +2 pp and a higher share — {'yes' if k1 else 'no'}")
    print(f"  2. validation coins: better than base on {wins} of {total} (need ≥ {int(np.ceil(total * 2 / 3))}) — {'yes' if k2 else 'no'}")
    print(f"  3. episodes ≥ 15: BTC {main_res['BTC']['n']}, ETH {main_res['ETH']['n']} — {'yes' if k3 else 'no'}")
    verdict = "EFFECT EXISTS" if k1 and k2 and k3 else ("NOT ENOUGH DATA" if k1 and k2 else "NO EFFECT")
    print(f"  RESULT: {verdict}")


if __name__ == "__main__":
    main()
