"""Testing volume on stocks: the S&P 500 since 1950 and 6 stock indices. Procedure and criteria —
docs/research/volume_stocks.md.

Run from the project root (Yahoo data needed: docs/research/long_history_fetch.py and multi_market_training):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/volume_stocks.py
The backtest journal is not written. The strategy is registered in the registry only for the duration of the run.
"""

import sys
import types
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.strategy import STRATEGIES, ema_cross  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "1d"
INDICES = {"S&P 500": "SPX/USD", "Nasdaq": "NASDAQ/USD", "Nikkei": "NIKKEI/JPY",
           "DAX": "DAX/EUR", "FTSE": "FTSE/GBP", "Hang Seng": "HSI/HKD"}
FIXED = {"fast": 20, "slow": 150, "ma_period": 150}
WF_GRID = {"fast": [10, 20, 30], "slow": [50, 100, 150], "ma_period": [100, 150, 200, 250]}
VOL_MODES = {"none": None, "candles": (6, 120), "days": (1, 20)}   # (window, base) in candles
VOL_T = 1.5
NAMES = {"none": "no volume", "candles": "volume (in candles)", "days": "volume (in days, reference)"}
DECADES = [(y, y + 10) for y in range(1950, 2030, 10)]
_cache = {}


def fingerprint(c: pd.DataFrame) -> tuple:
    return (len(c), c.index[0], c.index[-1], float(c["close"].iloc[0]), float(c["close"].iloc[-1]))


def rvol(c: pd.DataFrame, day: int, base: int) -> pd.Series:
    key = ("rvol", fingerprint(c), day, base)
    if key not in _cache:
        vol = c["volume"].astype(float)
        b = vol.shift(day).rolling(base).mean() * day
        _cache[key] = vol.rolling(day).sum() / b.where(b > 0)
    return _cache[key]


def ma_mask(c: pd.DataFrame, period: int) -> pd.Series:
    """Index close above its own average (known at the close of the same candle)."""
    key = ("ma", fingerprint(c), period)
    if key not in _cache:
        ma = c["close"].rolling(period).mean()
        _cache[key] = ((c["close"] > ma) & ma.notna()).astype(int)
    return _cache[key]


def signals(candles: pd.DataFrame, *, fast: int, slow: int, ma_period: int, vol_mode: str = "none") -> pd.Series:
    base = ema_cross.signals(candles, fast=fast, slow=slow) * ma_mask(candles, ma_period)
    if VOL_MODES[vol_mode] is None:
        return base
    strong = (rvol(candles, *VOL_MODES[vol_mode]) >= VOL_T).astype(int)  # NaN -> False
    run = (base == 0).cumsum()
    entered = (base * strong).groupby(run).cummax()
    return (entered * base).astype(int)


STRATEGIES["ema_idx_vol"] = types.SimpleNamespace(
    signals=signals, label=lambda p: f"{p['fast']}/{p['slow']} MA{p['ma_period']} {p.get('vol_mode', 'none')}")


def metrics(equity: pd.Series) -> dict:
    """Sharpe by the real number of trading days per year (as in long_history.py)."""
    eq = equity.dropna()
    r = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    ppy = len(r) / years if years > 0 else 252
    sh = r.mean() / r.std() * np.sqrt(ppy) if r.std() > 0 else 0.0
    curve = eq.to_numpy()
    dd = float((curve / np.maximum.accumulate(curve) - 1).min() * 100)
    cagr = ((eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1) * 100 if years > 0 else 0.0
    return {"sharpe": float(sh), "cagr": float(cagr), "dd": dd}


def trade_stats(trades: pd.DataFrame) -> str:
    if trades.empty:
        return "no trades"
    pnl = trades["pnl_pct"]
    win, loss = pnl[pnl > 0], pnl[pnl <= 0]
    return (f"{len(pnl)} trades, profitable {len(win) / len(pnl) * 100:.0f}%, "
            f"avg +{win.mean() if len(win) else 0:.1f}% / {loss.mean() if len(loss) else 0:.1f}%, "
            f"small losses: {int(((pnl <= 0) & (pnl > -3)).sum())}")


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['dd']:4.0f}% / {m['cagr']:+5.1f}% /yr"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])

    data = {}
    for name, sym in INDICES.items():
        c = load_candles("yahoo", sym, TF)
        first = c.index[(c["volume"] > 0).to_numpy()][0]
        data[name] = c[c.index >= first]
        print(f"{name:9} volume from {first:%Y-%m-%d}, candles {len(data[name])}", flush=True)

    # ---------- 0. cross-check: "no volume" = the bot's ema_cross + ma_regime (on the index itself) ----------
    c = data["S&P 500"]
    ref = run_backtest(c, "ema_cross", {"fast": 20, "slow": 150}, timeframe=TF, train_ratio=bt["train_ratio"],
                       filter={"name": "ma_regime", "params": {"period": 150, "reference_symbol": "SPX/USD"}},
                       load_daily=lambda s: c, **kw)
    mine = run_backtest(c, "ema_idx_vol", FIXED, timeframe=TF, train_ratio=bt["train_ratio"], **kw)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine.simulation.equity.to_numpy())
    print(f"\nCross-check of \"no volume\" with the bot's ema_cross + ma_regime on the S&P: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("The base does not match — not calculating further")

    res = {}
    # ---------- 2. fixed parameters ----------
    print("\n===== Fixed parameters 20/150 + MA150: Sharpe / drawdown / annualized =====")
    for name, c in data.items():
        for mode in VOL_MODES:
            r = run_backtest(c, "ema_idx_vol", dict(FIXED, vol_mode=mode), timeframe=TF,
                             train_ratio=bt["train_ratio"], **kw)
            eq = r.simulation.equity
            res[("fixed", name, mode)] = metrics(eq)
            if name == "S&P 500":
                res[("dec", mode)] = {a: metrics(eq[(eq.index.year >= a) & (eq.index.year < b)]) for a, b in DECADES}
            print(f"  {name:9} {NAMES[mode]:28} {fmt(res[('fixed', name, mode)])} | {trade_stats(r.simulation.trades)}")
        bh = metrics(r.simulation.buy_hold)
        print(f"  {name:9} {'buy & hold':28} {fmt(bh)}", flush=True)

    print("\n  S&P 500 by decades, Sharpe: no volume → volume in candles (volume in days)")
    for a, _ in DECADES:
        print(f"    {a}s: {res[('dec', 'none')][a]['sharpe']:5.2f} → {res[('dec', 'candles')][a]['sharpe']:5.2f} "
              f"({res[('dec', 'days')][a]['sharpe']:5.2f})")

    # ---------- 1. walk-forward ----------
    print("\n===== Walk-forward (1095 / 182 candles, selection by Sharpe): Sharpe / drawdown / annualized =====", flush=True)
    for name, c in data.items():
        for mode in VOL_MODES:
            wf = run_walkforward(c, "ema_idx_vol", dict(FIXED, vol_mode=mode), None, WF_GRID, timeframe=TF,
                                 train_days=1095, test_days=182, **kw)
            res[("wf", name, mode)] = metrics(wf.curves["chosen"])
            if mode == "none":
                bh = metrics(wf.curves["buy_hold"])
                start = wf.curves["chosen"].index[0]
            print(f"  {name:9} {NAMES[mode]:28} {fmt(res[('wf', name, mode)])}", flush=True)
        print(f"  {name:9} {'buy & hold':28} {fmt(bh)}   (trading from {start:%Y-%m})", flush=True)

    # ---------- criteria ----------
    def better(kind, name):
        return res[(kind, name, "candles")]["sharpe"] > res[(kind, name, "none")]["sharpe"]

    a, b = res[("wf", "S&P 500", "candles")], res[("wf", "S&P 500", "none")]
    k1 = a["sharpe"] >= b["sharpe"] + 0.05 and a["dd"] >= b["dd"] - 5
    dec_better = sum(res[("dec", "candles")][d]["sharpe"] > res[("dec", "none")][d]["sharpe"] for d, _ in DECADES)
    k2 = better("fixed", "S&P 500") and dec_better >= 5
    n_wf = sum(better("wf", n) for n in INDICES)
    n_fx = sum(better("fixed", n) for n in INDICES)
    print("\n===== Criteria (set in advance) =====")
    print(f"  1. S&P walk-forward: Sharpe {b['sharpe']:.2f} → {a['sharpe']:.2f}, drawdown {b['dd']:.0f}% → {a['dd']:.0f}% "
          f"— {'yes' if k1 else 'no'}")
    fx_a, fx_b = res[("fixed", "S&P 500", "candles")], res[("fixed", "S&P 500", "none")]
    print(f"  2. S&P fixed: Sharpe {fx_b['sharpe']:.2f} → {fx_a['sharpe']:.2f}, decades better {dec_better} of 8 "
          f"— {'yes' if k2 else 'no'}")
    print(f"  3. walk-forward better on {n_wf} of 6 indices — {'yes' if n_wf >= 4 else 'no'}")
    print(f"  4. fixed better on {n_fx} of 6 indices — {'yes' if n_fx >= 4 else 'no'}")
    ok = k1 and k2 and n_wf >= 4 and n_fx >= 4
    print(f"  RESULT: {'CONFIRMED ON STOCKS' if ok else 'NOT CONFIRMED'}")


if __name__ == "__main__":
    main()
