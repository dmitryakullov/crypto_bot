"""Long/short (variant B from long_short.md) on 6 stock indices and 24 validation coins.
Procedure and criteria — docs/research/long_short_wide.md (written before the calculation). Execution model — docs/research/long_short.py.

Run from the project root (first the coin funding: docs/research/funding_fetch.py --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/long_short_wide.py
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
from bot.backtest import max_drawdown_pct, run_backtest, sharpe_ratio  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import ma_regime  # noqa: E402
from bot.strategy import ema_cross  # noqa: E402

warnings.filterwarnings("ignore")
INDICES = {"S&P 500": "SPX/USD", "Nasdaq": "NASDAQ/USD", "Nikkei": "NIKKEI/JPY",
           "DAX": "DAX/EUR", "FTSE": "FTSE/GBP", "Hang Seng": "HSI/HKD"}
PARAMS = (20, 150, 150)
SHORT_COST = 0.03            # cost of shorting an index, per year
ERAS = [("1928", "1950"), ("1950", "1980"), ("1980", "2000"), ("2000", "2027")]
FUND_DIR = ROOT / "data" / "funding" / "binance"


def states(c, tf, load_daily, ref, fast, slow, ma) -> np.ndarray:
    ema = ema_cross.signals(c, fast=fast, slow=slow).to_numpy()
    regime = ma_regime.mask(c, timeframe=tf, load_daily=load_daily, period=ma, reference_symbol=ref).to_numpy(dtype=float)
    warm = (np.arange(len(c)) >= slow) & ~np.isnan(regime)
    bull = (ema == 1) & (regime == 1)
    bear = warm & (ema == 0) & (regime == 0)
    return np.where(bull, 1, np.where(bear, -1, 0))


def stats(curve: pd.Series, per_year: float) -> dict:
    arr = np.maximum(curve.to_numpy(), 1e-6)
    return {"sharpe": sharpe_ratio(arr, per_year), "dd": max_drawdown_pct(arr), "ret": (arr[-1] / arr[0] - 1) * 100}


def cagr(curve: pd.Series) -> float:
    years = (curve.index[-1] - curve.index[0]).days / 365.25
    return ((max(curve.iloc[-1], 1e-6) / curve.iloc[0]) ** (1 / years) - 1) * 100 if years > 0 else 0.0


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['dd']:5.0f}%"


def part_indices() -> dict:
    print("===== Part 1: 6 indices, 1d, 20/150 + MA150 on the index itself, the short costs 3% per year. Sharpe / drawdown / return per year =====")
    ls.FEE_FUT, ls.SLIP = 0.001, 0.0005          # for an index the short has the same 0.1% + 0.05%
    ld = lambda s: load_candles("yahoo", s, "1d")  # noqa: E731
    out = {}
    for name, sym in INDICES.items():
        c = load_candles("yahoo", sym, "1d", "1928-01-01" if sym == "SPX/USD" else None, None)
        st = states(c, "1d", ld, sym, *PARAMS)
        rates = np.full(len(c), -SHORT_COST / 252)  # the short pays (in the model a rate < 0 = the short pays)
        a = ls.simulate(c, np.where(st == 1, 1, 0), rates, 1.0)
        b = ls.simulate(c, st, rates, 1.0)
        if name == "S&P 500":   # check of A against the bot's backtester
            ref = run_backtest(c, "ema_cross", {"fast": 20, "slow": 150}, timeframe="1d",
                               filter={"name": "ma_regime", "params": {"period": 150, "reference_symbol": sym}},
                               load_daily=ld, initial_capital=1000, fee_rate=0.001, slippage_rate=0.0005, train_ratio=0.7)
            same = np.allclose(ref.simulation.equity.to_numpy(), a["equity"].to_numpy())
            print(f"  check of A against the bot's backtester on the S&P: {'yes' if same else 'NO'}")
            if not same:
                raise SystemExit("Baseline does not match — not computing further")
        sa, sb = stats(a["equity"], 252), stats(b["equity"], 252)
        bh = c["close"] / c["close"].iloc[0] * 1000
        sh = stats(bh, 252)
        out[name] = {"A": sa, "B": sb, "short": ls.short_total(b["trades"])}
        print(f"  {name:10} from {c.index[0]:%Y}: A {fmt(sa)} / {cagr(a['equity']):+5.1f}% | B {fmt(sb)} / {cagr(b['equity']):+5.1f}%"
              f"{' LIQUIDATION' if b['dead'] else ''} | B&H {fmt(sh)} / {cagr(bh):+5.1f}%", flush=True)
        print(f"             {ls.short_stats(b['trades'])}")
        if name == "S&P 500":
            for y0, y1 in ERAS:
                m = (c.index >= y0) & (c.index < y1)
                ea, eb = a["equity"][m], b["equity"][m]
                print(f"             {y0}–{int(y1) - 1}: A {fmt(stats(ea, 252))} / {cagr(ea):+5.1f}% | "
                      f"B {fmt(stats(eb, 252))} / {cagr(eb):+5.1f}%")
    ls.FEE_FUT = 0.00055
    return out


def part_coins() -> dict:
    print("\n===== Part 2: 24 validation coins, Binance 4h, 20/150 + MA150 on BTC, real funding. Sharpe / drawdown / return =====")
    cfg = load_config(ROOT / "configs" / "default.json")
    ld = lambda s: load_candles("binance", s, "1d")  # noqa: E731
    out = {}
    for sym in cfg["validation_symbols"]:
        coin = sym.split("/")[0]
        if not (FUND_DIR / f"{coin}-USDT.csv").exists():
            print(f"  {coin:5} skipped: no funding history")
            continue
        c = load_candles("binance", sym, ls.TF)
        rates, t0 = ls.funding_per_candle(c.index, coin)
        st = states(c, ls.TF, ld, "BTC/USDT", *PARAMS)
        m = c.index >= t0
        if m.sum() < 500:
            print(f"  {coin:5} skipped: fewer than 500 candles after the start of funding")
            continue
        a = ls.simulate(c[m], np.where(st[m] == 1, 1, 0), rates[m], 1.0)
        b = ls.simulate(c[m], st[m], rates[m], 1.0)
        sa, sb = stats(a["equity"], ls.PER_YEAR), stats(b["equity"], ls.PER_YEAR)
        out[coin] = {"A": sa, "B": sb, "short": ls.short_total(b["trades"])}
        print(f"  {coin:5} {t0:%Y-%m}→{c.index[-1]:%Y-%m}: A {fmt(sa)} / {sa['ret']:+6.0f}% | B {fmt(sb)} / {sb['ret']:+6.0f}%"
              f"{' LIQUIDATION' if b['dead'] else ''} | {ls.short_stats(b['trades'])}", flush=True)
    return out


def main() -> None:
    idx = part_indices()
    coins = part_coins()

    print("\n===== Criteria (set in advance) =====")
    up = [n for n, r in idx.items() if r["B"]["sharpe"] >= r["A"]["sharpe"] + 0.05]
    pos = [n for n, r in idx.items() if r["short"] > 0]
    k1, k2, k3 = len(up) >= 4, "S&P 500" in up, len(pos) >= 4
    print(f"  Part 1.1: B's Sharpe higher by 0.05 on ≥ 4 of 6 indices — {len(up)} ({', '.join(up) or 'none'}) — {'yes' if k1 else 'no'}")
    print(f"  Part 1.2: on the S&P 500 — {'yes' if k2 else 'no'}")
    print(f"  Part 1.3: shorts in profit on ≥ 4 of 6 — {len(pos)} ({', '.join(pos) or 'none'}) — {'yes' if k3 else 'no'}")
    print(f"  OUTCOME of part 1: {'THE SHORT WORKS' if k1 and k2 and k3 else 'DOES NOT WORK'}")
    n = len(coins)
    better = sum(r["B"]["sharpe"] > r["A"]["sharpe"] for r in coins.values())
    dd_ok = sum(r["B"]["dd"] >= r["A"]["dd"] - 5 for r in coins.values())
    short_pos = sum(r["short"] > 0 for r in coins.values())
    print(f"  Part 2: B's Sharpe higher on {better} of {n} (need ≥ {int(np.ceil(n * 2 / 3))}) — "
          f"{'yes' if better >= n * 2 / 3 else 'no'}; drawdown no worse by 5 pp — {dd_ok} of {n}; shorts in profit — {short_pos} of {n}")


if __name__ == "__main__":
    main()
