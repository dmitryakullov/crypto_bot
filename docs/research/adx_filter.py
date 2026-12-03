"""Hypothesis: ADX against "chop" improves the champion. Procedure and criteria — docs/research/adx_filter.md.

Run from the project root (needs Binance 4h and 1d candles, including --validation, and Bybit BTC/ETH):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/adx_filter.py
The backtest journal is not written. ADX and the entry rule live only in this script: the strategy is
registered in the registry for the duration of the run, the bot code does not change.
"""

import sys
import types
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest, segment_metrics  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.filters import ma_regime  # noqa: E402
from bot.strategy import STRATEGIES, ema_cross  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
P1 = ("2017-08-17", "2023-11-28")
BYBIT_START = "2022-01-01"
ADX_PERIOD, ADX_T = 14, 25
WF_GRID = {"fast": [10, 20, 30], "slow": [50, 100, 150], "ma_period": [100, 150, 200, 250]}
CHAMP = {"BTC": {"fast": 20, "slow": 150, "ma_period": 150},
         "ETH": {"fast": 10, "slow": 150, "ma_period": 200}}

LOADER = {"daily": None}   # daily candles of the source being computed now
_cache = {}


def fingerprint(candles: pd.DataFrame) -> tuple:
    """Cache key by content (an object's id can repeat after garbage collection)."""
    return (len(candles), candles.index[0], candles.index[-1],
            float(candles["close"].iloc[0]), float(candles["close"].iloc[-1]))


def adx(candles: pd.DataFrame, n: int) -> pd.Series:
    """Wilder's ADX: only past and current candles; the first 2n candles are NaN."""
    key = ("adx", fingerprint(candles), n)
    if key in _cache:
        return _cache[key]
    high, low, close = candles["high"], candles["low"], candles["close"]
    up, down = high.diff(), -low.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=candles.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=candles.index)
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    w = dict(alpha=1 / n, adjust=False)
    atr = tr.ewm(**w).mean()
    plus_di = 100 * plus_dm.ewm(**w).mean() / atr
    minus_di = 100 * minus_dm.ewm(**w).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    result = dx.ewm(**w).mean()
    result.iloc[: 2 * n] = np.nan
    _cache[key] = result
    return result


def ma_mask(candles: pd.DataFrame, period: int) -> pd.Series:
    key = ("ma", fingerprint(candles), period)
    if key not in _cache:
        m = ma_regime.mask(candles, timeframe=TF, load_daily=LOADER["daily"], period=period)
        _cache[key] = m.fillna(0).astype(int)
    return _cache[key]


def signals(candles: pd.DataFrame, *, fast: int, slow: int, ma_period: int,
            adx_threshold: float = 0, mode: str = "entry") -> pd.Series:
    """The champion (ema_cross × ma_regime on BTC) + ADX. adx_threshold=0 — exactly the champion.
    mode="entry": enter only when ADX >= the threshold, exit on the base signal.
    mode="mask": hold only while ADX >= the threshold."""
    base = ema_cross.signals(candles, fast=fast, slow=slow) * ma_mask(candles, ma_period)
    if not adx_threshold:
        return base
    strong = (adx(candles, ADX_PERIOD) >= adx_threshold).astype(int)  # NaN -> False
    if mode == "mask":
        return base * strong
    run = (base == 0).cumsum()                   # number of the segment where the base signal holds
    entered = (base * strong).groupby(run).cummax()  # in this segment ADX has already been >= the threshold
    return (entered * base).astype(int)


STRATEGIES["ema_ma_adx"] = types.SimpleNamespace(
    signals=signals, label=lambda p: f"{p['fast']}/{p['slow']} MA{p['ma_period']} ADX{p.get('adx_threshold', 0)}")


def trade_stats(trades: pd.DataFrame) -> str:
    if trades.empty:
        return "no trades"
    pnl = trades["pnl_pct"]
    win, loss = pnl[pnl > 0], pnl[pnl <= 0]
    return (f"{len(pnl)} trades, profitable {len(win) / len(pnl) * 100:.0f}%, "
            f"avg. +{win.mean() if len(win) else 0:.1f}% / {loss.mean() if len(loss) else 0:.1f}%, "
            f"losing trades smaller than −3%: {int(((pnl <= 0) & (pnl > -3)).sum())}")


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['max_dd_pct']:4.0f}% / {m['return_pct']:+7.0f}%"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    variants = {"no ADX": 0, "ADX at entry": ADX_T, "ADX mask (reference)": ADX_T}
    modes = {"no ADX": "entry", "ADX at entry": "entry", "ADX mask (reference)": "mask"}

    def daily_loader(source):
        store = {}

        def load(sym):
            if sym not in store:
                store[sym] = load_candles(source, sym, "1d")
            return store[sym]
        return load

    LOADER["daily"] = daily_loader("binance")
    res = {}

    # ---------- 0. check: "no ADX" = the champion from the bot ----------
    by_id = {s.get("id", s["name"]): s for s in cfg["strategies"]}
    c = load_candles("binance", "BTC/USDT", TF)
    ref = run_backtest(c, "ema_cross", by_id["champion_btc_4h"]["params"], timeframe=TF,
                       filter=by_id["champion_btc_4h"]["filter"], load_daily=LOADER["daily"],
                       train_ratio=bt["train_ratio"], **kw)
    mine = run_backtest(c, "ema_ma_adx", CHAMP["BTC"], timeframe=TF, train_ratio=bt["train_ratio"], **kw)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine.simulation.equity.to_numpy())
    print(f"Check against the BTC champion (the curves match): {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("The base does not match the champion — not computing further")

    # ---------- 1. fixed parameters, Binance ----------
    print("\n===== 1. The champion's fixed parameters, Binance 4h: Sharpe / drawdown / return =====")
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", TF)
        s = int(c.index.searchsorted(pd.Timestamp(P1[0], tz="UTC")))
        e = int(c.index.searchsorted(pd.Timestamp(P1[1], tz="UTC")))
        for name, t in variants.items():
            r = run_backtest(c, "ema_ma_adx", dict(CHAMP[coin], adx_threshold=t, mode=modes[name]),
                             timeframe=TF, train_ratio=bt["train_ratio"], **kw)
            p1 = segment_metrics(r.simulation, s, e, TF)
            res[("fixed", coin, name)] = {"full": r.segments["full"], "test": r.segments["test"], "P1": p1}
            print(f"  {coin} {name:20} full {fmt(r.segments['full'])} | P1 {fmt(p1)} | "
                  f"test {fmt(r.segments['test'])}")
            print(f"      {'':20} trades (full period): {trade_stats(r.simulation.trades)}")
        bh = res[("fixed", coin, "no ADX")]
        print(f"  {coin} buy & hold: full Sharpe {bh['full']['bh_sharpe']:.2f}, P1 {bh['P1']['bh_sharpe']:.2f}, "
              f"test {bh['test']['bh_sharpe']:.2f}", flush=True)

    # ---------- 4. Bybit ----------
    print(f"\n===== 4. Bybit {BYBIT_START} → end, fixed parameters =====")
    LOADER["daily"] = daily_loader("bybit")
    _cache.clear()
    for coin in ("BTC", "ETH"):
        c = load_candles("bybit", f"{coin}/USDT", TF)
        c = c[c.index >= pd.Timestamp(BYBIT_START, tz="UTC")]
        for name, t in variants.items():
            r = run_backtest(c, "ema_ma_adx", dict(CHAMP[coin], adx_threshold=t, mode=modes[name]),
                             timeframe=TF, train_ratio=bt["train_ratio"], **kw)
            res[("bybit", coin, name)] = r.segments["full"]
            print(f"  {coin} {name:20} {fmt(r.segments['full'])} | {trade_stats(r.simulation.trades)}")
    LOADER["daily"] = daily_loader("binance")
    _cache.clear()

    # ---------- 2–3. walk-forward ----------
    print("\n===== 2–3. Walk-forward of the procedure (1095/182): Sharpe / drawdown, no ADX → ADX at entry =====",
          flush=True)
    coins = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]]
    for coin in coins:
        c = load_candles("binance", f"{coin}/USDT", TF)
        line = []
        for name in ("no ADX", "ADX at entry"):
            base = {"fast": 20, "slow": 150, "ma_period": 200, "adx_threshold": variants[name], "mode": "entry"}
            try:
                wf = run_walkforward(c, "ema_ma_adx", base, None, WF_GRID, timeframe=TF, train_days=1095,
                                     test_days=182, **kw)
                res[("wf", coin, name)] = wf.summary
                line.append(f"{wf.summary['chosen_sharpe']:5.2f} / {wf.summary['chosen_max_dd_pct']:4.0f}%")
            except ValueError:
                res[("wf", coin, name)] = None
                line.append("not enough data")
        print(f"  {coin:5} {line[0]}  →  {line[1]}", flush=True)

    # ---------- criteria ----------
    def wf(coin, name):
        return res[("wf", coin, name)]

    print("\n===== Criteria (set in advance) =====")
    k1 = all(wf(x, "ADX at entry")["chosen_sharpe"] >= wf(x, "no ADX")["chosen_sharpe"] + 0.05
             and wf(x, "ADX at entry")["chosen_max_dd_pct"] >= wf(x, "no ADX")["chosen_max_dd_pct"] - 5
             for x in ("BTC", "ETH"))
    k2 = all(res[("fixed", x, "ADX at entry")]["P1"]["sharpe"] > res[("fixed", x, "no ADX")]["P1"]["sharpe"]
             for x in ("BTC", "ETH"))
    val = [s.split("/")[0] for s in cfg["validation_symbols"]]
    pairs = [(wf(x, "ADX at entry"), wf(x, "no ADX")) for x in val]
    pairs = [(a, b) for a, b in pairs if a and b]
    better = sum(a["chosen_sharpe"] > b["chosen_sharpe"] for a, b in pairs)
    k3 = better >= 2 * len(pairs) / 3
    k4 = all(res[("bybit", x, "ADX at entry")]["sharpe"] >= res[("bybit", x, "no ADX")]["sharpe"] - 0.05
             for x in ("BTC", "ETH"))
    for x in ("BTC", "ETH"):
        a, b = wf(x, "ADX at entry"), wf(x, "no ADX")
        print(f"  {x} walk-forward: Sharpe {b['chosen_sharpe']:.2f} → {a['chosen_sharpe']:.2f}, "
              f"drawdown {b['chosen_max_dd_pct']:.0f}% → {a['chosen_max_dd_pct']:.0f}%")
    print(f"  1. walk-forward better on BTC and ETH (+0.05, drawdown ±5 pp) — {'yes' if k1 else 'no'}")
    print(f"  2. P1 better on BTC and ETH — {'yes' if k2 else 'no'}")
    print(f"  3. validation coins: better on {better} of {len(pairs)} (need ≥ 2/3) — {'yes' if k3 else 'no'}")
    print(f"  4. Bybit no worse (−0.05) on BTC and ETH — {'yes' if k4 else 'no'}")
    print(f"  RESULT: {'ACCEPTED AS A CANDIDATE' if k1 and k2 and k3 and k4 else 'REJECTED'}")


if __name__ == "__main__":
    main()
