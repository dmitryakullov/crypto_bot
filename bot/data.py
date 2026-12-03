"""Download of historical candles (OHLCV) from the exchange and a cache on disk.

Candle = [timestamp, open, high, low, close, volume], timestamp is the candle OPEN time
in milliseconds UTC. Only closed candles are stored: an unclosed (current)
candle is still changing, so it can be neither tested on nor used for decisions.

Cache: data/<exchange>/<timeframe>/<BASE>-<QUOTE>.csv, for example data/bybit/4h/BTC-USDT.csv.
A separate folder per timeframe, with one file per coin inside. On a repeated run
only the missing candles are downloaded (at the start and at the end of the period).
"""

import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from bot.config import PROJECT_ROOT

DATA_DIR = PROJECT_ROOT / "data"
COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]

# Bybit returns at most 1000 candles per request
FETCH_LIMIT = 1000

_UNIT_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}


# ---------- time and timeframes ----------

def timeframe_to_ms(timeframe: str) -> int:
    """'4h' -> 14_400_000. m, h, d, w are supported."""
    if len(timeframe) < 2 or timeframe[-1] not in _UNIT_MS or not timeframe[:-1].isdigit():
        raise ValueError(f"Unknown timeframe: {timeframe!r}")
    amount = int(timeframe[:-1])
    if amount <= 0:
        raise ValueError(f"Unknown timeframe: {timeframe!r}")
    return amount * _UNIT_MS[timeframe[-1]]


def date_to_ms(value: str | date) -> int:
    """'2021-01-01' -> milliseconds UTC of the start of that day."""
    if isinstance(value, str):
        value = date.fromisoformat(value)
    dt = datetime(value.year, value.month, value.day, tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def now_ms() -> int:
    return int(time.time() * 1000)


# ---------- exchange ----------

def create_exchange(exchange_id: str):
    """Creates a ccxt object for public data (no keys), spot only."""
    import ccxt  # imported here so that tests do not depend on ccxt

    exchange_class = getattr(ccxt, exchange_id)
    return exchange_class({"enableRateLimit": True, "options": {"defaultType": "spot"}})


def _fetch_with_retry(exchange, symbol, timeframe, since, limit, retries, sleep):
    """One candle request with retries on network errors."""
    for attempt in range(retries + 1):
        try:
            return exchange.fetch_ohlcv(symbol, timeframe, since=since, limit=limit)
        except Exception as e:  # ccxt.NetworkError and similar
            if attempt == retries or not _is_retryable(e):
                raise
            sleep(2 ** attempt)  # 1, 2, 4 seconds


def _is_retryable(error: Exception) -> bool:
    try:
        import ccxt
    except ImportError:
        return False
    return isinstance(error, (ccxt.NetworkError, ccxt.ExchangeNotAvailable, ccxt.RequestTimeout))


def fetch_ohlcv_range(
    exchange,
    symbol: str,
    timeframe: str,
    since_ms: int,
    until_ms: int,
    *,
    current_ms: int | None = None,
    limit: int = FETCH_LIMIT,
    retries: int = 3,
    sleep: Callable[[float], None] = time.sleep,
) -> pd.DataFrame:
    """Downloads closed candles opened in [since_ms, until_ms), paging through."""
    step = timeframe_to_ms(timeframe)
    current_ms = now_ms() if current_ms is None else current_ms
    rows: list[list] = []
    cursor = since_ms

    while cursor < until_ms:
        batch = _fetch_with_retry(exchange, symbol, timeframe, cursor, limit, retries, sleep)
        batch = [c for c in batch if c[0] >= cursor]
        if not batch:
            break  # no more data
        rows.extend(c for c in batch if c[0] < until_ms)
        # take the newest candle, not the last one in the list: the exchange may return them out of order.
        # The cursor strictly grows (all candles in the batch are >= cursor), so the loop terminates.
        cursor = max(c[0] for c in batch) + step

    df = _to_frame(rows)
    # only closed candles: a candle is closed when its open + duration <= now
    return df[df["timestamp"] + step <= current_ms].reset_index(drop=True)


# ---------- cleaning and checking ----------

def _to_frame(rows) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=COLUMNS)
    # drop broken rows (None/NaN in any field) before type conversion, otherwise astype fails
    df = df.dropna(subset=COLUMNS)
    df["timestamp"] = df["timestamp"].astype("int64")
    for col in COLUMNS[1:]:
        df[col] = df[col].astype("float64")
    return df


def clean_candles(df: pd.DataFrame) -> pd.DataFrame:
    """Sorts by time, removes duplicates (keeps the last version) and rows with gaps."""
    df = df.dropna(subset=COLUMNS)
    df = df.drop_duplicates(subset="timestamp", keep="last")
    return df.sort_values("timestamp").reset_index(drop=True)


def find_gaps(df: pd.DataFrame, timeframe: str) -> list[tuple[int, int]]:
    """Returns gaps: a list of (open of the first missing candle, number of missing candles)."""
    step = timeframe_to_ms(timeframe)
    ts = df["timestamp"].to_numpy()
    gaps = []
    for prev, cur in zip(ts[:-1], ts[1:]):
        missing = int((cur - prev) // step) - 1
        if missing > 0:
            gaps.append((int(prev + step), missing))
    return gaps


# ---------- cache on disk ----------

def cache_path(exchange_id: str, symbol: str, timeframe: str, data_dir: Path | None = None) -> Path:
    # DATA_DIR is read at call time so that it can be replaced (for example, in tests)
    data_dir = DATA_DIR if data_dir is None else data_dir
    safe_symbol = symbol.replace("/", "-")
    return Path(data_dir) / exchange_id / timeframe / f"{safe_symbol}.csv"


def read_cache(path: Path) -> pd.DataFrame:
    if not Path(path).exists():
        return _to_frame([])
    df = pd.read_csv(path)
    return clean_candles(_to_frame(df[COLUMNS].values.tolist()))


def write_cache(df: pd.DataFrame, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df[COLUMNS].to_csv(tmp, index=False)
    tmp.replace(path)  # atomic replace: no half-written file remains


def update_cache(
    exchange,
    exchange_id: str,
    symbol: str,
    timeframe: str,
    start: str,
    end: str | None,
    *,
    data_dir: Path | None = None,
    current_ms: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """Downloads the missing candles for the period [start, end) and saves them to the cache.

    Returns statistics: total rows, new rows, first/last candle, gaps.
    """
    current_ms = now_ms() if current_ms is None else current_ms
    start_ms = date_to_ms(start)
    end_ms = date_to_ms(end) if end else current_ms
    step = timeframe_to_ms(timeframe)

    path = cache_path(exchange_id, symbol, timeframe, data_dir)
    cached = read_cache(path)
    parts = [cached]

    if cached.empty:
        ranges = [(start_ms, end_ms)]
    else:
        first, last = int(cached["timestamp"].iloc[0]), int(cached["timestamp"].iloc[-1])
        ranges = []
        if start_ms < first:
            ranges.append((start_ms, first))  # start of the period, if it is not there yet
        if last + step < end_ms:
            ranges.append((last + step, end_ms))  # new candles after the last one

    for since, until in ranges:
        parts.append(fetch_ohlcv_range(
            exchange, symbol, timeframe, since, until, current_ms=current_ms, sleep=sleep,
        ))

    non_empty = [p for p in parts if not p.empty]
    merged = clean_candles(pd.concat(non_empty, ignore_index=True)) if non_empty else _to_frame([])
    new_rows = len(merged) - len(cached)
    if new_rows > 0 or not path.exists():
        write_cache(merged, path)

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "path": path,
        "rows": len(merged),
        "new_rows": new_rows,
        "first": _ms_to_str(merged["timestamp"].iloc[0]) if len(merged) else None,
        "last": _ms_to_str(merged["timestamp"].iloc[-1]) if len(merged) else None,
        "gaps": find_gaps(merged, timeframe),
    }


# ---------- reading for the backtest ----------

def load_candles(
    exchange_id: str,
    symbol: str,
    timeframe: str,
    start: str | None = None,
    end: str | None = None,
    *,
    data_dir: Path | None = None,
) -> pd.DataFrame:
    """Reads candles from the cache. The index is the candle open time (UTC). Period [start, end)."""
    path = cache_path(exchange_id, symbol, timeframe, data_dir)
    if not path.exists():
        raise FileNotFoundError(
            f"No data for {symbol} {timeframe}: {path}. Run first: python -m bot download"
        )
    df = read_cache(path)
    if start:
        df = df[df["timestamp"] >= date_to_ms(start)]
    if end:
        df = df[df["timestamp"] < date_to_ms(end)]
    df = df.copy()
    df.index = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df.index.name = "time"
    return df


def _ms_to_str(ms) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
