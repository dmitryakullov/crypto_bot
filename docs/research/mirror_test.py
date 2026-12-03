"""Champion stress test: normal, mirrored (1/price) and time-reversed BTC 4h,
the ema_cross_ma200 grid (36 variants). The MA filter uses the daily BTC transformed in the same way.

Run from the project root (needs BTC 4h candles: python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/mirror_test.py
Conclusions — in docs/research/mirror_test.md. The backtest journal is not written.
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
CHAMPION_KEY = "fast=20 slow=150 filter.period=150 filter.reference_symbol=BTC/USDT"


def from_closes(index, closes) -> pd.DataFrame:
    """Candles from a series of closes: open = the previous candle's close (the strategy needs only close/open)."""
    close = pd.Series(closes, index=index)
    opn = close.shift(1).fillna(close.iloc[0])
    return pd.DataFrame({"open": opn, "high": np.maximum(opn, close), "low": np.minimum(opn, close),
                         "close": close, "volume": 1.0}, index=index)


def variants(c: pd.DataFrame) -> dict:
    lr = np.log(c["close"]).diff().fillna(0).to_numpy()
    # time backwards: the same returns in reverse order and with the opposite sign
    # (the price path is replayed from the end to the start; the 2017–26 rise turns into a fall)
    rev = np.exp(np.cumsum(np.concatenate([[0.0], -lr[1:][::-1]])))
    return {
        "normal": from_closes(c.index, c["close"].to_numpy()),
        "mirror 1/price": from_closes(c.index, 1e6 / c["close"].to_numpy()),
        "time backwards": from_closes(c.index, c["close"].iloc[-1] * rev),
    }


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
              train_ratio=bt["train_ratio"])
    base = next(s for s in cfg["strategies"] if strategy_id(s) == "ema_cross_ma200")
    combos = expand_grid(base["params"], base["filter"], base["grid"])
    keys = [k.key() for k in combos]
    ci = keys.index(CHAMPION_KEY)
    sharpes = {}
    for name, d in variants(load_candles("binance", "BTC/USDT", "4h")).items():
        dc = d["close"].resample("1D").last().dropna()
        daily = pd.DataFrame({"open": dc, "high": dc, "low": dc, "close": dc, "volume": 1.0})
        segs = [run_backtest(d, "ema_cross", k.params, timeframe="4h", filter=k.filter,
                             load_daily=lambda s, daily=daily: daily, **kw).segments["full"] for k in combos]
        sh = np.array([s["sharpe"] for s in segs])
        ret = np.array([s["return_pct"] for s in segs])
        dd = np.array([s["max_dd_pct"] for s in segs])
        sharpes[name] = sh
        s0 = segs[0]
        print(f"\n=== {name}: buy & hold {s0['buy_hold_pct']:+.0f}%, Sharpe {s0['bh_sharpe']:.2f}, "
              f"drawdown {s0['bh_max_dd_pct']:.0f}% ===")
        print(f"  36 variants: Sharpe median {np.median(sh):.2f} [{sh.min():.2f} … {sh.max():.2f}], "
              f"return median {np.median(ret):+.0f}%, drawdown median {np.median(dd):.0f}%")
        print(f"  champion 20/150+MA150: Sharpe {sh[ci]:.2f}, return {ret[ci]:+.0f}%, drawdown {dd[ci]:.0f}%")
        b = int(np.argmax(sh))
        print(f"  best: {keys[b].replace(' filter.reference_symbol=BTC/USDT', '')}, Sharpe {sh[b]:.2f}")
    o = sharpes["normal"]
    for name in ("mirror 1/price", "time backwards"):
        t = sharpes[name]
        b = int(np.argmax(t))
        print(f"\n{name}: rank correlation of the variants with the normal chart {pd.Series(o).rank().corr(pd.Series(t).rank()):+.2f}; "
              f"the best one here is rank {int((o > o[b]).sum()) + 1} of 36 on the normal chart")


if __name__ == "__main__":
    main()
