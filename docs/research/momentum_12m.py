"""Hypothesis: 12-month momentum is no worse than the champion. Procedure and criteria — docs/research/momentum_12m.md.

Run from the project root (needs Binance 4h and 1d candles, including --validation, Bybit BTC/ETH and Bitstamp BTC/USD):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/momentum_12m.py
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

from grid_vote import FAST, MA, SLOW, CHAMP, P1, flt, stats  # noqa: E402
from bot.backtest import run_backtest, segment_metrics, simulate  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import align_daily  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
LOOKBACK = 365
VARIANTS = {"daily": "12-month momentum (every day)", "monthly": "once a month (reference)",
            "btc": "on BTC (reference)"}


def momentum_daily(daily: pd.DataFrame, monthly: bool) -> pd.Series:
    close = daily["close"]
    past = close.shift(LOOKBACK)
    sig = (close > past).astype(float)
    sig[past.isna()] = np.nan
    if monthly:
        sig = sig.groupby([sig.index.year, sig.index.month]).transform("first")
    return sig


def momentum_4h(c: pd.DataFrame, daily: pd.DataFrame, monthly: bool = False) -> pd.Series:
    return align_daily(c.index, TF, momentum_daily(daily, monthly)).fillna(0).astype(int)


def window(s: pd.Series, a, b) -> pd.Series:
    return s[(s.index >= a) & (s.index <= b)]


def daily_returns(eq: pd.Series) -> pd.Series:
    return eq.resample("1D").last().pct_change().dropna()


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

    ld = loader("binance")

    # ---------- 0. signal check: no look-ahead ----------
    c = load_candles("binance", "BTC/USDT", TF)
    d = ld("BTC/USDT")
    m4 = momentum_4h(c, d)
    t = pd.Timestamp("2022-06-15 08:00", tz="UTC")       # a 4h candle within the day 2022-06-15
    known = d.loc[:pd.Timestamp("2022-06-14", tz="UTC")]  # by this moment the last daily candle, 06-14, is closed
    expect = int(known["close"].iloc[-1] > d["close"].shift(LOOKBACK).loc[known.index[-1]])
    print(f"Signal check at {t}: {int(m4.loc[t])}, from the daily candle 2022-06-14: {expect} — "
          f"{'matches' if int(m4.loc[t]) == expect else 'DOES NOT MATCH'}", flush=True)
    if int(m4.loc[t]) != expect:
        raise SystemExit("The signal looks at the wrong daily candle — not computing further")

    def variant_sim(c, coin_daily, btc_daily, v):
        sig = momentum_4h(c, btc_daily if v == "btc" else coin_daily, monthly=(v == "monthly"))
        return simulate(c, sig, **kw)

    # ---------- Binance ----------
    print("\n===== Walk-forward period: champion procedure vs momentum (Sharpe / drawdown) =====", flush=True)
    coins = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]]
    for coin in coins:
        c = load_candles("binance", f"{coin}/USDT", TF)
        sims = {v: variant_sim(c, ld(f"{coin}/USDT"), ld("BTC/USDT"), v) for v in VARIANTS}
        try:
            wf = run_walkforward(c, "ema_cross", {"fast": 20, "slow": 150}, flt(200, "BTC/USDT"),
                                 {"fast": FAST, "slow": SLOW, "filter.period": MA}, timeframe=TF,
                                 train_days=1095, test_days=182, load_daily=ld, **kw)
        except ValueError:
            print(f"  {coin:5} not enough data for walk-forward")
            continue
        ch = wf.curves["chosen"]
        a, b = ch.index[0], ch.index[-1]
        r = {"proc": stats(ch), "bh": stats(wf.curves["buy_hold"])}
        r.update({v: stats(window(s.equity, a, b)) for v, s in sims.items()})
        res[("wf", coin)] = r
        extra = ""
        if coin in CHAMP:
            params, p = CHAMP[coin]
            champ = run_backtest(c, "ema_cross", params, timeframe=TF, filter=flt(p, "BTC/USDT"), load_daily=ld,
                                 train_ratio=bt["train_ratio"], **kw).simulation
            s = int(c.index.searchsorted(pd.Timestamp(P1[0], tz="UTC")))
            e = int(c.index.searchsorted(pd.Timestamp(P1[1], tz="UTC")))
            p1c, p1m = segment_metrics(champ, s, e, TF), segment_metrics(sims["daily"], s, e, TF)
            res[("p1", coin)] = {"champ": p1c, "mom": p1m}
            # step 5a: relation to the champion's procedure and a 50/50 blend over the walk-forward period
            rc, rm = daily_returns(ch), daily_returns(window(sims["daily"].equity, a, b))
            j = pd.concat([rc, rm], axis=1, keys=["c", "m"]).dropna()
            mix = 0.5 * (j["c"] + j["m"])
            sh = lambda x: float(x.mean() / x.std() * np.sqrt(365))  # noqa: E731
            res[("5a", coin)] = {"corr": float(j.corr().iloc[0, 1]), "mix": sh(mix), "champ": sh(j["c"]), "mom": sh(j["m"])}
            q = res[("5a", coin)]
            extra = (f"\n        P1: champion {p1c['sharpe']:.2f} / {p1c['max_dd_pct']:.0f}%, momentum {p1m['sharpe']:.2f} / "
                     f"{p1m['max_dd_pct']:.0f}% | trades over the whole period: champion {len(champ.trades)}, momentum "
                     f"{len(sims['daily'].trades)} | in position {champ.in_position.mean() * 100:.0f}% / "
                     f"{sims['daily'].in_position.mean() * 100:.0f}%"
                     f"\n        5a (daily returns): correlation {q['corr']:.2f}, 50/50 blend Sharpe {q['mix']:.2f} "
                     f"(champion {q['champ']:.2f}, momentum {q['mom']:.2f})")
        print(f"  {coin:5} {a:%Y-%m} → | procedure {fmt(r['proc'])} | momentum {fmt(r['daily'])} | "
              f"once a month {fmt(r['monthly'])} | on BTC {fmt(r['btc'])} | B&H {fmt(r['bh'])}{extra}", flush=True)

    # ---------- Bitstamp and Bybit ----------
    print("\n===== Bitstamp 2014–2017 and Bybit 2022–2026 (reference): fixed champion vs momentum =====")
    for source, sym, coin, start, end, cut in (("bitstamp", "BTC/USD", "BTC", "2013-01-01", "2017-08-17", "2014-01-01"),
                                               ("bybit", "BTC/USDT", "BTC", "2022-01-01", None, "2022-01-01"),
                                               ("bybit", "ETH/USDT", "ETH", "2022-01-01", None, "2022-01-01")):
        ldx = loader(source)
        ref = f"BTC/{sym.split('/')[1]}"
        c = load_candles(source, sym, TF, start=start, end=end)
        params, p = CHAMP[coin]
        champ = run_backtest(c, "ema_cross", params, timeframe=TF, filter=flt(p, ref), load_daily=ldx,
                             train_ratio=bt["train_ratio"], **kw).simulation
        mom = simulate(c, momentum_4h(c, ldx(sym)), **kw)
        cut_t = pd.Timestamp(cut, tz="UTC")
        r = {"champ": stats(champ.equity[champ.equity.index >= cut_t]),
             "mom": stats(mom.equity[mom.equity.index >= cut_t]),
             "bh": stats(champ.buy_hold[champ.buy_hold.index >= cut_t])}
        res[(source, coin)] = r
        print(f"  {source:8} {coin} from {cut[:4]} | champion {fmt(r['champ'])} | momentum {fmt(r['mom'])} | B&H {fmt(r['bh'])}",
              flush=True)

    # ---------- criteria ----------
    print("\n===== Criteria (set in advance) =====")
    k1 = all(res[("wf", x)]["daily"]["sharpe"] >= res[("wf", x)]["proc"]["sharpe"] - 0.05
             and res[("wf", x)]["daily"]["dd"] >= res[("wf", x)]["proc"]["dd"] - 5 for x in ("BTC", "ETH"))
    k2 = all(res[("p1", x)]["mom"]["sharpe"] >= res[("p1", x)]["champ"]["sharpe"] - 0.05
             and res[("p1", x)]["mom"]["max_dd_pct"] >= res[("p1", x)]["champ"]["max_dd_pct"] - 5 for x in ("BTC", "ETH"))
    val = [s.split("/")[0] for s in cfg["validation_symbols"] if ("wf", s.split("/")[0]) in res]
    n_ok = sum(res[("wf", x)]["daily"]["sharpe"] >= res[("wf", x)]["proc"]["sharpe"] - 0.05 for x in val)
    k3 = n_ok >= 2 * len(val) / 3
    k4 = res[("bitstamp", "BTC")]["mom"]["sharpe"] >= res[("bitstamp", "BTC")]["champ"]["sharpe"] - 0.05
    mix_ok = all(res[("5a", x)]["mom"] > 0 and res[("5a", x)]["corr"] < 0.3 and res[("5a", x)]["mix"] > res[("5a", x)]["champ"]
                 for x in ("BTC", "ETH"))
    for x in ("BTC", "ETH"):
        r, q = res[("wf", x)], res[("p1", x)]
        print(f"  {x}: walk-forward procedure {fmt(r['proc'])} → momentum {fmt(r['daily'])}; P1 champion "
              f"{q['champ']['sharpe']:.2f} / {q['champ']['max_dd_pct']:.0f}% → momentum {q['mom']['sharpe']:.2f} / "
              f"{q['mom']['max_dd_pct']:.0f}%")
    print(f"  1. walk-forward BTC and ETH no worse (−0.05, drawdown ±5 pp) — {'yes' if k1 else 'no'}")
    print(f"  2. P1 BTC and ETH no worse — {'yes' if k2 else 'no'}")
    print(f"  3. validation coins: no worse on {n_ok} of {len(val)} (need ≥ 2/3) — {'yes' if k3 else 'no'}")
    print(f"  4. Bitstamp 2014–2017 no worse — {'yes' if k4 else 'no'}")
    print(f"  OUTCOME: {'NO WORSE THAN THE CHAMPION (candidate for a simple replacement)' if k1 and k2 and k3 and k4 else 'WORSE THAN THE CHAMPION'}")
    print(f"  Candidate for a 50/50 blend (#39) — {'yes' if mix_ok else 'no'}")


if __name__ == "__main__":
    main()
