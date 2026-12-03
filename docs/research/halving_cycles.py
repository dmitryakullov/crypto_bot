"""BTC halving cycles: when the peaks and bottoms came relative to the halving and whether the cycles are stretching.
Outcome and conclusions — docs/research/halving_cycles.md.

Data: Bitstamp BTC/USD 1d from 2011-08 (download: docs/research/halving_cycles_fetch.py),
cross-check against Binance BTC/USDT 1d from 2017-08. Daily closing prices (UTC) throughout.

Definitions (the same for all cycles, no hand-picked dates):
- cycle peak = the maximum close within PEAK_WINDOW_DAYS (2 years) after the halving. "Maximum between
  halvings" does not work: in the 2020 cycle the run-up before the 2024 halving (March 2024) is higher than the 2021 peak.
  Windows from 1.5 to 3 years give the same peak dates (checked in main);
- cycle bottom = the minimum close from the peak to the next halving;
- "old record broken" = the first close above the previous cycle's peak.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/halving_cycles.py
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HALVINGS = [pd.Timestamp(d) for d in ("2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20")]
# next halving — an estimate from block height (block 1 050 000), around April 2028
NEXT_HALVING_EST = pd.Timestamp("2028-04-15")
PEAK_WINDOW_DAYS = 730


def load(path: Path) -> pd.Series:
    df = pd.read_csv(path)
    idx = pd.to_datetime(df["timestamp"], unit="ms")
    return pd.Series(df["close"].to_numpy(), index=idx, name="close")


def cycles(close: pd.Series, peak_window: int = PEAK_WINDOW_DAYS) -> pd.DataFrame:
    rows = []
    last_day = close.index[-1]
    prev_peak_price, prev_peak_day = None, None
    for i, h in enumerate(HALVINGS):
        end = HALVINGS[i + 1] if i + 1 < len(HALVINGS) else last_day + pd.Timedelta(days=1)
        seg = close[(close.index >= h) & (close.index < end)]
        if seg.empty:
            continue
        peak_day = seg[seg.index < h + pd.Timedelta(days=peak_window)].idxmax()
        after = seg[seg.index >= peak_day]
        bottom_day = after.idxmin()
        complete = i + 1 < len(HALVINGS)
        ath_break = None
        if prev_peak_price is not None:
            # search from the previous peak, not from the halving: the record may be broken before the halving too (2024)
            since_prev = close[close.index > prev_peak_day]
            above = since_prev[since_prev > prev_peak_price]
            ath_break = above.index[0] if not above.empty else None
        rows.append({
            "halving": h.date(),
            "price_at_halving": float(close[close.index <= h].iloc[-1]) if (close.index <= h).any() else None,
            "ath_break": ath_break.date() if ath_break is not None else None,
            "days_h_to_ath_break": (ath_break - h).days if ath_break is not None else None,
            "peak": peak_day.date(),
            "peak_price": float(seg[peak_day]),
            "days_h_to_peak": (peak_day - h).days,
            "bottom": bottom_day.date(),
            "bottom_price": float(after[bottom_day]),
            "days_peak_to_bottom": (bottom_day - peak_day).days,
            "drawdown_pct": (float(after[bottom_day]) / float(seg[peak_day]) - 1) * 100,
            "days_bottom_to_next_h": (end - bottom_day).days if complete else None,
            "complete": complete,
        })
        prev_peak_price, prev_peak_day = float(seg[peak_day]), peak_day
    df = pd.DataFrame(rows)
    df["peak_to_peak_days"] = pd.to_datetime(df["peak"]).diff().dt.days
    df["bottom_to_bottom_days"] = pd.to_datetime(df["bottom"]).diff().dt.days
    df["peak_mult_vs_prev_peak"] = df["peak_price"] / df["peak_price"].shift()
    df["bottom_to_peak_mult"] = df["peak_price"] / df["bottom_price"].shift()
    return df


def record_crashes(close: pd.Series, min_drop: float = 0.5) -> pd.DataFrame:
    """All crashes from a record (ATH) of min_drop or more, regardless of the halving.
    A crash ends when the price is again above the old record; the bottom is the minimum up to that moment."""
    rows = []
    peak_day, peak = close.index[0], close.iloc[0]
    low_day, low = peak_day, peak
    for d, p in close.items():
        if p > peak:
            if low / peak - 1 <= -min_drop:
                rows.append((peak_day, peak, low_day, low, d))
            peak_day, peak, low_day, low = d, p, d, p
        elif p < low:
            low_day, low = d, p
    if low / peak - 1 <= -min_drop:
        rows.append((peak_day, peak, low_day, low, None))   # the crash has not ended yet
    out = []
    for pk_d, pk, lo_d, lo, rec_d in rows:
        h = max(x for x in HALVINGS if x <= pk_d) if any(x <= pk_d for x in HALVINGS) else None
        out.append({"peak": pk_d.date(), "peak_price": round(pk), "days_after_halving": (pk_d - h).days if h else None,
                    "bottom": lo_d.date(), "bottom_price": round(lo), "drop_pct": round((lo / pk - 1) * 100, 1),
                    "days_to_bottom": (lo_d - pk_d).days,
                    "record_regained": rec_d.date() if rec_d is not None else "not yet"})
    return pd.DataFrame(out)


def main() -> None:
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    bs = load(ROOT / "data/bitstamp/1d/BTC-USD.csv")
    print(f"Bitstamp: {bs.index[0].date()} → {bs.index[-1].date()}, last close {bs.iloc[-1]:,.0f}")
    t = cycles(bs)
    cols = ["halving", "days_h_to_ath_break", "peak", "peak_price", "days_h_to_peak", "bottom",
            "bottom_price", "days_peak_to_bottom", "drawdown_pct", "days_bottom_to_next_h",
            "peak_to_peak_days", "bottom_to_bottom_days", "peak_mult_vs_prev_peak", "bottom_to_peak_mult"]
    print(t[cols].round(2).to_string(index=False))

    # robustness: peak dates for different windows
    print("\nPeak dates for different windows after the halving:")
    for w in (365, 548, 730, 912, 1095):
        print(f"    window {w:4d} days: " + ", ".join(str(x) for x in cycles(bs, w)["peak"]))

    print("\nAll crashes of 50% or more from a record (regardless of the halving):")
    print(record_crashes(bs).to_string(index=False))

    # cross-check with Binance (from 2017-08): peak and bottom dates should match Bitstamp
    bn = load(ROOT / "data/binance/1d/BTC-USDT.csv")
    tb = cycles(bn)
    print("\nBinance cross-check (cycles with data since the halving; 2016 — partial, data from 2017-08):")
    print(tb[["halving", "peak", "peak_price", "days_h_to_peak", "bottom", "bottom_price",
              "days_peak_to_bottom", "drawdown_pct"]].round(2).to_string(index=False))

    # current cycle: how much time has passed and what would happen if the past timing repeated
    cur = t.iloc[-1]
    peak = pd.Timestamp(cur["peak"])
    last = bs.index[-1]
    print(f"\nCurrent cycle: peak {cur['peak']} ({cur['peak_price']:,.0f}), {(last - peak).days} days passed,"
          f" low after the peak {cur['bottom']} ({cur['bottom_price']:,.0f}, {cur['drawdown_pct']:.0f}%),"
          f" now {bs.iloc[-1]:,.0f} ({(bs.iloc[-1] / cur['peak_price'] - 1) * 100:.0f}% of the peak)")
    done = t[t["complete"]]
    for _, r in done.iterrows():
        d = peak + pd.Timedelta(days=int(r["days_peak_to_bottom"]))
        print(f"    if peak→bottom as in the {r['halving']} cycle ({r['days_peak_to_bottom']} days): bottom ~{d.date()},"
              f" at the same depth {r['drawdown_pct']:.0f}% → {cur['peak_price'] * (1 + r['drawdown_pct'] / 100):,.0f}")
    mean_hp = int(t["days_h_to_peak"].iloc[1:].mean())
    print(f"    next halving (estimate): ~{NEXT_HALVING_EST.date()};"
          f" if halving→peak ~{mean_hp} days (2016–2024 average): peak ~{(NEXT_HALVING_EST + pd.Timedelta(days=mean_hp)).date()}")


if __name__ == "__main__":
    main()
