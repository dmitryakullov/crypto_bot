"""Charts of the champion's trades: BTC and ETH price (4h), buys — green ▲, sells — red ▼,
time in position — light green background, the gray strip at the bottom — the MA filter on daily BTC forbids buying.

Three periods: the full history (logarithmic scale), the last 4 years, the last half year (with EMA lines and trade %).
Parameters — the champion's current parameters from the config. They were chosen on 2023-11 → 2026-11, so the chart is
an illustration of WHERE the bot buys and sells, not proof that the strategy works (the honest assessment is
walk-forward, docs/strategies/regime_filters.md).

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/champion_trades_chart.py [--source binance|bybit]
Images: reports/charts/champion_<period>.png (not in git). The backtest journal is not written.
"""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import FILTERS  # noqa: E402

OUT = ROOT / "reports" / "charts"
PAIRS = [("BTC/USDT", "champion_btc_4h"), ("ETH/USDT", "champion_eth_4h")]
TF = "4h"


def run(source: str):
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    by_id = {s.get("id", s["name"]): s for s in cfg["strategies"]}
    daily = lambda sym: load_candles(source, sym, "1d")  # noqa: E731
    out = {}
    for symbol, sid in PAIRS:
        s = by_id[sid]
        c = load_candles(source, symbol, TF)
        r = run_backtest(c, s["name"], s["params"], timeframe=TF, filter=s["filter"], load_daily=daily,
                         initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
                         train_ratio=bt["train_ratio"])
        allowed = FILTERS[s["filter"]["name"]].mask(c, timeframe=TF, load_daily=daily, **s["filter"]["params"])
        out[symbol] = dict(candles=c, result=r, allowed=allowed, strategy=s)
    return out


def trades_table(r) -> pd.DataFrame:
    t = r.simulation.trades.copy()
    if r.simulation.open_trade:
        o = r.simulation.open_trade
        t = pd.concat([t, pd.DataFrame([{"entry_time": o["entry_time"], "entry_price": o["entry_price"],
                                         "exit_time": pd.NaT, "exit_price": float("nan"), "pnl_pct": float("nan")}])],
                      ignore_index=True)
    return t


def draw(data: dict, start: pd.Timestamp, title: str, path: Path, *, log: bool, detail: bool) -> None:
    fig, axes = plt.subplots(len(data), 1, figsize=(18, 5.2 * len(data)), squeeze=False)
    for ax, (symbol, d) in zip(axes[:, 0], data.items()):
        c, r, s = d["candles"], d["result"], d["strategy"]
        c = c[c.index >= start]
        close = c["close"]
        ax.plot(close.index, close, color="#333333", lw=0.8, label=f"{symbol} (4h close)")
        if detail:
            p = s["params"]
            full = d["candles"]["close"]
            for span, col in ((p["fast"], "#1f77b4"), (p["slow"], "#ff7f0e")):
                ema = full.ewm(span=span, adjust=False).mean()
                ax.plot(ema[ema.index >= start].index, ema[ema.index >= start], color=col, lw=1, alpha=0.8,
                        label=f"EMA {span}")
        # time in position — light green background
        inpos = r.simulation.in_position.reindex(c.index).fillna(0).astype(bool)
        ax.fill_between(c.index, 0, 1, where=inpos, transform=ax.get_xaxis_transform(),
                        color="#2ca02c", alpha=0.10, step="post", lw=0)
        # the filter forbids buying — gray strip at the bottom
        allowed = d["allowed"].reindex(c.index)
        ax.fill_between(c.index, 0, 0.035, where=(allowed == 0), transform=ax.get_xaxis_transform(),
                        color="#7f7f7f", alpha=0.7, step="post", lw=0)
        # start of history: the average still has few days — the backtest does not buy either
        ax.fill_between(c.index, 0, 0.035, where=allowed.isna(), transform=ax.get_xaxis_transform(),
                        color="#c7c7c7", alpha=0.7, step="post", lw=0, hatch="//")
        t = trades_table(r)
        t_in = t[t["entry_time"] >= start]
        t_out = t[(t["exit_time"] >= start) & t["exit_time"].notna()]
        ax.scatter(t_in["entry_time"], t_in["entry_price"], marker="^", s=70 if detail else 40, color="#00a83e",
                   edgecolor="black", lw=0.5, zorder=5, label=f"buy ({len(t_in)})")
        ax.scatter(t_out["exit_time"], t_out["exit_price"], marker="v", s=70 if detail else 40, color="#e0161b",
                   edgecolor="black", lw=0.5, zorder=5, label=f"sell ({len(t_out)})")
        if detail:
            for _, row in t_out.iterrows():
                ax.annotate(f"{row['pnl_pct']:+.1f}%", (row["exit_time"], row["exit_price"]), textcoords="offset points",
                            xytext=(0, -16), ha="center", fontsize=8,
                            color="#00802f" if row["pnl_pct"] > 0 else "#c00000")
        # period result: strategy and buy & hold
        eq = r.simulation.equity[r.simulation.equity.index >= start]
        bh = r.simulation.buy_hold[r.simulation.buy_hold.index >= start]
        st = (eq.iloc[-1] / eq.iloc[0] - 1) * 100
        hold = (bh.iloc[-1] / bh.iloc[0] - 1) * 100
        f = s["filter"]["params"]
        ax.set_title(f"{symbol}: champion EMA {s['params']['fast']}/{s['params']['slow']} + daily BTC above MA{f['period']}   |   "
                     f"over the period: bot {st:+.0f}%, buy & hold {hold:+.0f}%", fontsize=12, loc="left")
        if log:
            ax.set_yscale("log")
        ax.grid(alpha=0.3)
        ax.legend(loc="upper left", fontsize=9, ncol=3)
        ax.set_xlim(c.index[0], c.index[-1])
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m" if not detail else "%Y-%m-%d"))
    fig.suptitle(title, fontsize=14, x=0.01, ha="left")
    fig.text(0.01, 0.005, "Green background — the bot holds the coin. Gray strip at the bottom — daily BTC is below its average (buying forbidden); "
             "light hatching — the average still has too little history (no buying either).\n"
             "Parameters were chosen on 2023-11 → 2026-11: this is an illustration, not a check of the strategy.", fontsize=9, color="#555555")
    fig.tight_layout(rect=(0, 0.035, 1, 0.97))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    print(f"  {path.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="binance", choices=["binance", "bybit"])
    a = ap.parse_args()
    data = run(a.source)
    end = min(d["candles"].index[-1] for d in data.values())
    first = max(d["candles"].index[0] for d in data.values())
    print(f"Data {a.source} 4h: {first:%Y-%m-%d} → {end:%Y-%m-%d}")
    periods = [
        ("all", first, f"Champion's trades over the full history ({first:%Y} → {end:%Y-%m}), logarithmic scale", True, False),
        ("4y", end - pd.Timedelta(days=4 * 365), "Champion's trades over the last 4 years", True, False),
        ("6m", end - pd.Timedelta(days=182), "Champion's trades over the last half year (EMA lines, % — trade result)", False, True),
    ]
    for name, start, title, log, detail in periods:
        draw(data, start, title, OUT / f"champion_{name}_{a.source}.png", log=log, detail=detail)


if __name__ == "__main__":
    main()
