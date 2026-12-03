"""All together: moon quarter × eclipse window × halving phase (24 cells) on BTC.
Cells are chosen on 2012-11-28 → 2020-12-31, tested on 2021-01-01 → 2026-11.
Protocol and conclusions — docs/research/astro_combo.md.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/astro_combo.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

from eclipses import ECLIPSES
from lunar_cycle import REF_NEW_MOON, SYNODIC, load, strategy

ROOT = Path(__file__).resolve().parents[2]
HALVINGS = [pd.Timestamp(d) for d in ("2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20")]
TRAIN_END = pd.Timestamp("2021-01-01")
FEE = 0.001 + 0.0005
PERIODS = 365
N_PLACEBO = 500
SEED = 11
PHASE_NAMES = ["growth", "bear", "accumul."]
Q_NAMES = ["Q1", "Q2", "Q3", "Q4"]


def halving_phase(days: pd.DatetimeIndex) -> np.ndarray:
    out = np.full(len(days), -1)
    for h in HALVINGS:
        b18, b30 = h + pd.DateOffset(months=18), h + pd.DateOffset(months=30)
        m = days >= h
        out[m & (days < b18)] = 0
        out[m & (days >= b18) & (days < b30)] = 1
        out[m & (days >= b30)] = 2
    return out


def eclipse_window(days: pd.DatetimeIndex, eclipse_days: pd.DatetimeIndex) -> np.ndarray:
    d = days.values.astype("datetime64[D]").astype(np.int64)
    e = np.sort(eclipse_days.values.astype("datetime64[D]").astype(np.int64))
    j = np.searchsorted(e, d, side="right") - 1          # the last eclipse no later than the day
    lag = np.where(j >= 0, d - e[np.clip(j, 0, None)], 999)
    return (lag <= 6).astype(int)


def quarters(day_float: np.ndarray, period: float, offset: float) -> np.ndarray:
    return np.floor(np.mod(day_float / period + offset, 1.0) * 4).astype(int)


def run_rule(r: np.ndarray, cell: np.ndarray, train: np.ndarray) -> dict:
    means = np.array([r[train & (cell == c)].mean() if (train & (cell == c)).any() else -np.inf for c in range(24)])
    good = np.argsort(means)[-12:]
    pos = np.isin(cell, good)
    test = ~train
    tr = strategy(r[train], pos[train], FEE, PERIODS)
    te = strategy(r[test], pos[test], FEE, PERIODS)
    te0 = strategy(r[test], pos[test], 0.0, PERIODS)
    test_means = np.array([r[test & (cell == c)].mean() if (test & (cell == c)).any() else np.nan for c in range(24)])
    ok = np.isfinite(means) & np.isfinite(test_means)
    rho = pd.Series(means[ok]).rank().corr(pd.Series(test_means[ok]).rank())
    return {"train": tr, "test": te, "test_nofee": te0, "rho": rho, "good": good, "means": means,
            "test_means": test_means}


def main() -> None:
    rng = np.random.default_rng(SEED)
    btc = load(ROOT / "data/bitstamp/1d/BTC-USD.csv", 24)
    btc["day"] = (btc["time"] - pd.Timedelta(days=1)).dt.normalize()   # the candle's date
    btc = btc[btc["day"] >= HALVINGS[0]].reset_index(drop=True)
    days = pd.DatetimeIndex(btc["day"])
    r = btc["ret"].to_numpy()
    train = (days < TRAIN_END)
    hp = halving_phase(days)
    ecl_days = pd.DatetimeIndex(pd.to_datetime([e[0] for e in ECLIPSES])).normalize()
    ew = eclipse_window(days, ecl_days)
    q = quarters(btc["days"].to_numpy(), SYNODIC, 0.0)
    cell = hp * 8 + ew * 4 + q
    print(f"BTC {days[0].date()} → {days[-1].date()}: training {train.sum()} d., test {(~train).sum()} d.")

    res = run_rule(r, cell, train)
    print("\nCells (mean daily return, %): training → test; * — the cell is chosen as \"hold\"")
    for c in range(24):
        name = f"{PHASE_NAMES[c // 8]:<11}{'eclipse' if (c // 4) % 2 else 'no eclipse':<10}{Q_NAMES[c % 4]}"
        n_tr = int((train & (cell == c)).sum()); n_te = int((~train & (cell == c)).sum())
        mark = "*" if c in res["good"] else " "
        print(f"  {mark} {name}  {res['means'][c] * 100:+6.2f} ({n_tr:>3} d.) → {res['test_means'][c] * 100:+6.2f} ({n_te:>3} d.)")
    print(f"  rank correlation of cells training↔test: {res['rho']:+.2f}")

    # halving only
    ph_means = [r[train & (hp == k)].mean() for k in range(3)]
    pos_h = np.isin(hp, [k for k in range(3) if ph_means[k] > 0])
    h_tr = strategy(r[train], pos_h[train], FEE, PERIODS)
    h_te = strategy(r[~train], pos_h[~train], FEE, PERIODS)
    bh_tr = strategy(r[train], np.ones(train.sum(), bool), 0.0, PERIODS)
    bh_te = strategy(r[~train], np.ones((~train).sum(), bool), 0.0, PERIODS)
    print(f"\nHalving phases in training (daily return): " +
          ", ".join(f"{PHASE_NAMES[k]} {ph_means[k] * 100:+.2f}%" for k in range(3)))

    # fake moons and eclipses (the halving is real)
    pl_tr, pl_te, pl_rho = [], [], []
    while len(pl_te) < N_PLACEBO:
        p = rng.uniform(20, 40)
        if 28 <= p <= 31:
            continue
        fq = quarters(btc["days"].to_numpy(), p, rng.uniform(0, 1))
        fe = eclipse_window(days, ecl_days + pd.Timedelta(days=int(rng.integers(20, 151))))
        pr = run_rule(r, hp * 8 + fe * 4 + fq, train)
        pl_tr.append(pr["train"]["sharpe"]); pl_te.append(pr["test"]["sharpe"]); pl_rho.append(pr["rho"])
    pl_tr, pl_te, pl_rho = map(np.array, (pl_tr, pl_te, pl_rho))

    def line(name, s):
        return f"  {name:<36} year {s['cagr']:+7.1f}%, Sharpe {s['sharpe']:5.2f}, drawdown {s['dd']:5.0f}%, trades/year {s['trades_per_year']:4.0f}"

    print("\n--- TRAINING 2012-11 → 2020 (cells chosen on the same data) ---")
    print(line("buy & hold", bh_tr))
    print(line("halving only", h_tr))
    print(line("all together (moon+eclipses+halving)", res["train"]))
    print(f"  fake moons: Sharpe median {np.median(pl_tr):.2f}, 5–95%: {np.percentile(pl_tr, 5):.2f}…{np.percentile(pl_tr, 95):.2f}")
    print("\n--- TEST 2021 → 2026-11 (new data) ---")
    print(line("buy & hold", bh_te))
    print(line("halving only", h_te))
    print(line("all together (moon+eclipses+halving)", res["test"]))
    print(line("all together, no fees", res["test_nofee"]))
    print(f"  fake moons: Sharpe median {np.median(pl_te):.2f}, 5–95%: {np.percentile(pl_te, 5):.2f}…{np.percentile(pl_te, 95):.2f};"
          f" the real moon is above {(pl_te < res['test']['sharpe']).mean() * 100:.0f}% of the fake ones")
    print(f"  rank correlation of cells for fake moons: median {np.median(pl_rho):+.2f};"
          f" the real one ({res['rho']:+.2f}) is above {(pl_rho < res['rho']).mean() * 100:.0f}%")


if __name__ == "__main__":
    main()
