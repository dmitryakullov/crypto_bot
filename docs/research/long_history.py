"""The champion's idea on long history: S&P 500 (from 1927) and gold (from 2000), then transfer to BTC/ETH.

Strategy: ema_cross + the ma_regime filter on the MA of the asset ITSELF (S&P for S&P, gold for gold),
the ema_cross_ma200 grid (36 variants) on 1d candles. Fees and slippage are as in the config
(0.1% + 0.05%, generous for stocks). Metrics are computed over the asset's actual trading days.

Run from the project root (first docs/research/long_history_fetch.py and python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/long_history.py
Conclusions — in docs/research/long_history.md. The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config, strategy_id  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.walkforward import expand_grid  # noqa: E402

warnings.filterwarnings("ignore")
CHAMPION = {"BTC parameters 20/150+MA150": ({"fast": 20, "slow": 150}, 150),
            "ETH parameters 10/150+MA200": ({"fast": 10, "slow": 150}, 200),
            "textbook 50/200+MA200": ({"fast": 50, "slow": 200}, 200)}
PERIODS = [("1928", "1949"), ("1950", "1979"), ("1980", "1999"), ("2000", "2026")]


def metrics(equity: pd.Series, in_pos: pd.Series | None = None) -> dict:
    eq = equity.dropna()
    r = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    ppy = len(r) / years if years > 0 else 252
    sh = r.mean() / r.std() * np.sqrt(ppy) if r.std() > 0 else 0.0
    curve = eq.to_numpy()
    dd = float((curve / np.maximum.accumulate(curve) - 1).min() * 100)
    cagr = ((eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1) * 100 if years > 0 else 0.0
    out = {"sharpe": float(sh), "cagr": float(cagr), "dd": dd}
    if in_pos is not None:
        out["in_pos"] = float(in_pos.loc[eq.index].mean() * 100)
    return out


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
              train_ratio=bt["train_ratio"])
    base = next(s for s in cfg["strategies"] if strategy_id(s) == "ema_cross_ma200")

    assets = {"S&P 500": ("yahoo", "SPX/USD"), "Gold": ("yahoo", "GOLD/USD"),
              "BTC": ("binance", "BTC/USDT"), "ETH": ("binance", "ETH/USDT")}
    candles = {name: load_candles(src, sym, "1d") for name, (src, sym) in assets.items()}

    def run(name, params, ma_period):
        src, sym = assets[name]
        # the filter looks at the MA of the asset itself (for BTC/ETH — at BTC, as for the champion)
        ref = "BTC/USDT" if src == "binance" else sym
        flt = {"name": "ma_regime", "params": {"period": ma_period, "reference_symbol": ref}}
        res = run_backtest(candles[name], "ema_cross", params, timeframe="1d", filter=flt,
                           load_daily=lambda s: load_candles("binance" if s.endswith("USDT") else "yahoo", s, "1d"),
                           **kw)
        return res.simulation

    combos = expand_grid(base["params"], None, {k: v for k, v in base["grid"].items() if k != "filter.period"})
    periods_ma = base["grid"]["filter.period"]
    grid = [(c.params, p) for c in combos for p in periods_ma]   # 9 × 4 = 36

    def label(params, p):
        return f"{params['fast']}/{params['slow']}+MA{p}"

    results = {}
    for name in assets:
        sims = [run(name, prm, p) for prm, p in grid]
        results[name] = sims

    for name in ("S&P 500", "Gold"):
        c = candles[name]
        bh = c["close"] / c["close"].iloc[0] * 1000
        print(f"\n===== {name} 1d: {c.index[0]:%Y-%m-%d} → {c.index[-1]:%Y-%m-%d} "
              f"({len(c)} trading days) =====")
        bhm = metrics(bh)
        print(f"  buy & hold: Sharpe {bhm['sharpe']:.2f}, per year {bhm['cagr']:+.1f}%, drawdown {bhm['dd']:.0f}%")
        sh = np.array([metrics(s.equity)["sharpe"] for s in results[name]])
        print(f"  36 variants: Sharpe median {np.median(sh):.2f} [{sh.min():.2f} … {sh.max():.2f}], "
              f"better than B&H by Sharpe: {(sh > bhm['sharpe']).sum()} of 36")
        for title, (prm, p) in CHAMPION.items():
            s = run(name, prm, p)
            m = metrics(s.equity, s.in_position)
            print(f"  {title:28} Sharpe {m['sharpe']:.2f}, per year {m['cagr']:+.1f}%, drawdown {m['dd']:.0f}%, "
                  f"in position {m['in_pos']:.0f}%")
        best = int(np.argmax(sh))
        bm = metrics(results[name][best].equity, results[name][best].in_position)
        print(f"  best variant {label(*grid[best]):18} Sharpe {bm['sharpe']:.2f}, per year {bm['cagr']:+.1f}%, "
              f"drawdown {bm['dd']:.0f}%")
        if name == "S&P 500":
            s = run(name, *CHAMPION["BTC parameters 20/150+MA150"])
            print("  by period (BTC parameters vs B&H): Sharpe / drawdown")
            for a, b in PERIODS:
                sm, bmm = metrics(s.equity.loc[a:b]), metrics(bh.loc[a:b])
                print(f"    {a}–{b}: strategy {sm['sharpe']:.2f} / {sm['dd']:.0f}%   B&H {bmm['sharpe']:.2f} / {bmm['dd']:.0f}%")
        results[name + "_best"] = best

    print("\n===== Transfer: best S&P 500 / gold variant → BTC and ETH (1d) =====")
    for target in ("BTC", "ETH"):
        c = candles[target]
        bhm = metrics(c["close"] / c["close"].iloc[0] * 1000)
        sh = np.array([metrics(s.equity)["sharpe"] for s in results[target]])
        print(f"  {target}: B&H Sharpe {bhm['sharpe']:.2f} (drawdown {bhm['dd']:.0f}%); 36 variants: median "
              f"{np.median(sh):.2f} [{sh.min():.2f} … {sh.max():.2f}]")
        for src in ("S&P 500", "Gold"):
            b = results[src + "_best"]
            m = metrics(results[target][b].equity)
            rank = int((sh > sh[b]).sum()) + 1
            print(f"    fitted on {src:8} ({label(*grid[b])}): Sharpe {m['sharpe']:.2f}, drawdown {m['dd']:.0f}%, "
                  f"rank {rank} of 36")

    # Transfer "in candles": 1 day of S&P / gold = 1 crypto 4h candle (the parameters are the same numbers of candles,
    # the filter is the daily BTC MA, as for the champion). 4h metrics — as in the backtester (segments).
    print("\n===== Transfer in candles: best S&P / gold (1d) variant → BTC and ETH on 4h =====")
    c4 = {t: load_candles("binance", f"{t}/USDT", "4h") for t in ("BTC", "ETH")}
    champ = {"BTC": ({"fast": 20, "slow": 150}, 150), "ETH": ({"fast": 10, "slow": 150}, 200)}
    for target in ("BTC", "ETH"):
        def seg4(prm, p, target=target):
            flt = {"name": "ma_regime", "params": {"period": p, "reference_symbol": "BTC/USDT"}}
            return run_backtest(c4[target], "ema_cross", prm, timeframe="4h", filter=flt,
                                load_daily=lambda s: load_candles("binance", s, "1d"), **kw).segments
        segs = [seg4(prm, p) for prm, p in grid]
        full = np.array([s["full"]["sharpe"] for s in segs])
        test = np.array([s["test"]["sharpe"] for s in segs])
        s0 = segs[0]
        print(f"  {target} 4h: B&H Sharpe whole {s0['full']['bh_sharpe']:.2f} / test "
              f"{s0['test']['bh_sharpe']:.2f}; 36 variants: median {np.median(full):.2f} "
              f"[{full.min():.2f} … {full.max():.2f}], test median {np.median(test):.2f}")
        cs = seg4(*champ[target])
        print(f"    champion ({label(*champ[target])}): whole {cs['full']['sharpe']:.2f} "
              f"(drawdown {cs['full']['max_dd_pct']:.0f}%), test {cs['test']['sharpe']:.2f}")
        for src in ("S&P 500", "Gold"):
            b = results[src + "_best"]
            s = segs[b]
            print(f"    fitted on {src:8} ({label(*grid[b])}): whole {s['full']['sharpe']:.2f} "
                  f"(drawdown {s['full']['max_dd_pct']:.0f}%, rank {int((full > full[b]).sum()) + 1} of 36), "
                  f"test {s['test']['sharpe']:.2f} (rank {int((test > test[b]).sum()) + 1})")


if __name__ == "__main__":
    main()
