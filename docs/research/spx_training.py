"""Fitting on the S&P 500 (1928–2026) and one test on crypto. Procedure — docs/research/spx_training.md.

Stages (run from the project root):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/spx_training.py train   # S&P only, writes the choice to JSON
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/spx_training.py test    # one run on crypto using the JSON
Data needed: docs/research/long_history_fetch.py, python -m bot download and download --validation.
The backtest journal is not written.
"""

import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.data import load_candles  # noqa: E402

warnings.filterwarnings("ignore")
SELECTION = Path(__file__).with_name("spx_training_selection.json")
GRIDS = {
    "A": {"strategy": "ema_cross", "p1": [5, 10, 15, 20, 30, 40, 50, 60],
          "p2": [50, 75, 100, 125, 150, 200, 250, 300], "ma": [None, 50, 100, 150, 200, 250, 300],
          "valid": lambda p1, p2: p1 < p2, "names": ("fast", "slow")},
    "B": {"strategy": "donchian_breakout", "p1": [20, 40, 55, 100, 150, 200],
          "p2": [10, 20, 30, 50, 100], "ma": [None, 100, 200],
          "valid": lambda p1, p2: p2 < p1, "names": ("entry_period", "exit_period")},
}
CHAMPION = {"BTC/USDT": ("A", 20, 150, 150), "ETH/USDT": ("A", 10, 150, 200)}
CHAMPION_DEFAULT = ("A", 20, 150, 150)  # for validation coins — BTC parameters


def combos(rule):
    g = GRIDS[rule]
    for i1, p1 in enumerate(g["p1"]):
        for i2, p2 in enumerate(g["p2"]):
            if not g["valid"](p1, p2):
                continue
            for im, ma in enumerate(g["ma"]):
                yield (i1, i2, im), p1, p2, ma


def label(rule, p1, p2, ma):
    return f"{rule}: {p1}/{p2}" + (f"+MA{ma}" if ma else " no filter")


def simulate(candles, rule, p1, p2, ma, ref, timeframe, kw):
    g = GRIDS[rule]
    params = {g["names"][0]: p1, g["names"][1]: p2}
    flt = None if ma is None else {"name": "ma_regime", "params": {"period": ma, "reference_symbol": ref}}
    src = "binance" if ref.endswith("USDT") else "yahoo"
    return run_backtest(candles, g["strategy"], params, timeframe=timeframe, filter=flt,
                        load_daily=lambda s: load_candles(src, s, "1d"), **kw)


def td_metrics(equity: pd.Series) -> dict:
    """Metrics by real trading days (for the S&P)."""
    eq = equity.dropna()
    r = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    ppy = len(r) / years
    curve = eq.to_numpy()
    return {"sharpe": float(r.mean() / r.std() * np.sqrt(ppy)) if r.std() > 0 else 0.0,
            "cagr": float(((eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1) * 100),
            "dd": float((curve / np.maximum.accumulate(curve) - 1).min() * 100)}


def smooth(scores: dict, rule: str) -> dict:
    """Plateau smoothing: the mean Sharpe of a variant and its neighbours (±1 step; the "no filter" case is its own group)."""
    out = {}
    for (i1, i2, im), value in scores.items():
        vals = []
        for d1 in (-1, 0, 1):
            for d2 in (-1, 0, 1):
                for dm in ((0,) if im == 0 else (-1, 0, 1)):
                    j = (i1 + d1, i2 + d2, im + dm)
                    if j[2] == 0 and im != 0:
                        continue  # "no filter" is not a neighbour of variants with a filter
                    if j in scores:
                        vals.append(scores[j])
        out[(i1, i2, im)] = float(np.mean(vals))
    return out


def stage_train() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
              train_ratio=bt["train_ratio"])
    spx = load_candles("yahoo", "SPX/USD", "1d", "1928-01-01", None)
    bh = spx["close"] / spx["close"].iloc[0] * 1000
    print(f"S&P 500 1d: {spx.index[0]:%Y-%m-%d} → {spx.index[-1]:%Y-%m-%d}, {len(spx)} days")
    for part, (a, b) in {"1928–2026": (None, None), "1928–1979": (None, "1979"), "1980–2026": ("1980", None)}.items():
        m = td_metrics(bh.loc[a:b])
        print(f"  buy & hold {part}: Sharpe {m['sharpe']:.2f}, annualized {m['cagr']:+.1f}%, drawdown {m['dd']:.0f}%")

    selection = {"created": f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC",
                 "data": f"SPX/USD 1d {spx.index[0]:%Y-%m-%d} → {spx.index[-1]:%Y-%m-%d}", "rules": {}}
    for rule in GRIDS:
        info = {}
        full, early, late = {}, {}, {}
        for idx, p1, p2, ma in combos(rule):
            sim = simulate(spx, rule, p1, p2, ma, "SPX/USD", "1d", kw).simulation
            mf = td_metrics(sim.equity)
            full[idx], early[idx] = mf["sharpe"], td_metrics(sim.equity.loc[:"1979"])["sharpe"]
            late[idx] = td_metrics(sim.equity.loc["1980":])["sharpe"]
            info[idx] = {"p1": p1, "p2": p2, "ma": ma, **mf,
                         "in_pos": float(sim.in_position.mean() * 100), "trades": len(sim.trades)}
        sm = smooth(full, rule)
        ranked = sorted(sm, key=sm.get, reverse=True)
        sh = np.array(list(full.values()))
        print(f"\n=== Rule {rule} ({GRIDS[rule]['strategy']}): {len(full)} variants; Sharpe 1928–2026 "
              f"median {np.median(sh):.2f} [{sh.min():.2f} … {sh.max():.2f}], better than B&H: "
              f"{(sh > td_metrics(bh)['sharpe']).sum()} ===")
        print("  top 5 by smoothed Sharpe (plateau):")
        for idx in ranked[:5]:
            v = info[idx]
            print(f"    {label(rule, v['p1'], v['p2'], v['ma']):26} smoothed {sm[idx]:.3f}  Sharpe {v['sharpe']:.2f}  "
                  f"annualized {v['cagr']:+.1f}%  drawdown {v['dd']:.0f}%  in position {v['in_pos']:.0f}%  trades {v['trades']}")
        raw_best = max(full, key=full.get)
        print(f"  highest peak: {label(rule, info[raw_best]['p1'], info[raw_best]['p2'], info[raw_best]['ma'])} "
              f"Sharpe {full[raw_best]:.2f}")
        # diagnostics inside the S&P: plateau fit on 1928–1979 -> rank on 1980–2026
        sm_early = smooth(early, rule)
        pick = max(sm_early, key=sm_early.get)
        late_rank = int(sum(1 for v in late.values() if v > late[pick])) + 1
        v = info[pick]
        print(f"  diagnostics: plateau on 1928–1979 → {label(rule, v['p1'], v['p2'], v['ma'])}; on 1980–2026 "
              f"Sharpe {late[pick]:.2f}, rank {late_rank} of {len(late)} (median {np.median(list(late.values())):.2f})")
        best = ranked[0]
        selection["rules"][rule] = {"strategy": GRIDS[rule]["strategy"], "p1": info[best]["p1"],
                                    "p2": info[best]["p2"], "ma": info[best]["ma"],
                                    "smoothed_sharpe": round(sm[best], 4), "sharpe": round(full[best], 4),
                                    "dd": round(info[best]["dd"], 2), "cagr": round(info[best]["cagr"], 2)}
    main_rule = max(selection["rules"], key=lambda r: selection["rules"][r]["smoothed_sharpe"])
    selection["main"] = main_rule
    SELECTION.write_text(json.dumps(selection, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nChoice written to {SELECTION}: main rule {main_rule}")
    for rule, s in selection["rules"].items():
        print(f"  {label(rule, s['p1'], s['p2'], s['ma'])}: smoothed {s['smoothed_sharpe']}, Sharpe {s['sharpe']}")


def stage_test() -> None:
    sel = json.loads(SELECTION.read_text(encoding="utf-8"))
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=1000, fee_rate=bt["fee_rate"], slippage_rate=bt["slippage_rate"],
              train_ratio=bt["train_ratio"])
    print(f"Choice from the S&P ({sel['created']}), main rule {sel['main']}:")
    for rule, s in sel["rules"].items():
        print(f"  {label(rule, s['p1'], s['p2'], s['ma'])}")

    def seg(candles, rule, p1, p2, ma):
        return simulate(candles, rule, p1, p2, ma, "BTC/USDT", "4h", kw).segments

    verdict = {}
    for coin in ("BTC/USDT", "ETH/USDT"):
        c = load_candles("binance", coin, "4h")
        champ = seg(c, *CHAMPION[coin])
        print(f"\n===== {coin} 4h: B&H Sharpe full {champ['full']['bh_sharpe']:.2f} (drawdown "
              f"{champ['full']['bh_max_dd_pct']:.0f}%), test {champ['test']['bh_sharpe']:.2f} =====")
        print(f"  champion {label(*CHAMPION[coin]):24} full {champ['full']['sharpe']:.2f} (drawdown "
              f"{champ['full']['max_dd_pct']:.0f}%), test {champ['test']['sharpe']:.2f}")
        for rule, s in sel["rules"].items():
            grid = [seg(c, rule, p1, p2, ma) for _, p1, p2, ma in combos(rule)]
            gf = np.array([g["full"]["sharpe"] for g in grid])
            gt = np.array([g["test"]["sharpe"] for g in grid])
            r = seg(c, rule, s["p1"], s["p2"], s["ma"])
            print(f"  from S&P {label(rule, s['p1'], s['p2'], s['ma']):22} full {r['full']['sharpe']:.2f} "
                  f"(drawdown {r['full']['max_dd_pct']:.0f}%, rank {int((gf > r['full']['sharpe']).sum()) + 1}/{len(gf)}), "
                  f"test {r['test']['sharpe']:.2f} (rank {int((gt > r['test']['sharpe']).sum()) + 1}/{len(gt)}); "
                  f"grid median: full {np.median(gf):.2f}, test {np.median(gt):.2f}; trades {r['full']['n_trades']}")
            verdict[(coin, rule)] = {
                "test": r["test"]["sharpe"], "bh_test": r["test"]["bh_sharpe"], "median_test": float(np.median(gt)),
                "champ_test": champ["test"]["sharpe"], "dd": r["full"]["max_dd_pct"],
                "champ_dd": champ["full"]["max_dd_pct"]}

    print("\n===== 14 validation coins, 4h, test part: strategy Sharpe > B&H =====")
    counts = {rule: 0 for rule in sel["rules"]}
    counts["champion"] = 0
    for coin in cfg["validation_symbols"]:
        c = load_candles("binance", coin, "4h")
        cells = []
        for rule, s in sel["rules"].items():
            r = seg(c, rule, s["p1"], s["p2"], s["ma"])
            win = r["test"]["sharpe"] > r["test"]["bh_sharpe"]
            counts[rule] += int(win)
            cells.append(f"{rule} {r['test']['sharpe']:+.2f}{'✓' if win else ' '}")
        ch = seg(c, *CHAMPION_DEFAULT)
        win = ch["test"]["sharpe"] > ch["test"]["bh_sharpe"]
        counts["champion"] += int(win)
        print(f"  {coin.split('/')[0]:5} B&H {ch['test']['bh_sharpe']:+.2f} | " + " | ".join(cells)
              + f" | champion {ch['test']['sharpe']:+.2f}{'✓' if win else ' '}")
    print("  total (of 14): " + ", ".join(f"{k}: {v}" for k, v in counts.items()))

    print("\n===== Criteria (set in advance) =====")
    for rule in sel["rules"]:
        v = [verdict[(c, rule)] for c in ("BTC/USDT", "ETH/USDT")]
        c1 = all(x["test"] > x["bh_test"] and x["test"] >= x["median_test"] for x in v) and counts[rule] >= 9
        c2 = all(x["test"] > x["champ_test"] and x["dd"] >= x["champ_dd"] - 5 for x in v)
        print(f"  rule {rule}{' (main)' if rule == sel['main'] else ''}: 1) the transfer works — "
              f"{'YES' if c1 else 'no'}; 2) better than the champion — {'YES' if c2 else 'no'}")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else ""
    if stage == "train":
        stage_train()
    elif stage == "test":
        stage_test()
    else:
        print("Specify a stage: train or test")
        sys.exit(1)
