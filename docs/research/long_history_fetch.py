"""Download long daily history of the S&P 500 and gold from Yahoo Finance (the yfinance library, decision #42)
in the bot's cache format: data/yahoo/1d/<TICKER>.csv (the data/ folder is not in git). Overwrites the files entirely.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/long_history_fetch.py
"""

from pathlib import Path

import pandas as pd
import yfinance as yf

OUT_DIR = Path(__file__).resolve().parents[2] / "data" / "yahoo" / "1d"
# Yahoo ticker -> "coin" name in our format (BASE/QUOTE)
TICKERS = {
    "^GSPC": "SPX/USD",   # S&P 500 index (no dividends), from 1927
    "GC=F": "GOLD/USD",   # gold future, from about 2000
    # indices for fitting across several markets (docs/research/multi_market_training.md)
    "^IXIC": "NASDAQ/USD",   # Nasdaq Composite, from 1971
    "^N225": "NIKKEI/JPY",   # Nikkei 225, from 1965
    "^GDAXI": "DAX/EUR",     # DAX, from 1987
    "^FTSE": "FTSE/GBP",     # FTSE 100, from 1984
    "^HSI": "HSI/HKD",       # Hang Seng, from 1986
}


def fetch(ticker: str) -> pd.DataFrame:
    hist = yf.Ticker(ticker).history(period="max", interval="1d", auto_adjust=False)
    if hist.empty:
        raise RuntimeError(f"Yahoo returned no data for {ticker}")
    # trading-day date -> midnight UTC of that date (like exchange daily candles)
    dates = pd.to_datetime([d.date() for d in hist.index]).tz_localize("UTC")
    df = pd.DataFrame({
        # milliseconds since 1970-01-01 (not via asi8: in pandas 3 the storage unit may differ)
        "timestamp": ((dates - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)).astype("int64"),
        "open": hist["Open"].to_numpy(), "high": hist["High"].to_numpy(),
        "low": hist["Low"].to_numpy(), "close": hist["Close"].to_numpy(),
        "volume": hist["Volume"].fillna(0).to_numpy(),
    })
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[(df["close"] > 0) & (df["open"] > 0)]
    return df.drop_duplicates("timestamp", keep="last").sort_values("timestamp")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ticker, name in TICKERS.items():
        df = fetch(ticker)
        path = OUT_DIR / f"{name.replace('/', '-')}.csv"
        df.to_csv(path, index=False)
        first = pd.to_datetime(df["timestamp"].iloc[0], unit="ms")
        last = pd.to_datetime(df["timestamp"].iloc[-1], unit="ms")
        flat = float(((df["open"] == df["close"]) & (df["high"] == df["low"])).mean())
        print(f"{ticker} -> {path}: {len(df)} days, from {first:%Y-%m-%d} to {last:%Y-%m-%d}; "
              f"days without intraday prices (open=high=low=close): {flat:.0%}")


if __name__ == "__main__":
    main()
