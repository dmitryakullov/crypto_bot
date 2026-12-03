"""Do "CME gaps always close" — more often than the price moves further away? Procedure and criteria — docs/research/cme_gaps.md.

Run from the project root (needs Binance 1h candles for BTC and ETH):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/cme_gaps.py
The backtest journal is not written.
"""

import sys
from datetime import datetime, timedelta
from math import comb
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.data import load_candles  # noqa: E402

CHICAGO = ZoneInfo("America/Chicago")
STARTS = {"BTC": "2017-12-17", "ETH": "2021-02-08"}
MIN_GAP = 0.005
HORIZONS = [1, 3, 7, 30, 90]   # days (1h candles)
NEVER = np.iinfo(np.int64).max


def binom_p_one_sided(k: int, n: int) -> float:
    """P(X >= k) for X ~ Bin(n, 0.5)."""
    return sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n


def weekend_times(start: str, end: pd.Timestamp):
    """Pairs (CME close on Friday 16:00 CT, open on Sunday 17:00 CT) in UTC."""
    d = datetime.fromisoformat(start)
    d += timedelta(days=(4 - d.weekday()) % 7)            # the nearest Friday
    while True:
        fri = datetime(d.year, d.month, d.day, 16, tzinfo=CHICAGO)
        sun = fri + timedelta(days=2, hours=1)              # Sunday 17:00 Chicago time (in local time)
        sun = datetime(sun.year, sun.month, sun.day, 17, tzinfo=CHICAGO)
        f_utc, s_utc = pd.Timestamp(fri).tz_convert("UTC"), pd.Timestamp(sun).tz_convert("UTC")
        if s_utc >= end:
            return
        yield f_utc, s_utc
        d += timedelta(days=7)


def first_hit(mask: np.ndarray) -> int:
    if not len(mask):
        return NEVER
    k = int(np.argmax(mask))
    return k + 1 if mask[k] else NEVER


def gaps(coin: str) -> pd.DataFrame:
    c = load_candles("binance", f"{coin}/USDT", "1h")
    t = c.index
    hi, lo, op, cl = (c[k].to_numpy(dtype=float) for k in ("high", "low", "open", "close"))
    rows = []
    for f_utc, s_utc in weekend_times(STARTS[coin], t[-1]):
        fi = t.searchsorted(f_utc - pd.Timedelta(hours=1))   # the candle that ends at the CME close
        si = t.searchsorted(s_utc)                           # the candle that starts at the CME open
        if fi >= len(t) or si >= len(t) or t[fi] != f_utc - pd.Timedelta(hours=1) or t[si] != s_utc:
            continue                                         # the needed candle is missing (gap in the data)
        F, O = cl[fi], op[si]
        gap = O / F - 1
        mirror = O + (O - F)
        h, l = hi[si:], lo[si:]                              # starting from the opening candle
        if gap > 0:
            t_fill, t_mirror = first_hit(l <= F), first_hit(h >= mirror)
        else:
            t_fill, t_mirror = first_hit(h >= F), first_hit(l <= mirror) if mirror > 0 else NEVER
        rows.append({"friday": f_utc, "gap": gap, "t_fill": t_fill, "t_mirror": t_mirror, "left": len(t) - si})
    return pd.DataFrame(rows)


def report(g: pd.DataFrame, title: str) -> dict:
    fill_first = int((g["t_fill"] < g["t_mirror"]).sum())
    mirror_first = int((g["t_mirror"] < g["t_fill"]).sum())
    n = fill_first + mirror_first
    share = fill_first / n * 100 if n else np.nan
    p = binom_p_one_sided(fill_first, n) if n else np.nan
    w = []
    for d in HORIZONS:
        ok = g[g["left"] > d * 24]
        w.append(f"{(ok['t_fill'] <= d * 24).mean() * 100:.0f}/{(ok['t_mirror'] <= d * 24).mean() * 100:.0f}%")
    ever = (g["t_fill"] != NEVER).mean() * 100
    ever_m = (g["t_mirror"] != NEVER).mean() * 100
    print(f"  {title:30} gaps {len(g):4} | closed / mirror within {'/'.join(map(str, HORIZONS))} d.: {' '.join(w)} | "
          f"eventually {ever:.0f}% / {ever_m:.0f}% | CLOSE BEFORE MIRROR {share:.1f}% (of {n}, p = {p:.3f})")
    return {"share": share, "p": p, "n": n}


def main() -> None:
    # ---------- 0. time check: CME close 16:00 CT = 21:00 UTC in summer, 22:00 UTC in winter ----------
    pairs = dict(weekend_times("2024-07-01", pd.Timestamp("2025-01-31", tz="UTC")))
    summer = next(iter(pairs.items()))
    winter = [p for p in pairs.items() if p[0].month == 1][0]
    ok = (summer[0].hour, summer[1].hour, winter[0].hour, winter[1].hour) == (21, 22, 22, 23)
    print(f"Time check (summer {summer[0]} → {summer[1]}, winter {winter[0]} → {winter[1]}): {'yes' if ok else 'NO'}")
    if not ok:
        raise SystemExit("Wrong time conversion — not computing further")

    res = {}
    for coin in ("BTC", "ETH"):
        g = gaps(coin)
        print(f"\n===== {coin}, weekends from {STARTS[coin]}: {len(g)} (median |gap| {g['gap'].abs().median() * 100:.2f}%) =====")
        main_g = g[g["gap"].abs() >= MIN_GAP]
        res[coin] = {"all": report(main_g, "gaps from 0.5% (main sample)"),
                     "up": report(main_g[main_g["gap"] > 0], "  up (closing = fall)"),
                     "down": report(main_g[main_g["gap"] < 0], "  down (closing = rise)")}
        print("  reference:")
        report(g, "all gaps")
        a = g["gap"].abs()
        for lo_, hi_, name in ((0.005, 0.01, "0.5–1%"), (0.01, 0.03, "1–3%"), (0.03, 1, "over 3%")):
            report(g[(a >= lo_) & (a < hi_)], f"size {name}")

    r = res["BTC"]
    k1, k2 = r["all"]["share"] >= 55, r["all"]["p"] < 0.05
    k3 = r["up"]["share"] > 50 and r["down"]["share"] > 50
    print("\n===== Criteria (set in advance), BTC, gaps from 0.5% =====")
    print(f"  1. close before mirror ≥ 55%: {r['all']['share']:.1f}% — {'yes' if k1 else 'no'}")
    print(f"  2. significantly above 50% (p < 0.05): p = {r['all']['p']:.3f} — {'yes' if k2 else 'no'}")
    print(f"  3. both up and down > 50%: {r['up']['share']:.1f}% / {r['down']['share']:.1f}% — {'yes' if k3 else 'no'}")
    print(f"  RESULT: {'EFFECT CONFIRMED' if k1 and k2 and k3 else 'NO EFFECT'}")


if __name__ == "__main__":
    main()
