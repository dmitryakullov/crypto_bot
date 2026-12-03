"""Lunar cycle and the returns of BTC and the S&P 500. Protocol and conclusions — docs/research/lunar_cycle.md.

Hypothesis (Dichev and Janes, 2003): the return in the half of the cycle around the new moon is higher
than in the half around the full moon. Independent tests: S&P 500 2001–2026 and BTC 2011–2026.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/lunar_cycle.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SYNODIC = 29.530588853                         # mean length of the lunar month, days
REF_NEW_MOON = pd.Timestamp("2000-01-06 18:14")  # new moon, UTC
N_PLACEBO = 2000
SEED = 42
FEES = {"BTC": 0.001 + 0.0005, "S&P 500": 0.0005}   # share per trade

# formula check: solar eclipses happen only at the new moon, lunar ones only at the full moon (UTC)
SOLAR_ECLIPSES = ["1919-05-29 13:08", "1999-08-11 11:03", "2012-11-13 22:12", "2016-03-09 01:57",
                  "2017-08-21 18:26", "2019-07-02 19:23", "2020-12-14 16:13", "2024-04-08 18:17",
                  "2026-02-17 12:12", "2026-08-12 17:46"]
LUNAR_ECLIPSES = ["2015-09-28 02:47", "2018-01-31 13:29", "2022-11-08 10:59", "2025-03-14 06:58",
                  "2026-03-03 11:33"]


def moon_phase(times: pd.DatetimeIndex | pd.Series) -> np.ndarray:
    """Phase 0..1: 0 — new moon, 0.5 — full moon (by the mean length of the month)."""
    days = (pd.DatetimeIndex(times) - REF_NEW_MOON) / pd.Timedelta(days=1)
    return np.mod(np.asarray(days, dtype=float) / SYNODIC, 1.0)


def check_formula() -> None:
    errs = []
    for t, target in [(s, 0.0) for s in SOLAR_ECLIPSES] + [(s, 0.5) for s in LUNAR_ECLIPSES]:
        ph = moon_phase(pd.DatetimeIndex([pd.Timestamp(t)]))[0]
        d = (ph - target + 0.5) % 1.0 - 0.5          # phase difference in -0.5..0.5
        errs.append(d * SYNODIC * 24)
    errs = np.array(errs)
    print(f"Check against {len(errs)} eclipses: formula error from {errs.min():+.1f} to {errs.max():+.1f} h,"
          f" mean absolute {np.abs(errs).mean():.1f} h")


def load(path: Path, close_offset_h: float) -> pd.DataFrame:
    """Daily close-to-close returns; close time = timestamp + close_offset_h hours (UTC)."""
    df = pd.read_csv(path)
    t = pd.to_datetime(df["timestamp"], unit="ms") + pd.Timedelta(hours=close_offset_h)
    out = pd.DataFrame({"time": t, "close": df["close"].to_numpy()})
    out["ret"] = out["close"].pct_change()
    out = out.dropna().reset_index(drop=True)
    out["phase"] = moon_phase(out["time"])
    out["days"] = (out["time"] - REF_NEW_MOON) / pd.Timedelta(days=1)
    return out


def new_moon_half(phase: np.ndarray) -> np.ndarray:
    return (phase < 0.25) | (phase >= 0.75)


def hac_diff(r: np.ndarray, d: np.ndarray, lags: int = 10) -> tuple[float, float]:
    """Difference of means (d=1 minus d=0) and its Newey–West t-statistic."""
    x = np.column_stack([np.ones_like(r), d.astype(float)])
    xtx_inv = np.linalg.inv(x.T @ x)
    beta = xtx_inv @ x.T @ r
    u = r - x @ beta
    xu = x * u[:, None]
    s = xu.T @ xu
    for lag in range(1, lags + 1):
        w = 1 - lag / (lags + 1)
        g = xu[lag:].T @ xu[:-lag]
        s += w * (g + g.T)
    v = xtx_inv @ s @ xtx_inv
    return float(beta[1]), float(beta[1] / np.sqrt(v[1, 1]))


def strategy(r: np.ndarray, pos: np.ndarray, fee: float, periods: float) -> dict:
    """Hold when pos=1. The signal is known in advance (the moon is predictable), so there is no shift."""
    trades = np.abs(np.diff(np.concatenate([[0], pos.astype(int)])))
    net = pos * r - trades * fee
    eq = np.cumprod(1 + net)
    years = len(r) / periods
    dd = (eq / np.maximum.accumulate(eq) - 1).min()
    sharpe = net.mean() / net.std() * np.sqrt(periods) if net.std() > 0 else 0.0
    return {"cagr": (eq[-1] ** (1 / years) - 1) * 100, "sharpe": sharpe, "dd": dd * 100,
            "trades_per_year": trades.sum() / years}


def placebo(df: pd.DataFrame, rng: np.random.Generator, fee: float, periods: float) -> tuple[np.ndarray, np.ndarray]:
    r, days = df["ret"].to_numpy(), df["days"].to_numpy()
    diffs, sharpes = [], []
    while len(diffs) < N_PLACEBO:
        p = rng.uniform(20, 40)
        if 28 <= p <= 31:
            continue
        ph = np.mod(days / p + rng.uniform(0, 1), 1.0)
        d = new_moon_half(ph)
        diffs.append(r[d].mean() - r[~d].mean())
        sharpes.append(strategy(r, d, fee, periods)["sharpe"])
    return np.array(diffs), np.array(sharpes)


def analyze(name: str, df: pd.DataFrame, periods: float, fee: float, rng: np.random.Generator) -> None:
    r, ph = df["ret"].to_numpy(), df["phase"].to_numpy()
    d = new_moon_half(ph)
    diff, t = hac_diff(r, d)
    pd_diffs, pd_sharpes = placebo(df, rng, fee, periods)
    pct = (pd_diffs < diff).mean() * 100
    print(f"\n=== {name}: {df['time'].iloc[0].date()} → {df['time'].iloc[-1].date()}, {len(df)} days ===")
    print(f"  new moon: {r[d].mean() * 100:+.4f}%/day ({d.sum()} d.), full moon: {r[~d].mean() * 100:+.4f}%/day ({(~d).sum()} d.)")
    print(f"  difference: {diff * 100:+.4f}%/day = {diff * periods * 100:+.1f}% per year (simply ×{periods:.0f}),"
          f" Newey–West t = {t:+.2f}; the real moon is above {pct:.1f}% of the fake ones")

    # 8 phases (for illustration only)
    names = ["new moon", "young", "1st quarter", "waxing", "full moon", "waning", "3rd quarter", "old"]
    b = np.floor(np.mod(ph + 1 / 16, 1.0) * 8).astype(int)
    row = []
    for k in range(8):
        m = b == k
        row.append(f"{names[k]} {r[m].mean() * 100:+.3f}% ({(r[m] > 0).mean() * 100:.0f}% d. up)")
    print("  by 8 phases (mean daily return, share of up days):")
    for k in range(0, 8, 2):
        print(f"    {row[k]:<38} {row[k + 1]}")

    # strategy
    bh = strategy(r, np.ones_like(d), 0.0, periods)
    s0 = strategy(r, d, 0.0, periods)
    s1 = strategy(r, d, fee, periods)
    s_full = strategy(r, ~d, fee, periods)
    pct_s = (pd_sharpes < s1["sharpe"]).mean() * 100
    print(f"  buy & hold:                     year {bh['cagr']:+6.1f}%, Sharpe {bh['sharpe']:.2f}, drawdown {bh['dd']:.0f}%")
    print(f"  hold at new moon, no fees:      year {s0['cagr']:+6.1f}%, Sharpe {s0['sharpe']:.2f}, drawdown {s0['dd']:.0f}%")
    print(f"  hold at new moon, with fees:    year {s1['cagr']:+6.1f}%, Sharpe {s1['sharpe']:.2f}, drawdown {s1['dd']:.0f}%,"
          f" trades per year {s1['trades_per_year']:.0f}; above {pct_s:.0f}% of the fake moons")
    print(f"  hold at full moon, with fees:   year {s_full['cagr']:+6.1f}%, Sharpe {s_full['sharpe']:.2f}, drawdown {s_full['dd']:.0f}%")


def by_period(name: str, df: pd.DataFrame, freq_years: int) -> None:
    r, d = df["ret"].to_numpy(), new_moon_half(df["phase"].to_numpy())
    y = df["time"].dt.year.to_numpy()
    start = y.min()
    parts = []
    for a in range(start, y.max() + 1, freq_years):
        m = (y >= a) & (y < a + freq_years)
        if m.sum() < 200:
            continue
        diff = r[m & d].mean() - r[m & ~d].mean()
        parts.append(f"{a}–{min(a + freq_years - 1, y.max())}: {diff * 100:+.3f}")
    print(f"  {name}, difference by segment (%/day, + means the new moon is better):")
    for i in range(0, len(parts), 4):
        print("    " + ";  ".join(parts[i:i + 4]))


def main() -> None:
    check_formula()
    rng = np.random.default_rng(SEED)
    # S&P: trading-day date, close ~21:00 UTC; Bitstamp: the candle opens at 00:00 and closes 24 h later
    spx = load(ROOT / "data/yahoo/1d/SPX-USD.csv", 21)
    btc = load(ROOT / "data/bitstamp/1d/BTC-USD.csv", 24)
    spx = spx[spx["time"] >= "1928-01-01"].reset_index(drop=True)
    spx_old = spx[spx["time"] < "2001-01-01"].reset_index(drop=True)
    spx_new = spx[spx["time"] >= "2001-01-01"].reset_index(drop=True)

    analyze("S&P 500 1928–2000 (repetition of Dichev–Janes, not independent)", spx_old, 252, FEES["S&P 500"], rng)
    analyze("S&P 500 2001–2026 (INDEPENDENT test)", spx_new, 252, FEES["S&P 500"], rng)
    analyze("BTC 2011–2026 (INDEPENDENT test)", btc, 365, FEES["BTC"], rng)

    print("\nStability over time:")
    by_period("S&P 500", spx, 10)
    by_period("BTC", btc, 2)


if __name__ == "__main__":
    main()
