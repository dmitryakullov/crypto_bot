"""Solar and lunar eclipses and the BTC price (Bitstamp 1d). Protocol and conclusions — docs/research/eclipses.md.

Eclipse dates — the NASA catalog (eclipse.gsfc.nasa.gov, SEdecade2011/2021, LEdecade2011/2021),
time — the moment of greatest eclipse (TD, differs from UTC by ~1 minute).

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/eclipses.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

from lunar_cycle import REF_NEW_MOON, SYNODIC

ROOT = Path(__file__).resolve().parents[2]
N_SIM = 5000
SEED = 7
SEASON_GAP_DAYS = 20
MOON_EXCLUDE_DAYS = 3

ECLIPSES = [
    # solar (always at new moon)
    ("2011-11-25 06:21", "solar", "Partial"), ("2012-05-20 23:53", "solar", "Annular"),
    ("2012-11-13 22:12", "solar", "Total"), ("2013-05-10 00:26", "solar", "Annular"),
    ("2013-11-03 12:47", "solar", "Hybrid"), ("2014-04-29 06:04", "solar", "Annular"),
    ("2014-10-23 21:45", "solar", "Partial"), ("2015-03-20 09:46", "solar", "Total"),
    ("2015-09-13 06:55", "solar", "Partial"), ("2016-03-09 01:58", "solar", "Total"),
    ("2016-09-01 09:08", "solar", "Annular"), ("2017-02-26 14:54", "solar", "Annular"),
    ("2017-08-21 18:26", "solar", "Total"), ("2018-02-15 20:52", "solar", "Partial"),
    ("2018-07-13 03:02", "solar", "Partial"), ("2018-08-11 09:47", "solar", "Partial"),
    ("2019-01-06 01:42", "solar", "Partial"), ("2019-07-02 19:24", "solar", "Total"),
    ("2019-12-26 05:18", "solar", "Annular"), ("2020-06-21 06:41", "solar", "Annular"),
    ("2020-12-14 16:14", "solar", "Total"), ("2021-06-10 10:43", "solar", "Annular"),
    ("2021-12-04 07:34", "solar", "Total"), ("2022-04-30 20:42", "solar", "Partial"),
    ("2022-10-25 11:01", "solar", "Partial"), ("2023-04-20 04:17", "solar", "Hybrid"),
    ("2023-10-14 18:00", "solar", "Annular"), ("2024-04-08 18:18", "solar", "Total"),
    ("2024-10-02 18:46", "solar", "Annular"), ("2025-03-29 10:48", "solar", "Partial"),
    ("2025-09-21 19:43", "solar", "Partial"), ("2026-02-17 12:13", "solar", "Annular"),
    ("2026-08-12 17:47", "solar", "Total"),
    # lunar (always at full moon)
    ("2011-12-10 14:32", "lunar", "Total"), ("2012-06-04 11:04", "lunar", "Partial"),
    ("2012-11-28 14:34", "lunar", "Penumbral"), ("2013-04-25 20:08", "lunar", "Partial"),
    ("2013-05-25 04:11", "lunar", "Penumbral"), ("2013-10-18 23:51", "lunar", "Penumbral"),
    ("2014-04-15 07:46", "lunar", "Total"), ("2014-10-08 10:55", "lunar", "Total"),
    ("2015-04-04 12:01", "lunar", "Total"), ("2015-09-28 02:48", "lunar", "Total"),
    ("2016-03-23 11:48", "lunar", "Penumbral"), ("2016-09-16 18:55", "lunar", "Penumbral"),
    ("2017-02-11 00:45", "lunar", "Penumbral"), ("2017-08-07 18:21", "lunar", "Partial"),
    ("2018-01-31 13:31", "lunar", "Total"), ("2018-07-27 20:22", "lunar", "Total"),
    ("2019-01-21 05:13", "lunar", "Total"), ("2019-07-16 21:31", "lunar", "Partial"),
    ("2020-01-10 19:11", "lunar", "Penumbral"), ("2020-06-05 19:26", "lunar", "Penumbral"),
    ("2020-07-05 04:31", "lunar", "Penumbral"), ("2020-11-30 09:44", "lunar", "Penumbral"),
    ("2021-05-26 11:19", "lunar", "Total"), ("2021-11-19 09:04", "lunar", "Partial"),
    ("2022-05-16 04:12", "lunar", "Total"), ("2022-11-08 11:00", "lunar", "Total"),
    ("2023-05-05 17:24", "lunar", "Penumbral"), ("2023-10-28 20:15", "lunar", "Partial"),
    ("2024-03-25 07:13", "lunar", "Penumbral"), ("2024-09-18 02:45", "lunar", "Partial"),
    ("2025-03-14 06:59", "lunar", "Total"), ("2025-09-07 18:12", "lunar", "Total"),
    ("2026-03-03 11:34", "lunar", "Total"), ("2026-08-28 04:14", "lunar", "Partial"),
]
PEAKS_BOTTOMS = [("peak", "2013-04-09"), ("peak", "2013-12-04"), ("peak", "2017-12-16"), ("peak", "2021-04-13"),
                 ("peak", "2021-11-08"), ("peak", "2025-10-06"), ("bottom", "2015-01-14"), ("bottom", "2018-12-15"),
                 ("bottom", "2022-11-21"), ("bottom (so far)", "2026-06-30")]
METRICS = ["before (−7 d.)", "week after", "month after", "volatility ×"]


def load_close() -> pd.Series:
    df = pd.read_csv(ROOT / "data/bitstamp/1d/BTC-USD.csv")
    idx = pd.to_datetime(df["timestamp"], unit="ms").dt.normalize()   # candle date = day D (close at the end of the day)
    return pd.Series(df["close"].to_numpy(), index=idx)


def all_metrics(close: pd.Series) -> pd.DataFrame:
    """Metrics for EVERY day D as a possible "event" (NaN where the windows do not fit into the data)."""
    c = close
    absr = c.pct_change().abs()
    out = pd.DataFrame(index=c.index)
    out[METRICS[0]] = c.shift(1) / c.shift(8) - 1
    out[METRICS[1]] = c.shift(-6) / c.shift(1) - 1
    out[METRICS[2]] = c.shift(-29) / c.shift(1) - 1
    fwd = absr[::-1].rolling(7).mean()[::-1]                       # mean |r| over D..D+6
    back = absr.shift(1).rolling(60).median()                     # median |r| over D−60..D−1
    out[METRICS[3]] = fwd / back
    return out.dropna()


def moon_dates(start: pd.Timestamp, end: pd.Timestamp, offset: float) -> list[pd.Timestamp]:
    """Dates of new moons (offset=0) or full moons (offset=0.5) by the mean phase."""
    k0 = int(np.floor((start - REF_NEW_MOON) / pd.Timedelta(days=SYNODIC))) - 1
    res = []
    k = k0
    while True:
        t = REF_NEW_MOON + pd.Timedelta(days=SYNODIC * (k + offset))
        if t > end:
            break
        if t >= start:
            res.append(t.normalize())
        k += 1
    return res


def seasons(events: pd.DataFrame) -> list[pd.Timestamp]:
    out, first = [], None
    for t in events["day"].sort_values():
        if first is None or (t - first).days > SEASON_GAP_DAYS:
            out.append(t)
            first = t
    return out


def test_group(name: str, days: list[pd.Timestamp], metrics: pd.DataFrame, control_days: list[pd.Timestamp],
               rng: np.random.Generator) -> None:
    ev = metrics.reindex(pd.DatetimeIndex(days)).dropna()
    n = len(ev)
    rand_pool = metrics.to_numpy()
    moon_pool = metrics.reindex(pd.DatetimeIndex(control_days)).dropna().to_numpy()
    real = ev.to_numpy().mean(axis=0)
    rand_means = np.array([rand_pool[rng.choice(len(rand_pool), n, replace=False)].mean(axis=0) for _ in range(N_SIM)])
    moon_means = np.array([moon_pool[rng.choice(len(moon_pool), n, replace=False)].mean(axis=0) for _ in range(N_SIM)])
    p_rand = (rand_means < real).mean(axis=0) * 100
    p_moon = (moon_means < real).mean(axis=0) * 100
    early = ev[ev.index.year <= 2018].to_numpy().mean(axis=0)
    late = ev[ev.index.year >= 2019].to_numpy().mean(axis=0)
    up = (ev.iloc[:, 1] > 0).mean() * 100
    print(f"\n=== {name}: {n} events (ordinary moons in the control: {len(moon_pool)}) ===")
    print(f"  {'metric':<18}{'mean':>10}{'usual (days)':>14}{'usual (moon)':>15}"
          f"{'above rand. days':>17}{'above usual moon':>17}{'2011–18':>10}{'2019–26':>10}")
    for i, m in enumerate(METRICS):
        f = (lambda v: f"{v:.2f}") if i == 3 else (lambda v: f"{v * 100:+.1f}%")
        flag = "  <-- outside 2.5–97.5% of both" if (min(p_rand[i], p_moon[i]) > 97.5 or max(p_rand[i], p_moon[i]) < 2.5) else ""
        print(f"  {m:<18}{f(real[i]):>10}{f(rand_means[:, i].mean()):>14}{f(moon_means[:, i].mean()):>15}"
              f"{p_rand[i]:>16.0f}%{p_moon[i]:>16.0f}%{f(early[i]):>10}{f(late[i]):>10}{flag}")
    print(f"  the week after the eclipse is positive: {up:.0f}% of events")


def peaks_check(eclipse_days: list[pd.Timestamp], close: pd.Series, rng: np.random.Generator) -> None:
    ecl = pd.DatetimeIndex(sorted(eclipse_days))
    print("\n=== Peaks and bottoms: the nearest eclipse ===")
    dists = []
    for kind, d in PEAKS_BOTTOMS:
        t = pd.Timestamp(d)
        delta = (ecl - t).days
        j = int(np.argmin(np.abs(delta)))
        dists.append(abs(delta[j]))
        e = next(x for x in ECLIPSES if pd.Timestamp(x[0]).normalize() == ecl[j])
        where = "after" if delta[j] > 0 else "before"
        print(f"  {kind:<11}{d}: {abs(delta[j]):>3} d. {where} — {e[1]} {e[2]} {ecl[j].date()}")
    lo, hi = pd.Timestamp("2012-01-01"), pd.Timestamp("2026-10-31")
    span = (hi - lo).days
    sims = []
    for _ in range(N_SIM):
        r = lo + pd.to_timedelta(rng.integers(0, span, len(PEAKS_BOTTOMS)), unit="D")
        sims.append(np.mean([np.abs((ecl - x).days).min() for x in r]))
    sims = np.array(sims)
    real = float(np.mean(dists))
    print(f"  mean distance: {real:.1f} d.; for 10 random dates on average {sims.mean():.1f} d."
          f" (closer than the real ones in {(sims < real).mean() * 100:.0f}% of cases)")


def main() -> None:
    rng = np.random.default_rng(SEED)
    close = load_close()
    metrics = all_metrics(close)
    ev = pd.DataFrame(ECLIPSES, columns=["time", "kind", "type"])
    ev["day"] = pd.to_datetime(ev["time"]).dt.normalize()
    all_ecl = list(ev["day"])
    start, end = close.index[0], close.index[-1]

    def ordinary(offset: float) -> list[pd.Timestamp]:
        return [d for d in moon_dates(start, end, offset)
                if min(abs((d - e).days) for e in all_ecl) > MOON_EXCLUDE_DAYS]

    new_ord, full_ord = ordinary(0.0), ordinary(0.5)
    print(f"BTC Bitstamp {start.date()} → {end.date()}; ordinary new moons {len(new_ord)}, full moons {len(full_ord)}")
    # check: eclipses must fall on a new/full moon of our formula (±1 day)
    for off, kind in ((0.0, "solar"), (0.5, "lunar")):
        moons = moon_dates(start - pd.Timedelta(days=40), end + pd.Timedelta(days=40), off)
        worst = max(min(abs((d - m).days) for m in moons) for d in ev.loc[ev["kind"] == kind, "day"])
        print(f"  {kind}: the eclipse is at most {worst} d. away from the formula's {'new moon' if off == 0 else 'full moon'}")

    test_group("Solar eclipses", list(ev.loc[ev["kind"] == "solar", "day"]), metrics, new_ord, rng)
    test_group("Lunar eclipses", list(ev.loc[ev["kind"] == "lunar", "day"]), metrics, full_ord, rng)
    test_group("All eclipses together", all_ecl, metrics, new_ord + full_ord, rng)
    test_group(f"Eclipse seasons (eclipses closer than {SEASON_GAP_DAYS} d. — one event)", seasons(ev), metrics,
               new_ord + full_ord, rng)
    peaks_check(all_ecl, close, rng)
    robustness(ev, metrics, new_ord, rng)


def robustness(ev: pd.DataFrame, metrics: pd.DataFrame, new_ord: list[pd.Timestamp], rng: np.random.Generator) -> None:
    """Added AFTER the first run: the near-miss "week after a solar eclipse".
    Does it rest on a few huge weeks? Median, without the 3 best events, since 2014."""
    col = METRICS[1]
    sol = metrics.reindex(pd.DatetimeIndex(ev.loc[ev["kind"] == "solar", "day"])).dropna()[col]
    pool_moon = metrics.reindex(pd.DatetimeIndex(new_ord)).dropna()[col].to_numpy()
    pool_rand = metrics[col].to_numpy()
    print("\n=== Robustness (after the run): the week after a solar eclipse ===")
    print("  all events in order: " + ", ".join(f"{d.year}-{d.month:02d} {v * 100:+.0f}%" for d, v in sol.items()))
    variants = {
        "median": (sol.to_numpy(), np.median),
        "mean without the top 3": (np.sort(sol.to_numpy())[:-3], np.mean),
        "mean since 2014": (sol[sol.index.year >= 2014].to_numpy(), np.mean),
    }
    for name, (vals, fn) in variants.items():
        real = fn(vals)
        n = len(vals)
        # for "without the top 3" the control is trimmed the same way: remove the 3 best from each sample
        def stat(pool):
            s = pool[rng.choice(len(pool), len(sol), replace=False)]
            if name == "mean without the top 3":
                return np.mean(np.sort(s)[:-3])
            if name == "median":
                return np.median(s)
            return np.mean(s[:n])
        pm = np.mean([stat(pool_moon) < real for _ in range(N_SIM)]) * 100
        pr = np.mean([stat(pool_rand) < real for _ in range(N_SIM)]) * 100
        print(f"  {name:<22}{real * 100:+.1f}% ({n} ev.); above the ordinary moon in {pm:.0f}%, above random days in {pr:.0f}%")


if __name__ == "__main__":
    main()
