"""Summary table for the validation coins: on which coins the strategy is consistently worse than buy & hold.

7 checks (strategy Sharpe > buy & hold Sharpe; the 7th — Sharpe on the mirror chart > 0):
  1 champion (20/150 + MA150 on BTC), full period; 2 the same on 2017-08 → 2023-11; 3 the same on 2024–2026;
  4 walk-forward of the champion's procedure (1095/182, grid ema_cross_ma200);
  5 parameters from S&P 60/200 + MA200, 2024–2026; 6 parameters from 6 indices 5/150 without a filter, 2017–2023;
  7 mirror chart (1/coin price, filter on the mirrored BTC).
Plus the correlation of the coin's daily returns with BTC.

Run from the project root (needs candles: python -m bot download and download --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/coin_scoreboard.py
Conclusions are in docs/research/coin_scoreboard.md. The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from bot.backtest import run_backtest, segment_metrics  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402
from mirror_test import from_closes  # noqa: E402

warnings.filterwarnings("ignore")
P1 = (pd.Timestamp("2017-08-17", tz="UTC"), pd.Timestamp("2023-11-28", tz="UTC"))
NAMES = ["1 champ. full", "2 champ. 2017–23", "3 champ. 2024–26", "4 walk-forward",
         "5 S&P 2024–26", "6 6 indices 2017–23", "7 mirror > 0"]


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    daily = {}

    def load_daily(sym):
        if sym not in daily:
            daily[sym] = load_candles("binance", sym, "1d")
        return daily[sym]

    def flt(ma):
        return None if ma is None else {"name": "ma_regime",
                                        "params": {"period": ma, "reference_symbol": "BTC/USDT"}}

    def run(c, f, s, ma, load=load_daily):
        return run_backtest(c, "ema_cross", {"fast": f, "slow": s}, timeframe="4h", filter=flt(ma),
                            load_daily=load, train_ratio=bt["train_ratio"], **kw)

    btc4 = load_candles("binance", "BTC/USDT", "4h")
    btc_r = load_daily("BTC/USDT")["close"].pct_change()
    rows = []
    for coin in cfg["validation_symbols"]:
        c = load_candles("binance", coin, "4h")
        s, e = int(c.index.searchsorted(P1[0])), int(c.index.searchsorted(P1[1]))
        champ = run(c, 20, 150, 150)
        p1 = segment_metrics(champ.simulation, s, e, "4h") if e - s > 2 else None
        try:
            wf = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, flt(150),
                                 {"fast": [10, 20, 30], "slow": [50, 100, 150],
                                  "filter.period": [100, 150, 200, 250]},
                                 timeframe="4h", train_days=1095, test_days=182,
                                 load_daily=load_daily, **kw).summary
        except ValueError:
            wf = None
        spx = run(c, 60, 200, 200).segments["test"]
        six = run(c, 5, 150, None)
        six_p1 = segment_metrics(six.simulation, s, e, "4h") if e - s > 2 else None
        mb = (1e6 / btc4["close"].reindex(c.index).ffill()).resample("1D").last().dropna()
        mdaily = pd.DataFrame({"open": mb, "high": mb, "low": mb, "close": mb, "volume": 1.0})
        mir = run(from_closes(c.index, 1e6 / c["close"].to_numpy()), 20, 150, 150,
                  load=lambda sym: mdaily).segments["full"]
        full, test = champ.segments["full"], champ.segments["test"]
        checks = [full["sharpe"] > full["bh_sharpe"],
                  None if p1 is None else p1["sharpe"] > p1["bh_sharpe"],
                  test["sharpe"] > test["bh_sharpe"],
                  None if wf is None else wf["chosen_sharpe"] > wf["buy_hold_sharpe"],
                  spx["sharpe"] > spx["bh_sharpe"],
                  None if six_p1 is None else six_p1["sharpe"] > six_p1["bh_sharpe"],
                  mir["sharpe"] > 0]
        r = load_daily(coin)["close"].pct_change()
        corr = pd.concat([btc_r, r], axis=1, join="inner").dropna().corr().iloc[0, 1]
        rows.append({"coin": coin.split("/")[0], "start": c.index[0], "end": c.index[-1], "checks": checks,
                     "sh": full["sharpe"], "bh": full["bh_sharpe"], "sh_t": test["sharpe"], "bh_t": test["bh_sharpe"],
                     "wf": None if wf is None else wf["chosen_sharpe"], "mir": mir["sharpe"], "corr": corr})
        print(f"  computed: {coin}", flush=True)

    def score(row):
        return sum(bool(v) for v in row["checks"] if v is not None)

    print(f"\n{'coin':6}{'history':>18}  " + " ".join(f"{n.split()[0]:>2}" for n in NAMES)
          + "  total | Sharpe full: str./B&H | 2024–26: str./B&H |  WF  | mirr. | corr. with BTC")
    for row in sorted(rows, key=score):
        marks = " ".join(f"{'✓' if v else ('—' if v is None else '✗'):>2}" for v in row["checks"])
        n_all = sum(v is not None for v in row["checks"])
        wf_s = f"{row['wf']:5.2f}" if row["wf"] is not None else "  —  "
        print(f"{row['coin']:6}{row['start']:%Y-%m} → {row['end']:%Y-%m}  {marks}  {score(row)}/{n_all} | "
              f"{row['sh']:5.2f} / {row['bh']:5.2f}     | {row['sh_t']:5.2f} / {row['bh_t']:5.2f}  | {wf_s} | "
              f"{row['mir']:5.2f} | {row['corr']:+.2f}")
    print("\nchecks: " + "; ".join(NAMES))


if __name__ == "__main__":
    main()
