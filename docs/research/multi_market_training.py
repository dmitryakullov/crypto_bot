"""Fitting on 6 stock indices at once and one test on crypto. Procedure — multi_market_training.md.

Stages (run from the project root):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/multi_market_training.py train
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/multi_market_training.py test
Data needed: docs/research/long_history_fetch.py, python -m bot download and download --validation.
The backtest journal is not written.
"""

import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from bot.backtest import segment_metrics  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402
from spx_training import combos, label, simulate, smooth, td_metrics  # noqa: E402

warnings.filterwarnings("ignore")
SELECTION = HERE / "multi_market_selection.json"
RULE = "A"
INDICES = {"S&P 500": "SPX/USD", "Nasdaq": "NASDAQ/USD", "Nikkei": "NIKKEI/JPY",
           "DAX": "DAX/EUR", "FTSE": "FTSE/GBP", "Hang Seng": "HSI/HKD"}
GROUP_I = ["S&P 500", "Nikkei", "FTSE"]
GROUP_II = ["Nasdaq", "DAX", "Hang Seng"]
CHAMPION = {"BTC/USDT": (20, 150, 150), "ETH/USDT": (10, 150, 200)}
CHAMPION_DEFAULT = (20, 150, 150)
SPX_ONLY = (60, 200, 200)  # the choice from spx_training.md
P1 = ("2017-08-17", "2023-11-28")  # [start, end) of the main segment


def kwargs(cfg):
    bt = cfg["backtest"]
    return dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
                train_ratio=bt["train_ratio"])


def stage_train() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    kw = kwargs(cfg)
    sharpe = {}   # index -> {idx: Sharpe}
    info = {}
    for name, sym in INDICES.items():
        c = load_candles("yahoo", sym, "1d")
        bh = td_metrics(c["close"] / c["close"].iloc[0] * 1000)
        sharpe[name] = {}
        for idx, p1, p2, ma in combos(RULE):
            sim = simulate(c, RULE, p1, p2, ma, sym, "1d", kw).simulation
            m = td_metrics(sim.equity)
            sharpe[name][idx] = m["sharpe"]
            info.setdefault(idx, {"p1": p1, "p2": p2, "ma": ma, "by_index": {}})["by_index"][name] = m
        vals = np.array(list(sharpe[name].values()))
        print(f"{name:10} {c.index[0]:%Y}–{c.index[-1]:%Y}: B&H Sharpe {bh['sharpe']:.2f} (drawdown {bh['dd']:.0f}%); "
              f"434 variants: median {np.median(vals):.2f}, better than B&H {int((vals > bh['sharpe']).sum())}")
        info.setdefault("_bh", {})[name] = bh

    def mean_over(names):
        return {idx: float(np.mean([sharpe[n][idx] for n in names])) for idx in sharpe[names[0]]}

    mean_all = mean_over(list(INDICES))
    sm = smooth(mean_all, RULE)
    ranked = sorted(sm, key=sm.get, reverse=True)
    print("\nTop 5 by smoothed mean Sharpe over the 6 indices:")
    for idx in ranked[:5]:
        v = info[idx]
        per = ", ".join(f"{n} {v['by_index'][n]['sharpe']:.2f}" for n in INDICES)
        print(f"  {label(RULE, v['p1'], v['p2'], v['ma']):22} smoothed {sm[idx]:.3f}  mean {mean_all[idx]:.3f} | {per}")
    best = ranked[0]
    v = info[best]
    print(f"\nChosen: {label(RULE, v['p1'], v['p2'], v['ma'])}")
    for n in INDICES:
        m, bh = v["by_index"][n], info["_bh"][n]
        print(f"  {n:10} Sharpe {m['sharpe']:.2f} (B&H {bh['sharpe']:.2f}), per year {m['cagr']:+.1f}% "
              f"(B&H {bh['cagr']:+.1f}%), drawdown {m['dd']:.0f}% (B&H {bh['dd']:.0f}%)")

    print("\nCheck within stocks (diagnostic):")
    for a, b, an, bn in ((GROUP_I, GROUP_II, "I", "II"), (GROUP_II, GROUP_I, "II", "I")):
        sa, mb = smooth(mean_over(a), RULE), mean_over(b)
        pick = max(sa, key=sa.get)
        rank = int(sum(1 for x in mb.values() if x > mb[pick])) + 1
        w = info[pick]
        print(f"  fit on group {an} ({', '.join(a)}) → {label(RULE, w['p1'], w['p2'], w['ma'])}; "
              f"on group {bn}: mean Sharpe {mb[pick]:.2f}, rank {rank} of {len(mb)} "
              f"(median {np.median(list(mb.values())):.2f})")

    selection = {"created": f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "rule": RULE,
                 "p1": v["p1"], "p2": v["p2"], "ma": v["ma"], "smoothed_mean_sharpe": round(sm[best], 4),
                 "mean_sharpe": round(mean_all[best], 4),
                 "by_index": {n: {k: round(x, 3) for k, x in v["by_index"][n].items()} for n in INDICES}}
    SELECTION.write_text(json.dumps(selection, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nChoice written to {SELECTION}")


def stage_test() -> None:
    sel = json.loads(SELECTION.read_text(encoding="utf-8"))
    cfg = load_config(ROOT / "configs" / "default.json")
    kw = kwargs(cfg)
    pick = (sel["p1"], sel["p2"], sel["ma"])
    print(f"Choice from the 6 indices ({sel['created']}): {label(RULE, *pick)}")

    def parts(sim, index):
        """Metrics on P1, the test part (as in the backtest) and the whole period."""
        n = len(index)
        s = int(index.searchsorted(__import__('pandas').Timestamp(P1[0], tz="UTC")))
        e = int(index.searchsorted(__import__('pandas').Timestamp(P1[1], tz="UTC")))
        split = int(n * cfg["backtest"]["train_ratio"])
        out = {"full": segment_metrics(sim, 0, n, "4h"), "test": segment_metrics(sim, split, n, "4h")}
        out["P1"] = segment_metrics(sim, s, e, "4h") if e - s > 2 else None
        return out

    def run(c, params):
        return simulate(c, RULE, *params, "BTC/USDT", "4h", kw).simulation

    verdict = {}
    for coin in ("BTC/USDT", "ETH/USDT"):
        c = load_candles("binance", coin, "4h")
        res = {name: parts(run(c, p), c.index) for name, p in
               (("6 indices", pick), ("champion", CHAMPION[coin]), ("S&P only", SPX_ONLY))}
        grid = [parts(run(c, (p1, p2, ma)), c.index) for _, p1, p2, ma in combos(RULE)]
        print(f"\n===== {coin} 4h =====")
        for part, title in (("P1", "P1 2017-08 → 2023-11 (main)"), ("test", "test part (from 2024-02)"),
                            ("full", "whole period")):
            med = float(np.median([g[part]["sharpe"] for g in grid]))
            b = res["champion"][part]
            print(f"  {title}: B&H Sharpe {b['bh_sharpe']:.2f} (drawdown {b['bh_max_dd_pct']:.0f}%); grid median {med:.2f}")
            for name, r in res.items():
                m = r[part]
                rank = int(sum(1 for g in grid if g[part]["sharpe"] > m["sharpe"])) + 1
                print(f"    {name:14} Sharpe {m['sharpe']:.2f}, return {m['return_pct']:+.0f}%, "
                      f"drawdown {m['max_dd_pct']:.0f}%, rank {rank}/{len(grid)}")
            if part == "P1":
                verdict[coin] = {"s": res["6 indices"]["P1"], "c": res["champion"]["P1"], "med": med}

    print("\n===== 14 validation coins, P1: Sharpe > B&H =====")
    wins = {"6 indices": 0, "champion": 0, "S&P only": 0}
    total = 0
    for coin in cfg["validation_symbols"]:
        c = load_candles("binance", coin, "4h")
        rows = {name: parts(run(c, p), c.index)["P1"] for name, p in
                (("6 indices", pick), ("champion", CHAMPION_DEFAULT), ("S&P only", SPX_ONLY))}
        if rows["champion"] is None:
            print(f"  {coin.split('/')[0]:5} no data on P1")
            continue
        total += 1
        cells = []
        for name, m in rows.items():
            w = m["sharpe"] > m["bh_sharpe"]
            wins[name] += int(w)
            cells.append(f"{name} {m['sharpe']:+.2f}{'✓' if w else ' '}")
        print(f"  {coin.split('/')[0]:5} B&H {rows['champion']['bh_sharpe']:+.2f} | " + " | ".join(cells))
    print(f"  total (of {total}): " + ", ".join(f"{k}: {v}" for k, v in wins.items()))

    v = verdict
    c1 = (all(v[c]["s"]["sharpe"] > v[c]["s"]["bh_sharpe"] and v[c]["s"]["sharpe"] >= v[c]["med"] for c in v)
          and wins["6 indices"] >= 2 * total / 3)
    c2 = all(v[c]["s"]["sharpe"] >= v[c]["c"]["sharpe"] for c in v)
    c3 = all(v[c]["s"]["sharpe"] > v[c]["c"]["sharpe"]
             and v[c]["s"]["max_dd_pct"] >= v[c]["c"]["max_dd_pct"] - 5 for c in v)
    print("\n===== Criteria (set in advance), P1 segment =====")
    print(f"  1) the transfer works — {'YES' if c1 else 'no'}")
    print(f"  2) no worse than the champion on the honest segment — {'YES' if c2 else 'no'}")
    print(f"  3) better than the champion — {'YES' if c3 else 'no'}")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else ""
    if stage == "train":
        stage_train()
    elif stage == "test":
        stage_test()
    else:
        print("Specify the stage: train or test")
        sys.exit(1)
