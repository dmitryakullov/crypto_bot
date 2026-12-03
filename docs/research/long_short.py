"""Long in a bull market, short in a bear market: champion + short future (with and without leverage).
Procedure and criteria — docs/research/long_short.md (written before the calculation). Decision #51: history calculation only.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/long_short.py
The backtest journal is not written.
"""

import sys
import warnings
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import max_drawdown_pct, run_backtest, sharpe_ratio  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import ma_regime  # noqa: E402
from bot.strategy import ema_cross  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
PER_YEAR = 365 * 6
FEE_SPOT, SLIP, FEE_FUT = 0.001, 0.0005, 0.00055
MAINT = 0.005                 # maintenance margin, share of notional
NEUTRAL_RATE = 0.0001         # 0.01% per 8 hours — for the period without funding history
CHAMP = {"BTC": (20, 150, 150), "ETH": (10, 150, 200)}
GRID = list(product([10, 20, 30], [50, 100, 150], [100, 150, 200, 250]))
FUND_DIR = ROOT / "data" / "funding" / "binance"


# ---------- data ----------

def funding_per_candle(index: pd.DatetimeIndex, coin: str) -> tuple[np.ndarray, pd.Timestamp]:
    """Sum of funding rates paid within each 4h candle (payments at 00/08/16 UTC = candle opens).
    Before the start of the history — a neutral rate of 0.01% on the 00/08/16 UTC candles."""
    df = pd.read_csv(FUND_DIR / f"{coin}-USDT.csv")
    t = pd.to_datetime(df["timestamp"], unit="ms", utc=True).dt.floor("4h")
    real = df["funding_rate"].groupby(t).sum()
    t0 = real.index[0]
    if index.tz is None:
        real.index = real.index.tz_localize(None)
        t0 = t0.tz_localize(None)
    rates = real.reindex(index).fillna(0.0).to_numpy().copy()
    before = index < t0
    neutral = np.where(np.isin(index.hour, [0, 8, 16]), NEUTRAL_RATE, 0.0)
    rates[before] = neutral[before]
    return rates, t0


def states(c: pd.DataFrame, load_daily, fast: int, slow: int, ma: int, *, always: bool = False) -> np.ndarray:
    """1 — bull (champion signal), -1 — bear (EMA down and BTC below the average), 0 — USDT.
    always=True: short whenever the champion is out of the market (variant C). While the averages are not computed — 0."""
    ema = ema_cross.signals(c, fast=fast, slow=slow).to_numpy()
    regime = ma_regime.mask(c, timeframe=TF, load_daily=load_daily, period=ma).to_numpy(dtype=float)
    warm = (np.arange(len(c)) >= slow) & ~np.isnan(regime)
    bull = (ema == 1) & (regime == 1)
    bear = warm & ~bull if always else warm & (ema == 0) & (regime == 0)
    return np.where(bull, 1, np.where(bear, -1, 0))


# ---------- simulation ----------

def simulate(c: pd.DataFrame, state: np.ndarray, rates: np.ndarray, lev: float = 1.0, capital: float = 1000.0) -> dict:
    """state[i] is decided at the close of candle i, executed at the open of i+1.
    lev == 1: the long is spot (like the champion); lev > 1: the long is a leveraged future. The short is always a future with leverage lev.
    Liquidation (isolated margin = the whole capital) → capital 0, nothing is done afterwards."""
    o, h, l, cl = (c[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    n = len(c)
    eq = np.empty(n)
    kind, cash, qty, coll, p0 = 0, capital, 0.0, 0.0, 0.0   # kind: 0 USDT, 1 spot, 2 future (qty is signed)
    dead, trades, seg = False, [], None
    funding_paid = 0.0

    def close_position(i):
        nonlocal kind, cash, qty, coll
        if kind == 1:
            cash = qty * o[i] * (1 - SLIP) * (1 - FEE_SPOT)
        elif kind == 2:
            px = o[i] * (1 + SLIP) if qty < 0 else o[i] * (1 - SLIP)
            cash = coll + qty * (px - p0) - abs(qty) * px * FEE_FUT
        trades.append({**seg, "exit": c.index[i], "ret": cash / seg["start"] - 1})
        kind, qty, coll = 0, 0.0, 0.0

    for i in range(n):
        if dead:
            eq[i] = 0.0
            continue
        tgt = state[i - 1] if i > 0 else 0
        want = 0 if tgt == 0 else (1 if tgt == 1 and lev == 1 else 2)
        want_sign = int(np.sign(tgt))
        cur_sign = 0 if kind == 0 else (1 if kind == 1 or qty > 0 else -1)
        if (want, want_sign) != (kind, cur_sign):
            if kind != 0:
                close_position(i)
            if want == 1:
                qty = cash * (1 - FEE_SPOT) / (o[i] * (1 + SLIP))
                seg, kind = {"side": 1, "entry": c.index[i], "start": cash}, 1
            elif want == 2:
                p0 = o[i] * (1 + SLIP) if want_sign > 0 else o[i] * (1 - SLIP)
                qty = want_sign * lev * cash / p0
                coll = cash - abs(qty) * p0 * FEE_FUT
                seg, kind = {"side": want_sign, "entry": c.index[i], "start": cash}, 2
        if kind == 2:
            pay = qty * o[i] * rates[i]          # the long pays at a rate > 0, the short receives
            coll -= pay
            funding_paid += pay
            worst = h[i] if qty < 0 else l[i]
            if coll + qty * (worst - p0) <= MAINT * abs(qty) * worst:
                trades.append({**seg, "exit": c.index[i], "ret": -1.0, "liquidated": True})
                dead, eq[i] = True, 0.0
                continue
            eq[i] = coll + qty * (cl[i] - p0)
        elif kind == 1:
            eq[i] = qty * cl[i]
        else:
            eq[i] = cash
    if not dead and kind != 0:        # an open position at the end — valued at the last close
        trades.append({**seg, "exit": c.index[-1], "ret": eq[-1] / seg["start"] - 1})
    return {"equity": pd.Series(eq, index=c.index), "trades": pd.DataFrame(trades), "dead": dead,
            "funding": -funding_paid}


# ---------- metrics ----------

def stats(curve: pd.Series) -> dict:
    arr = np.maximum(curve.to_numpy(), 1e-6)
    return {"sharpe": sharpe_ratio(arr, PER_YEAR), "dd": max_drawdown_pct(arr), "ret": (arr[-1] / arr[0] - 1) * 100}


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['dd']:5.0f}% / {m['ret']:+8.0f}%"


def yearly(curve: pd.Series) -> dict:
    ends = curve.groupby(curve.index.year).last()
    prev = ends.shift(1)
    prev.iloc[0] = curve.iloc[0]
    return ((ends / prev.where(prev > 0) - 1) * 100).to_dict()


def short_stats(trades: pd.DataFrame) -> str:
    s = trades[trades["side"] < 0] if len(trades) else trades
    if not len(s):
        return "no shorts"
    total = (np.prod(1 + s["ret"].to_numpy()) - 1) * 100
    liq = int(s.get("liquidated", pd.Series(dtype=bool)).fillna(False).sum())
    return (f"shorts {len(s)}, winners {(s['ret'] > 0).mean() * 100:.0f}%, together {total:+.0f}%, "
            f"best {s['ret'].max() * 100:+.0f}%, worst {s['ret'].min() * 100:+.0f}%" + (f", LIQUIDATIONS {liq}" if liq else ""))


def short_total(trades: pd.DataFrame) -> float:
    s = trades[trades["side"] < 0] if len(trades) else trades
    return float(np.prod(1 + s["ret"].to_numpy()) - 1) if len(s) else 0.0


VARIANTS = {"A champion": dict(lev=0), "B long/short 1x": dict(lev=1), "C always 1x": dict(lev=1, always=True),
            "D long/short 2x": dict(lev=2), "E long/short 3x": dict(lev=3)}


def run_variant(c, ld, rates, f, s, m, lev, always=False, start=None, end=None):
    st = states(c, ld, f, s, m, always=always)
    if lev == 0:                      # A: short → USDT
        st, lev = np.where(st == 1, 1, 0), 1
    mask = np.ones(len(c), dtype=bool)
    if start is not None:
        mask &= c.index >= start
    if end is not None:
        mask &= c.index < end
    return simulate(c[mask], st[mask], rates[mask], lev)


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    by_id = {x.get("id", x["name"]): x for x in cfg["strategies"]}
    ld_bin = lambda sym: load_candles("binance", sym, "1d")  # noqa: E731
    ld_byb = lambda sym: load_candles("bybit", sym, "1d")  # noqa: E731
    res = {}

    # check: A over the whole history = the bot's champion
    c = load_candles("binance", "BTC/USDT", TF)
    rates, _ = funding_per_candle(c.index, "BTC")
    ref = run_backtest(c, "ema_cross", by_id["champion_btc_4h"]["params"], timeframe=TF, filter=by_id["champion_btc_4h"]["filter"],
                       load_daily=ld_bin, initial_capital=1000, fee_rate=FEE_SPOT, slippage_rate=SLIP, train_ratio=0.7)
    mine = run_variant(c, ld_bin, rates, *CHAMP["BTC"], lev=0)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine["equity"].to_numpy())
    print(f"Check of variant A against the bot's champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("Baseline does not match — not computing further")

    # ---------- check 1 ----------
    print("\n===== Check 1: from the start of real funding, Binance 4h, champion parameters. Sharpe / drawdown / return =====")
    years_tab = {}
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        rates, t0 = funding_per_candle(c.index, coin)
        print(f"  {coin} (from {t0:%Y-%m-%d}):")
        for name, v in VARIANTS.items():
            r = run_variant(c, ld_bin, rates, *CHAMP[coin], start=t0, **v)
            res[(1, coin, name)] = stats(r["equity"])
            res[(1, coin, name, "trades")] = r["trades"]
            years_tab[(coin, name)] = yearly(r["equity"])
            extra = "" if name.startswith("A") else f" | {short_stats(r['trades'])}; funding {r['funding'] / 1000 * 100:+.0f}% of the start"
            print(f"    {name:16} {fmt(res[(1, coin, name)])}{'  LIQUIDATION' if r['dead'] else ''}{extra}", flush=True)
        bh = c["close"][c.index >= t0]
        res[(1, coin, "bh")] = stats(bh / bh.iloc[0] * 1000)
        print(f"    {'buy & hold':16} {fmt(res[(1, coin, 'bh')])}")

    print("\n  By year (return, %):")
    for coin in ("BTC", "ETH"):
        yrs = sorted(years_tab[(coin, "A champion")])
        print(f"    {coin}: {'variant':16} " + " ".join(f"{y:>7}" for y in yrs))
        for name in VARIANTS:
            row = years_tab[(coin, name)]
            print(f"         {name:16} " + " ".join(f"{row.get(y, float('nan')):+7.0f}" for y in yrs))

    # ---------- check 2 ----------
    print("\n===== Check 2: the whole grid of 36 sets, same period — in how many B beats A by Sharpe =====")
    grid_wins = {}
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        rates, t0 = funding_per_candle(c.index, coin)
        wins, diffs, liq = 0, [], 0
        for f, s, m in GRID:
            a = stats(run_variant(c, ld_bin, rates, f, s, m, lev=0, start=t0)["equity"])
            rb = run_variant(c, ld_bin, rates, f, s, m, lev=1, start=t0)
            b = stats(rb["equity"])
            wins += b["sharpe"] > a["sharpe"]
            diffs.append(b["sharpe"] - a["sharpe"])
            liq += rb["dead"]
        grid_wins[coin] = wins
        print(f"  {coin}: B better in {wins} of 36; Sharpe difference: median {np.median(diffs):+.2f}, "
              f"from {min(diffs):+.2f} to {max(diffs):+.2f}; liquidations {liq}", flush=True)

    # ---------- check 3 ----------
    print("\n===== Check 3: Bybit from 2022-01-01 (Bybit candles and average, Binance funding) =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("bybit", f"{coin}/USDT", TF)
        rates, _ = funding_per_candle(c.index, coin)
        start = pd.Timestamp("2022-01-01", tz=c.index.tz)
        for name in ("A champion", "B long/short 1x"):
            r = run_variant(c, ld_byb, rates, *CHAMP[coin], start=start, **VARIANTS[name])
            res[(3, coin, name)] = stats(r["equity"])
            print(f"  {coin} {name:16} {fmt(res[(3, coin, name)])}" + ("" if name.startswith("A") else f" | {short_stats(r['trades'])}"))

    # ---------- check 4 ----------
    print("\n===== Check 4 (estimate, not a criterion): 2017-08 → start of funding, rate 0.01% per 8 h =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        rates, t0 = funding_per_candle(c.index, coin)
        for name, v in VARIANTS.items():
            r = run_variant(c, ld_bin, rates, *CHAMP[coin], end=t0, **v)
            extra = "" if name.startswith("A") else f" | {short_stats(r['trades'])}"
            print(f"  {coin} {name:16} {fmt(stats(r['equity']))}{'  LIQUIDATION' if r['dead'] else ''}{extra}", flush=True)

    # ---------- criteria ----------
    A, B = "A champion", "B long/short 1x"
    k1 = all(res[(1, x, B)]["sharpe"] >= res[(1, x, A)]["sharpe"] + 0.05 and res[(1, x, B)]["dd"] >= res[(1, x, A)]["dd"] - 5
             for x in ("BTC", "ETH"))
    k2 = all(grid_wins[x] >= 24 for x in ("BTC", "ETH"))
    k3 = all(res[(3, x, B)]["sharpe"] >= res[(3, x, A)]["sharpe"] for x in ("BTC", "ETH"))
    k4 = all(short_total(res[(1, x, B, "trades")]) > 0 for x in ("BTC", "ETH"))
    print("\n===== Criteria for B (set in advance) =====")
    for i, (txt, k) in enumerate([("Sharpe +0.05 and drawdown ±5 pp on BTC and ETH", k1), ("grid: ≥ 24 of 36 on BTC and ETH", k2),
                                  ("Bybit: Sharpe no lower on BTC and ETH", k3), ("shorts in profit on BTC and ETH", k4)], 1):
        print(f"  {i}. {txt} — {'yes' if k else 'no'}")
    print(f"  OUTCOME: {'CANDIDATE' if all((k1, k2, k3, k4)) else 'REJECTED'}")


if __name__ == "__main__":
    main()
