"""How costs (fee and slippage) affect the champion on 4h and on fast 1h parameters.
Futures funding is NOT included (its history is needed).

Run from the project root (needs BTC candles 4h, 1h and 1d: python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/fees.py
Conclusions are in docs/research/fees.md. The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.data import load_candles  # noqa: E402

warnings.filterwarnings("ignore")
# (name, fee per trade, slippage) — rates are approximate, check them on the exchange websites
SCENARIOS = [
    ("spot, as in the backtest", 0.001, 0.0005),
    ("spot, real BTC slippage", 0.001, 0.0001),
    ("futures, market orders", 0.00055, 0.0001),
    ("futures, limit orders", 0.0002, 0.0),
    ("no costs", 0.0, 0.0),
]
RUNS = [("4h", 20, 150, "4h 20/150 (champion)"), ("1h", 20, 150, "1h 20/150 (4x faster)"),
        ("1h", 80, 600, "1h 80/600 (same speed)")]


def main() -> None:
    daily = load_candles("binance", "BTC/USDT", "1d")
    flt = {"name": "ma_regime", "params": {"period": 150, "reference_symbol": "BTC/USDT"}}
    print(f"{'variant':30}{'costs':38}{'trades':>7}{'test return':>16}{'Sharpe':>8}"
          f"{'full return':>14}{'Sharpe':>8}")
    for tf, f, s, title in RUNS:
        c = load_candles("binance", "BTC/USDT", tf)
        for name, fee, slip in SCENARIOS:
            seg = run_backtest(c, "ema_cross", {"fast": f, "slow": s}, timeframe=tf, filter=flt,
                               load_daily=lambda sym: daily, initial_capital=1000, fee_rate=fee,
                               slippage_rate=slip, train_ratio=0.7).segments
            print(f"{title:30}{name + f' ({fee:.3%} + {slip:.2%})':38}{seg['full']['n_trades']:>7}"
                  f"{seg['test']['return_pct']:>+15.1f}%{seg['test']['sharpe']:>8.2f}"
                  f"{seg['full']['return_pct']:>+13.0f}%{seg['full']['sharpe']:>8.2f}")
        print()


if __name__ == "__main__":
    main()
