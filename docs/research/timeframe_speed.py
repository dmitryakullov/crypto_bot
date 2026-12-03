"""Timeframe or speed? The champion on 1h / 2h / 4h with the same candle counts and with the same speed
in time, with and without fees. 2h candles are built from 1h (not downloaded).

Run from the project root (Binance 1h, 4h and 1d candles needed: python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/timeframe_speed.py
Conclusions are in docs/research/timeframe_speed.md. The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402

warnings.filterwarnings("ignore")
# champion parameters (decision #22): (fast, slow) in 4h candles, filter period in days
CHAMPION = {"BTC": ((20, 150), 150), "ETH": ((10, 150), 200)}


def to_2h(c1: pd.DataFrame) -> pd.DataFrame:
    """Two hourly candles -> one 2h: open of the first, close of the second, max/min, sum of volumes."""
    g = c1.resample("2h", label="left", closed="left")
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                        "close": g["close"].last(), "volume": g["volume"].sum(),
                        "n": g["close"].count()})
    out = out[out["n"] == 2].drop(columns="n")  # only full 2h candles
    out["timestamp"] = (out.index - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)
    return out


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    daily = load_candles("binance", "BTC/USDT", "1d")
    print(f"{'coin':6}{'tf':>4}{'params':>11}{'fee':>10}{'trades':>8}{'full Sh':>9}"
          f"{'DD':>7}{'test Sh':>11}{'test ret.':>13}")
    for coin, ((f, s), ma) in CHAMPION.items():
        c1 = load_candles("binance", f"{coin}/USDT", "1h")
        data = {"1h": c1, "2h": to_2h(c1), "4h": load_candles("binance", f"{coin}/USDT", "4h")}
        flt = {"name": "ma_regime", "params": {"period": ma, "reference_symbol": "BTC/USDT"}}
        # the same candle counts (faster in time) and the same speed in time (more candles)
        runs = [("4h", f, s), ("2h", f, s), ("2h", 2 * f, 2 * s), ("1h", f, s), ("1h", 4 * f, 4 * s)]
        for tf, ff, ss in runs:
            for mult in (1.0, 0.0):
                seg = run_backtest(data[tf], "ema_cross", {"fast": ff, "slow": ss}, timeframe=tf,
                                   filter=flt, load_daily=lambda sym: daily, initial_capital=1000,
                                   fee_rate=bt["fee_rate"] * mult,
                                   slippage_rate=bt["slippage_rate"] * mult,
                                   train_ratio=bt["train_ratio"]).segments
                print(f"{coin:6}{tf:>4}{f'{ff}/{ss}':>11}{'usual' if mult else 'none':>10}"
                      f"{seg['full']['n_trades']:>8}{seg['full']['sharpe']:>9.2f}"
                      f"{seg['full']['max_dd_pct']:>6.0f}%{seg['test']['sharpe']:>11.2f}"
                      f"{seg['test']['return_pct']:>+12.1f}%")
        print()


if __name__ == "__main__":
    main()
