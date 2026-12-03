"""Champion entry only when aggressive buying dominates (daily TBR > 0.5). Exit is as for the champion.
Procedure and criteria — docs/research/taker_share.md (written before the calculation). Data — docs/research/taker_fetch.py.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/taker_share.py
The backtest journal is not written.
"""

import sys
import types
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "research"))

import rel_volume as rv  # noqa: E402
from bot.backtest import run_backtest, segment_metrics  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.strategy import STRATEGIES, ema_cross  # noqa: E402
from bot.walkforward import run_walkforward  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
DAY, BASE_DAYS, THRESH = 6, 20, 0.5
TAKER_DIR = ROOT / "data" / "binance_taker" / "4h"
COIN = {"name": None}
_tbr = {}


def tbr(candles: pd.DataFrame) -> pd.Series:
    """Aggressive-buy share over the last day (6 candles, including the current one)."""
    key = (COIN["name"], rv.fingerprint(candles))
    if key not in _tbr:
        df = pd.read_csv(TAKER_DIR / f"{COIN['name']}-USDT.csv")
        df.index = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df = df.reindex(candles.index)
        share = df["taker_buy"].rolling(DAY).sum() / df["volume"].rolling(DAY).sum().where(lambda v: v > 0)
        _tbr[key] = share
    return _tbr[key]


def signals(candles: pd.DataFrame, *, fast: int, slow: int, ma_period: int, taker: str = "") -> pd.Series:
    """taker='' — exactly the champion; 'half' — entry when TBR > 0.5; 'rel' — TBR above its own 20-day average (reference)."""
    base = ema_cross.signals(candles, fast=fast, slow=slow) * rv.ma_mask(candles, ma_period)
    if not taker:
        return base
    share = tbr(candles)
    if taker == "half":
        strong = share > THRESH
    else:
        strong = share > share.shift(DAY).rolling(BASE_DAYS * DAY).mean()
    strong = strong.fillna(False).astype(int)
    run = (base == 0).cumsum()
    entered = (base * strong).groupby(run).cummax()
    return (entered * base).astype(int)


STRATEGIES["ema_ma_taker"] = types.SimpleNamespace(
    signals=signals, label=lambda p: f"{p['fast']}/{p['slow']} MA{p['ma_period']} taker={p.get('taker', '')}")


def fmt(m) -> str:
    return f"{m['sharpe']:5.2f} / {m['max_dd_pct']:4.0f}% / {m['return_pct']:+7.0f}%"


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"])
    rv.LOADER["daily"] = lambda s: load_candles("binance", s, "1d")
    variants = {"no filter": "", "TBR > 0.5": "half", "TBR above usual (reference)": "rel"}
    res = {}

    # cross-check with the champion
    by_id = {s.get("id", s["name"]): s for s in cfg["strategies"]}
    COIN["name"] = "BTC"
    c = load_candles("binance", "BTC/USDT", TF)
    ref = run_backtest(c, "ema_cross", by_id["champion_btc_4h"]["params"], timeframe=TF, filter=by_id["champion_btc_4h"]["filter"],
                       load_daily=rv.LOADER["daily"], train_ratio=bt["train_ratio"], **kw)
    mine = run_backtest(c, "ema_ma_taker", rv.CHAMP["BTC"], timeframe=TF, train_ratio=bt["train_ratio"], **kw)
    same = np.allclose(ref.simulation.equity.to_numpy(), mine.simulation.equity.to_numpy())
    print(f"Cross-check with the BTC champion: {'yes' if same else 'NO'}", flush=True)
    if not same:
        raise SystemExit("The base does not match — not calculating further")
    share = tbr(c)
    print(f"Daily TBR, BTC: median {share.median():.3f}, 10–90% {share.quantile(0.1):.3f}–{share.quantile(0.9):.3f}; "
          f"share of candles with TBR > 0.5: {(share > 0.5).mean() * 100:.0f}%")

    print("\n===== 1. Fixed champion parameters, Binance 4h: Sharpe / drawdown / return =====")
    for coin in ("BTC", "ETH"):
        COIN["name"] = coin
        c = load_candles("binance", f"{coin}/USDT", TF)
        s = int(c.index.searchsorted(pd.Timestamp(rv.P1[0], tz="UTC")))
        e = int(c.index.searchsorted(pd.Timestamp(rv.P1[1], tz="UTC")))
        for name, t in variants.items():
            r = run_backtest(c, "ema_ma_taker", dict(rv.CHAMP[coin], taker=t), timeframe=TF, train_ratio=bt["train_ratio"], **kw)
            p1 = segment_metrics(r.simulation, s, e, TF)
            res[("fixed", coin, name)] = {"full": r.segments["full"], "P1": p1}
            print(f"  {coin} {name:28} full {fmt(r.segments['full'])} | P1 {fmt(p1)} | test {fmt(r.segments['test'])}")
            print(f"      {'':28} trades: {rv.trade_stats(r.simulation.trades)}", flush=True)

    print("\n===== 2–3. Walk-forward (1095/182): Sharpe / drawdown, no filter → TBR > 0.5 =====", flush=True)
    coins = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]]
    for coin in coins:
        if not (TAKER_DIR / f"{coin}-USDT.csv").exists():
            print(f"  {coin:5} no data")
            continue
        COIN["name"] = coin
        c = load_candles("binance", f"{coin}/USDT", TF)
        line = []
        for name in ("no filter", "TBR > 0.5"):
            base = {"fast": 20, "slow": 150, "ma_period": 200, "taker": variants[name]}
            try:
                wf = run_walkforward(c, "ema_ma_taker", base, None, rv.WF_GRID, timeframe=TF, train_days=1095, test_days=182, **kw)
                res[("wf", coin, name)] = wf.summary
                line.append(f"{wf.summary['chosen_sharpe']:5.2f} / {wf.summary['chosen_max_dd_pct']:4.0f}%")
            except ValueError:
                res[("wf", coin, name)] = None
                line.append("too little data")
        print(f"  {coin:5} {line[0]}  →  {line[1]}", flush=True)

    def wf(coin, name):
        return res.get(("wf", coin, name))

    print("\n===== Criteria (set in advance) =====")
    A, B = "no filter", "TBR > 0.5"
    k1 = all(wf(x, B)["chosen_sharpe"] >= wf(x, A)["chosen_sharpe"] + 0.05
             and wf(x, B)["chosen_max_dd_pct"] >= wf(x, A)["chosen_max_dd_pct"] - 5 for x in ("BTC", "ETH"))
    k2 = all(res[("fixed", x, B)]["P1"]["sharpe"] > res[("fixed", x, A)]["P1"]["sharpe"] for x in ("BTC", "ETH"))
    pairs = [(wf(x, B), wf(x, A)) for x in [s.split("/")[0] for s in cfg["validation_symbols"]]]
    pairs = [(a, b) for a, b in pairs if a and b]
    better = sum(a["chosen_sharpe"] > b["chosen_sharpe"] for a, b in pairs)
    k3 = better >= 2 * len(pairs) / 3
    for x in ("BTC", "ETH"):
        print(f"  {x} walk-forward: Sharpe {wf(x, A)['chosen_sharpe']:.2f} → {wf(x, B)['chosen_sharpe']:.2f}, "
              f"drawdown {wf(x, A)['chosen_max_dd_pct']:.0f}% → {wf(x, B)['chosen_max_dd_pct']:.0f}%")
    print(f"  1. walk-forward better on BTC and ETH (+0.05, drawdown ±5 pp) — {'yes' if k1 else 'no'}")
    print(f"  2. P1 better on BTC and ETH — {'yes' if k2 else 'no'}")
    print(f"  3. validation coins: better on {better} of {len(pairs)} (need ≥ 2/3) — {'yes' if k3 else 'no'}")
    print(f"  RESULT: {'ACCEPTED AS A CANDIDATE' if k1 and k2 and k3 else 'REJECTED'}")


if __name__ == "__main__":
    main()
