"""Four quarters of the lunar cycle and the BTC halving phases. Protocol and conclusions — docs/research/lunar_cycle.md
(section "Experiment 2"). Shared functions — from docs/research/lunar_cycle.py.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/lunar_quarters.py              # variant 1: between the phases
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/lunar_quarters.py --centered   # variant 2: centred on the phase
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from lunar_cycle import N_PLACEBO, REF_NEW_MOON, SEED, load

ROOT = Path(__file__).resolve().parents[2]
SYNODIC = 29.530588853
Q_NAMES = ["Q1 new moon→1st qtr", "Q2 1st qtr→full moon", "Q3 full moon→last qtr", "Q4 last qtr→new moon"]
Q_NAMES_CENTERED = ["Q1 around new moon", "Q2 around 1st qtr", "Q3 around full moon", "Q4 around last qtr"]
# phase shift: 0 — quarters between the main phases; 1/8 — quarters centred on the main phase
PHASE_SHIFT = 0.0
HALVINGS = [pd.Timestamp(d) for d in ("2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20")]
PHASES = {"growth (0–18 mo.)": (0, 18), "bear (18–30 mo.)": (18, 30), "accumulation (30–48 mo.)": (30, 48)}
MIN_PERIOD_DAYS = 100   # shorter — not counted as a separate segment (e.g. the accumulation that began in 2026)


def quarter_stats(r: np.ndarray, x: np.ndarray) -> np.ndarray:
    """x = cycle number with a fractional part (days / period + shift). Returns a 3×4 table:
    mean daily return, share of up days, share of up segment-quarters."""
    q = np.floor(np.mod(x, 1.0) * 4).astype(int)
    seg = np.floor(x * 4).astype(np.int64)
    seg -= seg.min()
    logr = np.log1p(r)
    seg_sum = np.bincount(seg, weights=logr)
    seg_n = np.bincount(seg)
    seg_q = np.mod(np.arange(len(seg_sum)) + int(np.floor(x * 4).min()), 4)
    out = np.zeros((3, 4))
    for k in range(4):
        m = q == k
        out[0, k] = r[m].mean()
        out[1, k] = (r[m] > 0).mean()
        sm = (seg_q == k) & (seg_n > 0)
        out[2, k] = (seg_sum[sm] > 0).mean()
    return out


def spreads(st: np.ndarray) -> np.ndarray:
    return st.max(axis=1) - st.min(axis=1)


def real_x(df: pd.DataFrame) -> np.ndarray:
    return df["days"].to_numpy() / SYNODIC + PHASE_SHIFT


def placebo_spreads(r: np.ndarray, days: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    res = []
    while len(res) < N_PLACEBO:
        p = rng.uniform(20, 40)
        if 28 <= p <= 31:
            continue
        res.append(spreads(quarter_stats(r, days / p + rng.uniform(0, 1))))
    return np.array(res)


def report(name: str, df: pd.DataFrame, rng: np.random.Generator) -> np.ndarray:
    r, days = df["ret"].to_numpy(), df["days"].to_numpy()
    st = quarter_stats(r, real_x(df))
    sp = spreads(st)
    pl = placebo_spreads(r, days, rng)
    pct = (pl < sp).mean(axis=0) * 100
    print(f"\n=== {name}: {df['time'].iloc[0].date()} → {df['time'].iloc[-1].date()}, {len(df)} days ===")
    print(f"  {'quarter':<28}{'return/day':>13}{'up days':>12}{'up segments':>16}")
    for k in range(4):
        print(f"  {Q_NAMES[k]:<28}{st[0, k] * 100:>+12.3f}%{st[1, k] * 100:>11.1f}%{st[2, k] * 100:>15.1f}%")
    print(f"  spread (best − worst): {sp[0] * 100:.3f}% / {sp[1] * 100:.1f} pp / {sp[2] * 100:.1f} pp;"
          f" above fake moons: {pct[0]:.0f}% / {pct[1]:.0f}% / {pct[2]:.0f}%")
    print(f"  best / worst by return: Q{st[0].argmax() + 1} / Q{st[0].argmin() + 1};"
          f" by up days: Q{st[1].argmax() + 1} / Q{st[1].argmin() + 1};"
          f" by segments: Q{st[2].argmax() + 1} / Q{st[2].argmin() + 1}")
    return st


def halving_periods(last: pd.Timestamp) -> list[tuple[str, pd.Timestamp, pd.Timestamp]]:
    out = []
    for i, h in enumerate(HALVINGS):
        nxt = HALVINGS[i + 1] if i + 1 < len(HALVINGS) else last + pd.Timedelta(days=1)
        for ph, (a, b) in PHASES.items():
            s = h + pd.DateOffset(months=a)
            e = min(h + pd.DateOffset(months=b), nxt)
            if s >= nxt or s > last:
                continue
            e = min(e, last + pd.Timedelta(days=1))
            if (e - s).days >= MIN_PERIOD_DAYS:
                out.append((ph, s, e))
    return out


def halving_analysis(btc: pd.DataFrame, rng: np.random.Generator) -> None:
    periods = halving_periods(btc["time"].iloc[-1])
    print("\n\n######## BTC: moon quarters within the halving phases ########")
    for ph in PHASES:
        mask = np.zeros(len(btc), dtype=bool)
        ranks = []
        for name, s, e in periods:
            if name != ph:
                continue
            m = ((btc["time"] >= s) & (btc["time"] < e)).to_numpy()
            mask |= m
            sub = btc[m]
            st = quarter_stats(sub["ret"].to_numpy(), real_x(sub))
            ranks.append((s.date(), e.date(), st))
        sub = btc[mask]
        print(f"\n--- {ph}: {len(ranks)} segments, {mask.sum()} days ---")
        st_all = report(f"BTC, all segments of the phase \"{ph}\"", sub.reset_index(drop=True), rng)
        print("  by individual segment (daily return for Q1..Q4; best / worst by return and by up days):")
        best_r, worst_r, best_u, worst_u = [], [], [], []
        for s, e, st in ranks:
            vals = "  ".join(f"{v * 100:+.2f}%" for v in st[0])
            best_r.append(st[0].argmax()); worst_r.append(st[0].argmin())
            best_u.append(st[1].argmax()); worst_u.append(st[1].argmin())
            print(f"    {s} → {e}: {vals}   return Q{best_r[-1] + 1}/Q{worst_r[-1] + 1},"
                  f" up days Q{best_u[-1] + 1}/Q{worst_u[-1] + 1}")
        for label, arr in [("best by return", best_r), ("worst by return", worst_r),
                           ("best by up days", best_u), ("worst by up days", worst_u)]:
            same = len(set(arr)) == 1
            print(f"    {label}: {'THE SAME in all — Q' + str(arr[0] + 1) if same else 'different: ' + ', '.join('Q' + str(a + 1) for a in arr)}")
        _ = st_all


def main() -> None:
    global PHASE_SHIFT, Q_NAMES
    ap = argparse.ArgumentParser()
    ap.add_argument("--centered", action="store_true", help="quarters centred on the main phase (variant 2)")
    if ap.parse_args().centered:
        PHASE_SHIFT, Q_NAMES = 1 / 8, Q_NAMES_CENTERED
        print("Variant 2: quarters centred on the main phase (±3.7 days)")
    else:
        print("Variant 1: quarters between the main phases")
    rng = np.random.default_rng(SEED)
    spx = load(ROOT / "data/yahoo/1d/SPX-USD.csv", 21)
    btc = load(ROOT / "data/bitstamp/1d/BTC-USD.csv", 24)
    spx = spx[spx["time"] >= "1928-01-01"].reset_index(drop=True)
    report("S&P 500 1928–2000", spx[spx["time"] < "2001-01-01"].reset_index(drop=True), rng)
    report("S&P 500 2001–2026", spx[spx["time"] >= "2001-01-01"].reset_index(drop=True), rng)
    report("BTC 2011–2026", btc, rng)
    halving_analysis(btc, rng)


if __name__ == "__main__":
    main()
