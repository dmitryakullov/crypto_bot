"""The champion as is, but long via a 1x perpetual future instead of spot: what we gain on fees and what we pay in funding.
A measurement, not a new strategy: the signals are the same, only the way of holding the position changes. Model — docs/research/long_short.py.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/long_futures.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "docs" / "research"))

import long_short as ls  # noqa: E402
from bot.data import load_candles  # noqa: E402

FUT_1X = 1 + 1e-12   # leverage "slightly above 1" — in the long_short model this is a long via a future, not spot


def main() -> None:
    ld = lambda sym: load_candles("binance", sym, "1d")  # noqa: E731
    for coin in ("BTC", "ETH"):
        c = load_candles("binance", f"{coin}/USDT", ls.TF)
        rates, t0 = ls.funding_per_candle(c.index, coin)
        st = np.where(ls.states(c, ld, *ls.CHAMP[coin]) == 1, 1, 0)
        m = c.index >= t0
        cc, ss = c[m], st[m]
        rows = {}
        for name, lev, fee in (("spot", 1.0, None), ("future 1x, taker 0.055%", FUT_1X, 0.00055),
                               ("future 1x, maker 0.02%", FUT_1X, 0.0002)):
            if fee is not None:
                ls.FEE_FUT = fee
            r = ls.simulate(cc, ss, rates[m], lev)
            rows[name] = r
            print(f"{coin} {name:26} {ls.fmt(ls.stats(r['equity']))}", flush=True)
        ls.FEE_FUT = 0.00055
        # funding over the time in position, % per year of the position
        pos = ss[:-1] == 1
        held_rates = rates[m][1:][pos]
        years = pos.sum() / ls.PER_YEAR
        print(f"    in position {pos.mean() * 100:.0f}% of the time; funding paid by the long: "
              f"{held_rates.sum() / years * 100:+.1f}% per year of the position ({held_rates.sum() * 100:+.0f}% over the whole period)")
        for name in ("spot", "future 1x, taker 0.055%"):
            y = ls.yearly(rows[name]["equity"])
            print(f"    {name:26} " + " ".join(f"{k}: {v:+.0f}%" for k, v in y.items()))


if __name__ == "__main__":
    main()
