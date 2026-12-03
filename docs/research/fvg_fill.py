"""Does the price return to "trade through the gap" (FVG) more often than it moves further away. Procedure and criteria —
docs/research/fvg_fill.md.

Run from the project root (needs Binance candles 1h, 4h, 1d, including --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/fvg_fill.py
The backtest journal is not written.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.config import load_config  # noqa: E402
from bot.data import load_candles, timeframe_to_ms  # noqa: E402

TIMEFRAMES = ["1h", "4h", "1d"]
HORIZONS = [1, 3, 7, 30]   # days
DAY_MS = 86_400_000
NEVER = np.iinfo(np.int64).max


def first_hit(mask: np.ndarray) -> int:
    """Number of the first candle (from 1) where mask is true, or NEVER."""
    k = int(np.argmax(mask))
    return k + 1 if mask[k] else NEVER


def analyze(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """All gaps with outcomes: direction, size, when filled / touched / reached the mirror (in candles)."""
    h, lo, c = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close"))
    n = len(df)
    per_day = DAY_MS // timeframe_to_ms(timeframe)
    max_h = HORIZONS[-1] * per_day
    rows = []
    for kind in ("bull", "bear"):
        if kind == "bull":
            idx = np.where(h[:-2] < lo[2:])[0] + 1          # candle i (the middle one)
        else:
            idx = np.where(lo[:-2] > h[2:])[0] + 1
        for i in idx:
            j = i + 1                                      # the gap is known at the close of candle j
            if j + max_h >= n:
                continue
            close = c[j]
            fh, fl = h[j + 1: j + 1 + max_h], lo[j + 1: j + 1 + max_h]
            if kind == "bull":
                far, near = h[i - 1], lo[i + 1]
                mirror = close + (close - far)
                t_fill, t_touch, t_mirror = first_hit(fl <= far), first_hit(fl <= near), first_hit(fh >= mirror)
            else:
                far, near = lo[i - 1], h[i + 1]
                mirror = close - (far - close)
                t_fill, t_touch = first_hit(fh >= far), first_hit(fh >= near)
                t_mirror = first_hit(fl <= mirror) if mirror > 0 else NEVER
            rows.append((kind, abs(near - far) / close, t_fill, t_touch, t_mirror))
    out = pd.DataFrame(rows, columns=["kind", "size", "t_fill", "t_touch", "t_mirror"])
    out.attrs["per_day"] = per_day
    return out


def first_share(g: pd.DataFrame, col: str = "t_fill") -> tuple[float, int, float]:
    """Share of "col before the mirror" among the resolved; number of resolved; share of unresolved."""
    a, m = g[col].to_numpy(), g["t_mirror"].to_numpy()
    first, mir = a < m, m < a
    resolved = first.sum() + mir.sum()
    unresolved = ((a == NEVER) & (m == NEVER)).mean() * 100 if len(g) else np.nan
    return (first.sum() / resolved * 100 if resolved else np.nan), int(resolved), unresolved


def within(g: pd.DataFrame, col: str, days: int, per_day: int) -> float:
    return float((g[col] <= days * per_day).mean() * 100)


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    coins = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]]

    # ---------- 0. check on made-up candles ----------
    demo = pd.DataFrame({"open": 0.0,
                         "high": [10, 11, 15, 16, 16, 13, 12, 10] + [10] * 200,
                         "low": [9, 10, 12, 14, 13, 9.5, 9, 8] + [8] * 200,
                         "close": [10, 11, 14, 15, 14, 10, 9, 9] + [9] * 200})
    a = analyze(demo, "1d")
    bull = a[(a["kind"] == "bull") & ((a["size"] - 0.2).abs() < 1e-9)].iloc[0]
    # bullish gap: candles 1 (high 11) and 3 (low 14) -> far edge 11, close of candle 3 = 15, mirror 19;
    # the low 9.5 on candle 5 (2 candles after candle 3) <= 11 -> filled on the 2nd candle, mirror not reached
    ok = bull["t_fill"] == 2 and bull["t_mirror"] == NEVER and abs(bull["size"] - 3 / 15) < 1e-9
    print(f"Check on made-up candles: {'yes' if ok else 'NO'} ({bull.to_dict()})", flush=True)
    if not ok:
        raise SystemExit("The gap calculation is wrong — not computing further")

    res = {}
    for tf in TIMEFRAMES:
        print(f"\n===== Timeframe {tf} =====", flush=True)
        for coin in coins:
            df = load_candles("binance", f"{coin}/USDT", tf)
            a = analyze(df, tf)
            pdays = a.attrs["per_day"]
            res[(tf, coin)] = {}
            for kind in ("bull", "bear"):
                g = a[a["kind"] == kind]
                share, nres, unres = first_share(g)
                tshare, _, _ = first_share(g, "t_touch")
                res[(tf, coin)][kind] = {"share": share, "touch": tshare, "n": len(g), "resolved": nres, "unres": unres,
                                         "fill": [within(g, "t_fill", d, pdays) for d in HORIZONS],
                                         "mirror": [within(g, "t_mirror", d, pdays) for d in HORIZONS],
                                         "median_size": float(g["size"].median() * 100)}
            if coin in ("BTC", "ETH"):
                for kind, title in (("bull", "bullish (after a rise, return = down)"),
                                    ("bear", "bearish (after a fall, return = up)")):
                    r = res[(tf, coin)][kind]
                    fills = " / ".join(f"{x:.0f}%" for x in r["fill"])
                    mirs = " / ".join(f"{x:.0f}%" for x in r["mirror"])
                    print(f"  {coin} {title}: gaps {r['n']}, median size {r['median_size']:.2f}% of price")
                    print(f"      filled within 1/3/7/30 days: {fills}   |   mirror within 1/3/7/30 days: {mirs}")
                    print(f"      FILL BEFORE MIRROR: {r['share']:.1f}% (resolved {r['resolved']}, unresolved within 30 days "
                          f"{r['unres']:.0f}%) | touch before mirror (reference): {r['touch']:.1f}%")
                if tf == "4h":
                    a["tercile"] = pd.qcut(a["size"], 3, labels=["small", "medium", "large"])
                    parts = []
                    for t, g in a.groupby("tercile", observed=True):
                        sb, _, _ = first_share(g[g["kind"] == "bull"])
                        sr, _, _ = first_share(g[g["kind"] == "bear"])
                        parts.append(f"{t} (up to {g['size'].max() * 100:.2f}%): bullish {sb:.1f}%, bearish {sr:.1f}%")
                    print(f"      by size (reference): {'; '.join(parts)}", flush=True)
        val = coins[2:]
        for kind, title in (("bull", "bullish"), ("bear", "bearish")):
            shares = [res[(tf, c)][kind]["share"] for c in val]
            print(f"  validation coins, {title}: median {np.nanmedian(shares):.1f}%, from {np.nanmin(shares):.1f}% to "
                  f"{np.nanmax(shares):.1f}%; ≥ 55% on {sum(s >= 55 for s in shares)} of {len(val)}", flush=True)
        line = ", ".join(f"{c} {res[(tf, c)]['bull']['share']:.0f}/{res[(tf, c)]['bear']['share']:.0f}" for c in val)
        print(f"  by coin (bullish/bearish, %): {line}", flush=True)

    # ---------- criteria ----------
    def sh(tf, coin, kind):
        return res[(tf, coin)][kind]["share"]

    val = coins[2:]
    k1 = all(sh("4h", c, k) >= 55 for c in ("BTC", "ETH") for k in ("bull", "bear"))
    k2 = all(np.nanmedian([sh("4h", c, k) for c in val]) >= 55 for k in ("bull", "bear"))
    k3 = all(sh(tf, c, k) > 50 for tf in ("1h", "1d") for c in ("BTC", "ETH") for k in ("bull", "bear"))
    print("\n===== Criteria (set in advance) =====")
    print("  4h, share of \"fill before mirror\": " + "; ".join(
        f"{c} bullish {sh('4h', c, 'bull'):.1f}%, bearish {sh('4h', c, 'bear'):.1f}%" for c in ("BTC", "ETH")))
    print(f"  1. BTC and ETH on 4h ≥ 55% in both directions — {'yes' if k1 else 'no'}")
    print(f"  2. median of validation coins on 4h ≥ 55% in both directions — {'yes' if k2 else 'no'}")
    print(f"  3. on 1h and 1d for BTC and ETH > 50% — {'yes' if k3 else 'no'}")
    allv = [sh(tf, c, k) for tf in TIMEFRAMES for c in coins for k in ("bull", "bear")]
    mid = np.nanmedian(allv)
    verdict = ("RETURN EFFECT CONFIRMED" if k1 and k2 and k3 else
               "REVERSE EFFECT (price more often continues)" if mid < 45 else "NO EFFECT" if mid <= 55 else "NOT CONFIRMED")
    print(f"  median over all coins, timeframes and directions: {mid:.1f}%")
    print(f"  RESULT: {verdict}")


if __name__ == "__main__":
    main()
