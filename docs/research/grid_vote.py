"""Hypothesis: "grid voting" is no worse than the champion's procedure. Procedure and criteria — docs/research/grid_vote.md.

Run from the project root (needs Binance 4h and 1d candles, including --validation, Bybit BTC/ETH and Bitstamp BTC/USD):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/grid_vote.py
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

from bot.backtest import YEAR_MS, max_drawdown_pct, run_backtest, segment_metrics, sharpe_ratio, simulate  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles, timeframe_to_ms  # noqa: E402
from bot.filters import ma_regime  # noqa: E402
from bot.strategy import ema_cross  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
P1 = ("2017-08-17", "2023-11-28")
FAST, SLOW, MA = [10, 20, 30], [50, 100, 150], [100, 150, 200, 250]
MAJORITY = 19   # out of 36
CHAMP = {"BTC": ({"fast": 20, "slow": 150}, 150), "ETH": ({"fast": 10, "slow": 150}, 200)}


def flt(period, ref):
    return {"name": "ma_regime", "params": {"period": period, "reference_symbol": ref}}


def vote_share(c: pd.DataFrame, load_daily, ref: str) -> pd.Series:
    masks = {p: ma_regime.mask(c, timeframe=TF, load_daily=load_daily, period=p, reference_symbol=ref).fillna(0)
             for p in MA}
    total = sum(ema_cross.signals(c, fast=f, slow=s) * masks[p] for f, s, p in product(FAST, SLOW, MA))
    return total / 36


def stats(curve: pd.Series) -> dict:
    arr = curve.to_numpy()
    return {"sharpe": sharpe_ratio(arr, YEAR_MS / timeframe_to_ms(TF)), "dd": max_drawdown_pct(arr),
            "ret": (arr[-1] / arr[0] - 1) * 100}


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['dd']:4.0f}%"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    res = {}

    def loader(source):
        store = {}

        def load(sym):
            if sym not in store:
                store[sym] = load_candles(source, sym, "1d")
            return store[sym]
        return load

    def run_all(c, ld, ref):
        share = vote_share(c, ld, ref)
        maj = simulate(c, (share * 36 >= MAJORITY).astype(int), **kw)
        frac = simulate(c, share, rebalance_threshold=0.10, **kw)
        return maj, frac

    def window(sim_equity, a, b):
        s = sim_equity
        return s[(s.index >= a) & (s.index <= b)]

    # ---------- 0. check: simulate on the champion's signal = the champion's run_backtest ----------
    ld = loader("binance")
    c = load_candles("binance", "BTC/USDT", TF)
    ref_bt = run_backtest(c, "ema_cross", CHAMP["BTC"][0], timeframe=TF, filter=flt(150, "BTC/USDT"),
                          load_daily=ld, train_ratio=bt["train_ratio"], **kw)
    sig = ema_cross.signals(c, **CHAMP["BTC"][0]) * ma_regime.mask(c, timeframe=TF, load_daily=ld, period=150).fillna(0)
    same = np.allclose(simulate(c, sig.astype(int), **kw).equity.to_numpy(), ref_bt.simulation.equity.to_numpy())
    print(f"Calculation matches the bot champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("Baseline does not match — not computing further")

    # ---------- Binance: BTC, ETH and validation coins ----------
    print("\n===== Walk-forward period: champion procedure vs voting (Sharpe / drawdown) =====", flush=True)
    coins = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]]
    for coin in coins:
        c = load_candles("binance", f"{coin}/USDT", TF)
        maj, frac = run_all(c, ld, "BTC/USDT")
        try:
            wf = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, flt(200, "BTC/USDT"),
                                 {"fast": FAST, "slow": SLOW, "filter.period": MA}, timeframe=TF,
                                 train_days=1095, test_days=182, load_daily=ld, **kw)
        except ValueError:
            print(f"  {coin:5} not enough data for walk-forward")
            continue
        ch = wf.curves["chosen"]
        a, b = ch.index[0], ch.index[-1]
        res[("wf", coin)] = {"proc": stats(ch), "maj": stats(window(maj.equity, a, b)),
                             "frac": stats(window(frac.equity, a, b)), "bh": stats(wf.curves["buy_hold"])}
        r = res[("wf", coin)]
        extra = ""
        if coin in CHAMP:
            params, p = CHAMP[coin]
            champ = run_backtest(c, "ema_cross", params, timeframe=TF, filter=flt(p, "BTC/USDT"), load_daily=ld,
                                 train_ratio=bt["train_ratio"], **kw).simulation
            s = int(c.index.searchsorted(pd.Timestamp(P1[0], tz="UTC")))
            e = int(c.index.searchsorted(pd.Timestamp(P1[1], tz="UTC")))
            res[("p1", coin)] = {"champ": segment_metrics(champ, s, e, TF)["sharpe"],
                                 "maj": segment_metrics(maj, s, e, TF)["sharpe"],
                                 "frac": segment_metrics(frac, s, e, TF)["sharpe"]}
            q = res[("p1", coin)]
            extra = (f" || P1 Sharpe: champion {q['champ']:.2f}, voting {q['maj']:.2f}, share {q['frac']:.2f}"
                     f" || whole period: trades champion {len(champ.trades)}, voting {len(maj.trades)}; "
                     f"in position {champ.in_position.mean() * 100:.0f}% / {maj.in_position.mean() * 100:.0f}%")
        print(f"  {coin:5} {a:%Y-%m} → | procedure {fmt(r['proc'])} | voting {fmt(r['maj'])} | "
              f"vote share {fmt(r['frac'])} | B&H {fmt(r['bh'])}{extra}", flush=True)

    # ---------- Bybit and Bitstamp: against the fixed champion ----------
    print("\n===== Bybit 2022–2026 and Bitstamp 2013–2017: fixed champion vs voting =====")
    cases = [("bybit", "BTC/USDT", "BTC", "2022-01-01", None), ("bybit", "ETH/USDT", "ETH", "2022-01-01", None),
             ("bitstamp", "BTC/USD", "BTC", "2013-01-01", "2017-08-17")]
    for source, sym, coin, start, end in cases:
        ldx = loader(source)
        ref = f"BTC/{sym.split('/')[1]}"
        c = load_candles(source, sym, TF, start=start, end=end)
        maj, frac = run_all(c, ldx, ref)
        params, p = CHAMP[coin]
        champ = run_backtest(c, "ema_cross", params, timeframe=TF, filter=flt(p, ref), load_daily=ldx,
                             train_ratio=bt["train_ratio"], **kw).simulation
        res[(source, coin)] = {"champ": stats(champ.equity), "maj": stats(maj.equity), "frac": stats(frac.equity),
                               "bh": stats(champ.buy_hold)}
        r = res[(source, coin)]
        print(f"  {source:8} {coin} | champion {fmt(r['champ'])} | voting {fmt(r['maj'])} | share {fmt(r['frac'])} | "
              f"B&H {fmt(r['bh'])} | trades {len(champ.trades)} / {len(maj.trades)}", flush=True)

    # ---------- criteria ----------
    print("\n===== Criteria (set in advance) =====")
    k1 = all(res[("wf", x)]["maj"]["sharpe"] >= res[("wf", x)]["proc"]["sharpe"] - 0.05
             and res[("wf", x)]["maj"]["dd"] >= res[("wf", x)]["proc"]["dd"] - 5 for x in ("BTC", "ETH"))
    better = all(res[("wf", x)]["maj"]["sharpe"] >= res[("wf", x)]["proc"]["sharpe"] + 0.05 for x in ("BTC", "ETH"))
    val = [s.split("/")[0] for s in cfg["validation_symbols"] if ("wf", s.split("/")[0]) in res]
    n_ok = sum(res[("wf", x)]["maj"]["sharpe"] >= res[("wf", x)]["proc"]["sharpe"] - 0.05 for x in val)
    n_better = sum(res[("wf", x)]["maj"]["sharpe"] >= res[("wf", x)]["proc"]["sharpe"] + 0.05 for x in val)
    k2 = n_ok >= 2 * len(val) / 3
    k3 = all(res[("p1", x)]["maj"] >= res[("p1", x)]["champ"] - 0.05 for x in ("BTC", "ETH"))
    k4 = all(res[("bybit", x)]["maj"]["sharpe"] >= res[("bybit", x)]["champ"]["sharpe"] - 0.05 for x in ("BTC", "ETH"))
    k5 = res[("bitstamp", "BTC")]["maj"]["sharpe"] >= res[("bitstamp", "BTC")]["champ"]["sharpe"] - 0.05
    for x in ("BTC", "ETH"):
        r = res[("wf", x)]
        print(f"  {x} walk-forward period: procedure {fmt(r['proc'])} → voting {fmt(r['maj'])}")
    print(f"  1. BTC and ETH no worse than the procedure (−0.05, drawdown ±5 pp) — {'yes' if k1 else 'no'}")
    print(f"  2. validation coins: no worse on {n_ok} of {len(val)} (need ≥ 2/3), better by 0.05+ on {n_better} — "
          f"{'yes' if k2 else 'no'}")
    print(f"  3. P1 no worse than the fixed champion on BTC and ETH — {'yes' if k3 else 'no'}")
    print(f"  4. Bybit no worse on BTC and ETH — {'yes' if k4 else 'no'}")
    print(f"  5. Bitstamp 2013–2017 no worse — {'yes' if k5 else 'no'}")
    ok = k1 and k2 and k3 and k4 and k5
    label = " (BETTER THAN THE PROCEDURE)" if ok and better and n_better >= 2 * len(val) / 3 else ""
    print(f"  OUTCOME: {'ACCEPTED AS A CANDIDATE' + label if ok else 'REJECTED'}")


if __name__ == "__main__":
    main()
