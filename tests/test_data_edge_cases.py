"""Tests for cases found in the review of the loader."""

from bot.data import cache_path, fetch_ohlcv_range, timeframe_to_ms

STEP = timeframe_to_ms("1h")
T0 = 1_700_000_000_000 - (1_700_000_000_000 % STEP)


def _candle(i):
    ts = T0 + i * STEP
    return [ts, 100.0 + i, 101.0 + i, 99.0 + i, 100.5 + i, 10.0]


class ReversedExchange:
    """A fake exchange that returns a page of candles from newest to oldest."""

    def __init__(self, candles):
        self.candles = candles
        self.calls = 0

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.calls += 1
        page = [c for c in self.candles if c[0] >= since][:limit]
        return list(reversed(page))


class BrokenRowExchange:
    """A fake exchange where one candle came with None."""

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        rows = [_candle(0), [T0 + STEP, None, None, None, None, None], _candle(2)]
        return [c for c in rows if c[0] >= since][:limit]


def test_unordered_page_does_not_slow_down_pagination():
    # 30 candles, 10 per page: there must be 3 requests (+1 empty), not ~30
    candles = [_candle(i) for i in range(30)]
    exchange = ReversedExchange(candles)
    df = fetch_ohlcv_range(exchange, "BTC/USDT", "1h", T0, T0 + 30 * STEP,
                           current_ms=T0 + 100 * STEP, limit=10)
    assert exchange.calls <= 4
    assert len(df) == 30


def test_each_timeframe_has_own_folder_with_file_per_coin(tmp_path):
    # a folder per timeframe, with one file per coin inside
    assert cache_path("bybit", "BTC/USDT", "1h", tmp_path) == tmp_path / "bybit" / "1h" / "BTC-USDT.csv"
    assert cache_path("bybit", "ETH/USDT", "1h", tmp_path).parent == tmp_path / "bybit" / "1h"
    assert cache_path("bybit", "BTC/USDT", "1d", tmp_path).parent == tmp_path / "bybit" / "1d"


def test_row_with_none_is_dropped_instead_of_crashing():
    df = fetch_ohlcv_range(BrokenRowExchange(), "BTC/USDT", "1h", T0, T0 + 3 * STEP,
                           current_ms=T0 + 100 * STEP)
    assert list(df["timestamp"]) == [T0, T0 + 2 * STEP]
