"""The champion on BTC before 2017 (Bitstamp 2013–2017). Procedure and criteria — docs/research/bitstamp_history.md.

Run from the project root (data first: docs/research/bitstamp_fetch.py):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/bitstamp_history.py
The backtest journal is not written. The volume rule is taken unchanged from docs/research/rel_volume.py.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "research"))

import rel_volume as rv  # noqa: E402  (registers the strategy ema_ma_vol: champion + volume at entry)
from bot.backtest import YEAR_MS, max_drawdown_pct, run_backtest, segment_metrics, sharpe_ratio  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles, timeframe_to_ms  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
START, NEW_END = "2013-01-01", "2017-08-17"
CHAMP = {"fast": 20, "slow": 150, "ma_period": 150}
WINDOWS = [(730, 91), (1095, 182)]
VARIANTS = {"no volume": 0, "volume ≥ 1.5": rv.RV_T}


def curve_stats(curve: pd.Series) -> dict:
    arr = curve.to_numpy()
    total = arr[-1] / arr[0] - 1
    return {"ret": total * 100, "dd": max_drawdown_pct(arr),
            "sharpe": sharpe_ratio(arr, YEAR_MS / timeframe_to_ms(TF))}


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['dd']:4.0f}% / {m['ret']:+7.0f}%"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    daily = load_candles("bitstamp", "BTC/USD", "1d")
    rv.LOADER["daily"] = lambda symbol: daily       # the MA filter — on the daily BTC of the same exchange
    c = load_candles("bitstamp", "BTC/USD", TF, start=START)
    end_i = int(c.index.searchsorted(pd.Timestamp(NEW_END, tz="UTC")))
    print(f"Bitstamp BTC/USD 4h: {c.index[0]:%Y-%m-%d} → {c.index[-1]:%Y-%m-%d}, new segment up to {NEW_END} "
          f"({end_i} candles)", flush=True)

    # ---------- 0. check: "no volume" = the bot's ema_cross + ma_regime ----------
    ref = run_backtest(c, "ema_cross", {"fast": 20, "slow": 150}, timeframe=TF, train_ratio=bt["train_ratio"],
                       filter={"name": "ma_regime", "params": {"period": 150, "reference_symbol": "BTC/USD"}},
                       load_daily=lambda s: daily, **kw)
    mine = run_backtest(c, "ema_ma_vol", CHAMP, timeframe=TF, train_ratio=bt["train_ratio"], **kw)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine.simulation.equity.to_numpy())
    print(f"Check that \"no volume\" matches the bot's champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("The base does not match — not computing further")

    res = {}
    # ---------- 1. fixed parameters ----------
    print(f"\n===== 1. Fixed parameters 20/150 + MA150, segment {START} → {NEW_END}: Sharpe / drawdown / return =====")
    for fee_name, fee in (("fee 0.1%", bt["fee_rate"]), ("fee 0.5% (reference)", 0.005)):
        for name, t in VARIANTS.items():
            r = run_backtest(c, "ema_ma_vol", dict(CHAMP, vol_threshold=t), timeframe=TF, train_ratio=bt["train_ratio"],
                             initial_capital=1000, fee_rate=fee, slippage_rate=bt["slippage_rate"])
            m = segment_metrics(r.simulation, 0, end_i, TF)
            res[("fixed", fee_name, name)] = m
            tr = r.simulation.trades
            tr = tr[pd.to_datetime(tr["entry_time"], utc=True) < pd.Timestamp(NEW_END, tz="UTC")]
            win = (tr["pnl_pct"] > 0).mean() * 100 if len(tr) else 0
            print(f"  {fee_name:24} {name:12} {m['sharpe']:5.2f} / {m['max_dd_pct']:4.0f}% / {m['return_pct']:+7.0f}%"
                  f"  | trades {len(tr)}, profitable {win:.0f}%")
            if fee_name == "fee 0.1%" and name == "no volume":
                years = r.years
        print(f"  {fee_name:24} {'buy & hold':12} {m['bh_sharpe']:5.2f} / {m['bh_max_dd_pct']:4.0f}% / {m['buy_hold_pct']:+7.0f}%",
              flush=True)
    print("\n  By year (no volume, fee 0.1%): strategy / buy & hold — return and drawdown")
    for y in years:
        if y["year"] <= 2017:
            print(f"    {y['year']}: {y['return_pct']:+6.0f}% / {y['max_dd_pct']:4.0f}%   B&H {y['buy_hold_pct']:+6.0f}% / "
                  f"{y['bh_max_dd_pct']:4.0f}%")

    # ---------- 2. walk-forward ----------
    for train, test in WINDOWS:
        print(f"\n===== 2. Walk-forward {train}/{test}: Sharpe / drawdown / return =====", flush=True)
        for name, t in VARIANTS.items():
            wf = run_walkforward(c, "ema_ma_vol", dict(CHAMP, vol_threshold=t), None, rv.WF_GRID, timeframe=TF,
                                 train_days=train, test_days=test, **kw)
            ch, bh = wf.curves["chosen"], wf.curves["buy_hold"]
            new = ch.index < pd.Timestamp(NEW_END, tz="UTC")
            res[("wf", train, name)] = curve_stats(ch[new])
            res[("wf_bh", train)] = curve_stats(bh[new])
            print(f"  {name:12} new segment {ch.index[0]:%Y-%m} → {NEW_END}: {fmt(res[('wf', train, name)])} | "
                  f"full period up to {ch.index[-1]:%Y-%m}: {fmt(curve_stats(ch))}")
            if t == 0:
                picks = wf.folds[wf.folds["test_start"] < pd.Timestamp(NEW_END, tz="UTC")]["chosen"].tolist()
        print(f"  {'buy & hold':12} new segment: {fmt(res[('wf_bh', train)])} | full period: {fmt(curve_stats(bh))}")
        print(f"  parameter choices on the new segment (no volume): {', '.join(map(str, picks))}", flush=True)

    # ---------- criteria ----------
    f0, f1 = res[("fixed", "fee 0.1%", "no volume")], res[("fixed", "fee 0.1%", "volume ≥ 1.5")]
    w0, w1, wb = res[("wf", 730, "no volume")], res[("wf", 730, "volume ≥ 1.5")], res[("wf_bh", 730)]
    a1 = abs(f0["max_dd_pct"]) <= 2 / 3 * abs(f0["bh_max_dd_pct"])
    a2 = f0["sharpe"] >= f0["bh_sharpe"]
    a3 = abs(w0["dd"]) <= 2 / 3 * abs(wb["dd"]) and w0["sharpe"] >= wb["sharpe"] - 0.1
    b1 = (f1["sharpe"] >= f0["sharpe"] + 0.05 and f1["max_dd_pct"] >= f0["max_dd_pct"] - 5
          and w1["sharpe"] >= w0["sharpe"] + 0.05 and w1["dd"] >= w0["dd"] - 5)
    print("\n===== Criteria (set in advance) =====")
    print(f"  A1. drawdown on N: {f0['max_dd_pct']:.0f}% versus B&H {f0['bh_max_dd_pct']:.0f}% (need ≤ 2/3) — {'yes' if a1 else 'no'}")
    print(f"  A2. Sharpe on N: {f0['sharpe']:.2f} versus B&H {f0['bh_sharpe']:.2f} — {'yes' if a2 else 'no'}")
    print(f"  A3. walk-forward 730/91 on the new segment: Sharpe {w0['sharpe']:.2f} versus B&H {wb['sharpe']:.2f}, "
          f"drawdown {w0['dd']:.0f}% versus {wb['dd']:.0f}% — {'yes' if a3 else 'no'}")
    verdict = ("CONFIRMED" if a1 and a2 and a3 else
               "protection from falls confirmed, return — not" if a1 else "NOT CONFIRMED")
    print(f"  Result A (the champion's idea): {verdict}")
    print(f"  B. volume: fixed {f0['sharpe']:.2f} → {f1['sharpe']:.2f}, walk-forward 730/91 {w0['sharpe']:.2f} → "
          f"{w1['sharpe']:.2f} — {'CONFIRMED' if b1 else 'NOT CONFIRMED'}")


if __name__ == "__main__":
    main()
