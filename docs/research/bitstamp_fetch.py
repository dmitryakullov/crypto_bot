"""Download the long BTC/USD history from Bitstamp (public data, no keys) into the bot's cache format:
data/bitstamp/<timeframe>/BTC-USD.csv (the data/ folder is not in git). Fills in whatever is missing.

For the study docs/research/bitstamp_history.md. Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/bitstamp_fetch.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.data import create_exchange, update_cache  # noqa: E402

START = "2011-08-01"   # Bitstamp started trading BTC/USD in 2011


def main() -> None:
    ex = create_exchange("bitstamp")
    for tf in ("1d", "4h"):
        info = update_cache(ex, "bitstamp", "BTC/USD", tf, START, None)
        print(f"{tf}: {info['rows']} candles (new {info['new_rows']}), {info['first']} → {info['last']}, "
              f"gaps {len(info['gaps'])}", flush=True)


if __name__ == "__main__":
    main()
