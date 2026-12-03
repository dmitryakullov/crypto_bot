"""Fear & Greed Index and BTC: return after different values and a check of "does it lead the price".

Run from the project root (first docs/research/fear_greed_fetch.py and python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/fear_greed.py
Conclusions are in docs/research/fear_greed.md.
"""

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data"
BINS = [(-1, 10, "0-10 panic"), (10, 24, "11-24 extreme fear"), (24, 46, "25-46 fear"),
        (46, 54, "47-54 neutral"), (54, 75, "55-75 greed"), (75, 89, "76-89 extreme greed"),
        (89, 100, "90-100 euphoria")]
HORIZONS = (7, 30, 90)


def load() -> pd.DataFrame:
    fng = pd.read_csv(DATA / "feargreed" / "fng.csv", parse_dates=["date"]).set_index("date")["value"]
    btc = pd.read_csv(DATA / "binance" / "1d" / "BTC-USDT.csv")
    btc.index = pd.to_datetime(btc["timestamp"], unit="ms", utc=True)
    return pd.DataFrame({"fng": fng.astype(float), "close": btc["close"]}).dropna()


def episodes(mask: pd.Series) -> int:
    """Number of separate episodes (consecutive days in a group)."""
    m = mask.astype(int)
    return int(((m == 1) & (m.shift(fill_value=0) == 0)).sum())


def bucket_table(d: pd.DataFrame, title: str) -> None:
    print(f"\n===== {title} ({d.index[0]:%Y-%m} → {d.index[-1]:%Y-%m}) =====")
    print(f"{'group':22}{'days':>6}{'epis.':>6}"
          + "".join(f"{'avg ' + str(h) + 'd':>10}{'med.':>8}{'>0':>6}" for h in HORIZONS))

    def cells(s):
        return "".join(f"{s[f'r{h}'].mean():>+9.1f}%{s[f'r{h}'].median():>+7.1f}%"
                       f"{(s[f'r{h}'] > 0).mean():>6.0%}" for h in HORIZONS)

    print(f"{'all days':22}{len(d):>6}{'':>6}{cells(d)}")
    for lo, hi, name in BINS:
        m = (d["fng"] > lo) & (d["fng"] <= hi)
        if m.any():
            print(f"{name:22}{int(m.sum()):>6}{episodes(m):>6}{cells(d[m])}")


def part1_buckets(df: pd.DataFrame) -> None:
    """BTC return after a day with the index in a group. Entry at the close of the labeled day (careful:
    the value labeled D is actually known from the start of day D, see part2)."""
    d = df.copy()
    for h in HORIZONS:
        d[f"r{h}"] = (d["close"].shift(-h) / d["close"] - 1) * 100
    bucket_table(d, "FULL HISTORY")
    bucket_table(d.loc[:"2022-12-31"], "2018–2022")
    bucket_table(d.loc["2023-01-01":], "2023–2026")
    mom30 = (d["close"] / d["close"].shift(30) - 1) * 100
    print(f"\ncorrelation of the index with BTC growth over the past 30 days: {d['fng'].corr(mom30):+.2f}")
    print(f"correlation of the index with the return of the next 30 days: {d['fng'].corr(d['r30']):+.2f}")


def part2_lead(df: pd.DataFrame) -> None:
    """Does the index lead the price: lagged correlations and a forecast of tomorrow."""
    r = df["close"].pct_change() * 100          # r[D]: from close D-1 to close D
    d = pd.DataFrame({"r": r, "fng": df["fng"], "dfng": df["fng"].diff()}).dropna()
    print("\nCorrelation of the index change (label D) with the BTC return of day D+k "
          "(k<0 — past, k>0 — future):")
    for k in range(-3, 6):
        print(f"  k={k:+d}: {d['dfng'].corr(d['r'].shift(-k)):+.3f}")

    X = pd.DataFrame({"r_d": d["r"], "r_d-1": d["r"].shift(1), "r_5": d["r"].rolling(5).sum(),
                      "r_30": d["r"].rolling(30).sum(), "fng": d["fng"], "dfng": d["dfng"]})
    data = pd.concat([X, d["r"].shift(-1).rename("r_next")], axis=1).dropna()
    split = int(len(data) * 0.7)
    train, test = data.iloc[:split], data.iloc[split:]

    def fit(cols):
        A = np.column_stack([np.ones(len(train))] + [train[c] for c in cols])
        beta, *_ = np.linalg.lstsq(A, train["r_next"], rcond=None)
        pred = np.column_stack([np.ones(len(test))] + [test[c] for c in cols]) @ beta
        r2 = 1 - ((test["r_next"] - pred) ** 2).sum() / ((test["r_next"] - train["r_next"].mean()) ** 2).sum()
        return r2, (np.sign(pred) == np.sign(test["r_next"])).mean()

    print(f"\nForecast of BTC return for tomorrow (training up to {train.index[-1]:%Y-%m}, test after):")
    for name, cols in (("past price only", ["r_d", "r_d-1", "r_5", "r_30"]),
                       ("price + index", ["r_d", "r_d-1", "r_5", "r_30", "fng", "dfng"]),
                       ("index only", ["fng", "dfng"])):
        r2, hit = fit(cols)
        print(f"  {name:22} R² on test {r2:+.4f}   sign guessed {hit:.1%}")


if __name__ == "__main__":
    frame = load()
    part1_buckets(frame)
    part2_lead(frame)
