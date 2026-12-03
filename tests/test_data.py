"""Tests of bot/data.py: candle download, cleaning, cache. No network: the exchange is replaced by a fake."""

import datetime as dt
from pathlib import Path

import ccxt
import pandas as pd
import pytest

from bot.data import (
    COLUMNS,
    cache_path,
    clean_candles,
    date_to_ms,
    fetch_ohlcv_range,
    find_gaps,
    load_candles,
    read_cache,
    timeframe_to_ms,
    update_cache,
    write_cache,
)

T0 = date_to_ms("2021-01-01")  # 1609459200000
H = 3_600_000  # an hour in ms
NO_SLEEP = lambda s: None  # noqa: E731  (we do not really wait)


def candle(ts, price=100.0):
    return [ts, price, price + 2, price - 2, price + 1, 10.0]


def hourly(n, start=T0):
    """n consecutive hourly candles, the price rises: this shows which row is where."""
    return [candle(start + i * H, 100.0 + i) for i in range(n)]


class FakeExchange:
    """Returns at most limit candles with ts >= since from the given list. Counts the calls."""

    def __init__(self, candles):
        self.candles = sorted(candles, key=lambda c: c[0])
        self.calls = []

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.calls.append({"symbol": symbol, "timeframe": timeframe, "since": since, "limit": limit})
        out = [c for c in self.candles if since is None or c[0] >= since]
        return [list(c) for c in out[:limit]]


class FlakyExchange(FakeExchange):
    """The first fail_times calls fail with the given error, then it works."""

    def __init__(self, candles, error, fail_times):
        super().__init__(candles)
        self.error = error
        self.fail_times = fail_times

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        if len(self.calls) < self.fail_times:
            self.calls.append({"since": since})
            raise self.error
        return super().fetch_ohlcv(symbol, timeframe, since=since, limit=limit)


def ts_list(df):
    return df["timestamp"].tolist()


# ---------- timeframe_to_ms / date_to_ms ----------

@pytest.mark.parametrize("tf,ms", [
    ("1m", 60_000), ("15m", 900_000), ("1h", 3_600_000),
    ("4h", 14_400_000), ("1d", 86_400_000), ("1w", 604_800_000),
])
def test_timeframe_to_ms_known_values(tf, ms):
    assert timeframe_to_ms(tf) == ms


@pytest.mark.parametrize("bad", ["7x", "h", "", "0h", "-1h", "1.5h", "4H", " 4h", "h4"])
def test_timeframe_to_ms_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        timeframe_to_ms(bad)


def test_date_to_ms_string_is_utc_midnight():
    assert date_to_ms("2021-01-01") == 1609459200000


def test_date_to_ms_accepts_date_object():
    assert date_to_ms(dt.date(2021, 1, 2)) == 1609459200000 + 86_400_000


# ---------- fetch_ohlcv_range ----------

def test_fetch_returns_expected_columns_and_dtypes():
    ex = FakeExchange(hourly(3))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 3 * H, current_ms=T0 + 10 * H)
    assert list(df.columns) == COLUMNS
    assert df["timestamp"].dtype == "int64"
    for col in COLUMNS[1:]:
        assert df[col].dtype == "float64"
    assert ts_list(df) == [T0, T0 + H, T0 + 2 * H]
    # the values arrived undistorted: the second candle = candle(T0+H, 101)
    assert df.iloc[1].tolist() == [T0 + H, 101.0, 103.0, 99.0, 102.0, 10.0]


def test_fetch_paginates_by_limit():
    # 10 candles, 3 per page: pages 0-2, 3-5, 6-8, 9 -> exactly 4 requests
    ex = FakeExchange(hourly(10))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 10 * H,
                           current_ms=T0 + 100 * H, limit=3)
    assert ts_list(df) == [T0 + i * H for i in range(10)]
    assert [c["since"] for c in ex.calls] == [T0, T0 + 3 * H, T0 + 6 * H, T0 + 9 * H]
    assert all(c["limit"] == 3 for c in ex.calls)


def test_fetch_limit_one_gets_everything_without_duplicates():
    ex = FakeExchange(hourly(4))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 4 * H,
                           current_ms=T0 + 100 * H, limit=1)
    assert ts_list(df) == [T0 + i * H for i in range(4)]
    assert len(ex.calls) == 4


def test_fetch_until_is_exclusive():
    # a candle that opened exactly at until_ms is not included in the result
    ex = FakeExchange(hourly(10))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 5 * H, current_ms=T0 + 100 * H)
    assert ts_list(df) == [T0 + i * H for i in range(5)]


def test_fetch_since_is_inclusive():
    ex = FakeExchange(hourly(10))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0 + 3 * H, T0 + 6 * H, current_ms=T0 + 100 * H)
    assert ts_list(df) == [T0 + 3 * H, T0 + 4 * H, T0 + 5 * H]


def test_fetch_until_is_exclusive_across_page_boundary():
    # until coincides with the page boundary (limit=2, until after the 4th candle)
    ex = FakeExchange(hourly(10))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 4 * H,
                           current_ms=T0 + 100 * H, limit=2)
    assert ts_list(df) == [T0 + i * H for i in range(4)]


def test_fetch_candle_closing_exactly_now_is_closed():
    # candle #6 opened at T0+6h and closes exactly at T0+7h == current_ms -> closed
    ex = FakeExchange(hourly(10))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 10 * H, current_ms=T0 + 7 * H)
    assert ts_list(df)[-1] == T0 + 6 * H
    assert len(df) == 7


def test_fetch_candle_one_ms_before_close_is_excluded():
    ex = FakeExchange(hourly(10))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 10 * H, current_ms=T0 + 7 * H - 1)
    assert ts_list(df)[-1] == T0 + 5 * H
    assert len(df) == 6


def test_fetch_current_unclosed_candle_never_returned():
    # now it is the middle of the 5th candle: it is still forming
    ex = FakeExchange(hourly(10))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 10 * H, current_ms=T0 + 5 * H + 1800_000)
    assert T0 + 5 * H not in ts_list(df)
    assert len(df) == 5


def test_fetch_empty_response_returns_empty_frame_with_columns():
    ex = FakeExchange([])
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 10 * H, current_ms=T0 + 100 * H)
    assert df.empty
    assert list(df.columns) == COLUMNS
    assert len(ex.calls) == 1  # did not loop


def test_fetch_since_equals_until_makes_no_requests():
    ex = FakeExchange(hourly(5))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0, current_ms=T0 + 100 * H)
    assert df.empty
    assert ex.calls == []


def test_fetch_stops_when_exchange_returns_only_old_candles():
    # the exchange ignores since and always returns the same old candle: we must stop
    class StaleExchange:
        calls = 0

        def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
            StaleExchange.calls += 1
            if StaleExchange.calls > 50:
                raise AssertionError("looped")
            return [candle(T0 - 5 * H)]

    df = fetch_ohlcv_range(StaleExchange(), "BTC/USDT", "1h", T0, T0 + 10 * H,
                           current_ms=T0 + 100 * H)
    assert df.empty
    assert StaleExchange.calls <= 2


def test_fetch_stops_when_exchange_data_ends_before_until():
    # there are only 3 candles of data, and the period asks for 100: we stop
    ex = FakeExchange(hourly(3))
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 100 * H,
                           current_ms=T0 + 200 * H, limit=2)
    assert len(df) == 3
    assert len(ex.calls) <= 3


def test_fetch_passes_symbol_and_timeframe_to_exchange():
    ex = FakeExchange(hourly(2))
    fetch_ohlcv_range(ex, "ETH/USDT", "1h", T0, T0 + 2 * H, current_ms=T0 + 100 * H)
    assert ex.calls[0]["symbol"] == "ETH/USDT"
    assert ex.calls[0]["timeframe"] == "1h"


@pytest.mark.parametrize("error_cls", [ccxt.NetworkError, ccxt.RequestTimeout, ccxt.ExchangeNotAvailable])
def test_fetch_retries_network_errors_then_succeeds(error_cls):
    ex = FlakyExchange(hourly(3), error_cls("boom"), fail_times=2)
    sleeps = []
    df = fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 3 * H,
                           current_ms=T0 + 100 * H, retries=3, sleep=sleeps.append)
    assert len(df) == 3
    assert len(sleeps) == 2  # two failures -> two pauses


def test_fetch_gives_up_after_retries_and_raises():
    ex = FlakyExchange(hourly(3), ccxt.NetworkError("boom"), fail_times=100)
    sleeps = []
    with pytest.raises(ccxt.NetworkError):
        fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 3 * H,
                          current_ms=T0 + 100 * H, retries=3, sleep=sleeps.append)
    assert len(sleeps) == 3  # 3 retries -> 3 pauses
    assert len(ex.calls) == 4  # the first attempt + 3 retries


def test_fetch_retries_zero_means_single_attempt():
    ex = FlakyExchange(hourly(3), ccxt.RequestTimeout("boom"), fail_times=100)
    with pytest.raises(ccxt.RequestTimeout):
        fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 3 * H,
                          current_ms=T0 + 100 * H, retries=0, sleep=NO_SLEEP)
    assert len(ex.calls) == 1


@pytest.mark.parametrize("error", [ValueError("bad"), ccxt.BadSymbol("no such pair")])
def test_fetch_does_not_retry_other_errors(error):
    ex = FlakyExchange(hourly(3), error, fail_times=100)
    sleeps = []
    with pytest.raises(type(error)):
        fetch_ohlcv_range(ex, "BTC/USDT", "1h", T0, T0 + 3 * H,
                          current_ms=T0 + 100 * H, retries=3, sleep=sleeps.append)
    assert len(ex.calls) == 1
    assert sleeps == []


def test_fetch_rejects_bad_timeframe():
    with pytest.raises(ValueError):
        fetch_ohlcv_range(FakeExchange([]), "BTC/USDT", "7x", T0, T0 + H, current_ms=T0 + 5 * H)


# ---------- clean_candles ----------

def make_df(rows):
    return pd.DataFrame(rows, columns=COLUMNS)


def test_clean_sorts_by_timestamp():
    df = make_df([candle(T0 + 2 * H), candle(T0), candle(T0 + H)])
    out = clean_candles(df)
    assert ts_list(out) == [T0, T0 + H, T0 + 2 * H]
    assert out.index.tolist() == [0, 1, 2]


def test_clean_keeps_last_of_duplicates():
    df = make_df([candle(T0, 100.0), candle(T0 + H, 200.0), candle(T0, 300.0)])
    out = clean_candles(df)
    assert ts_list(out) == [T0, T0 + H]
    assert out.loc[out["timestamp"] == T0, "open"].item() == 300.0


def test_clean_drops_rows_with_nan():
    bad = candle(T0 + H)
    bad[4] = float("nan")
    out = clean_candles(make_df([candle(T0), bad, candle(T0 + 2 * H)]))
    assert ts_list(out) == [T0, T0 + 2 * H]
    assert out.index.tolist() == [0, 1]


def test_clean_empty_frame_stays_empty():
    out = clean_candles(make_df([]))
    assert out.empty
    assert list(out.columns) == COLUMNS


def test_clean_does_not_change_clean_data():
    df = make_df(hourly(4))
    out = clean_candles(df)
    assert out.equals(df)


# ---------- find_gaps ----------

def test_find_gaps_none_for_continuous_data():
    assert find_gaps(make_df(hourly(5)), "1h") == []


def test_find_gaps_reports_first_missing_ts_and_count():
    # candles 0,1,4,5,7 exist -> 2,3 (2 pieces) and 6 (1 piece) are missing
    idx = [0, 1, 4, 5, 7]
    df = make_df([candle(T0 + i * H) for i in idx])
    assert find_gaps(df, "1h") == [(T0 + 2 * H, 2), (T0 + 6 * H, 1)]


def test_find_gaps_empty_and_single_candle():
    assert find_gaps(make_df([]), "1h") == []
    assert find_gaps(make_df([candle(T0)]), "1h") == []


def test_find_gaps_uses_timeframe_step():
    # a 2-hour step at timeframe 1h = one missing candle, at 2h = no gaps
    df = make_df([candle(T0), candle(T0 + 2 * H)])
    assert find_gaps(df, "1h") == [(T0 + H, 1)]
    assert find_gaps(df, "2h") == []


# ---------- cache_path / read_cache / write_cache ----------

def test_cache_path_layout(tmp_path):
    p = cache_path("bybit", "BTC/USDT", "4h", tmp_path)
    assert p == tmp_path / "bybit" / "4h" / "BTC-USDT.csv"


def test_read_cache_missing_file_gives_empty_frame_with_columns(tmp_path):
    df = read_cache(tmp_path / "nope" / "x.csv")
    assert df.empty
    assert list(df.columns) == COLUMNS


def test_write_cache_creates_folders_and_roundtrips(tmp_path):
    path = tmp_path / "a" / "b" / "x.csv"
    df = make_df(hourly(5))
    df["open"] = df["open"] + 0.123456789  # fractional numbers must not lose precision
    df = df.astype({"timestamp": "int64"})
    write_cache(df, path)
    assert path.exists()
    back = read_cache(path)
    assert list(back.columns) == COLUMNS
    assert back["timestamp"].dtype == "int64"
    pd.testing.assert_frame_equal(back, df, check_dtype=False)
    assert not path.with_suffix(".tmp").exists()  # the temporary file is removed


# ---------- update_cache ----------

def run_update(ex, tmp_path, current_ms, start="2021-01-01", end=None, tf="1h", symbol="BTC/USDT"):
    return update_cache(ex, "fakex", symbol, tf, start, end,
                        data_dir=tmp_path, current_ms=current_ms, sleep=NO_SLEEP)


def test_update_cache_empty_cache_downloads_and_saves(tmp_path):
    ex = FakeExchange(hourly(10))
    stats = run_update(ex, tmp_path, T0 + 10 * H)
    assert set(stats) >= {"rows", "new_rows", "first", "last", "gaps", "path", "symbol", "timeframe"}
    assert stats["rows"] == 10
    assert stats["new_rows"] == 10
    assert stats["first"].startswith("2021-01-01 00:00")
    assert stats["last"].startswith("2021-01-01 09:00")
    assert stats["gaps"] == []
    assert stats["symbol"] == "BTC/USDT"
    assert stats["timeframe"] == "1h"
    assert Path(stats["path"]) == tmp_path / "fakex" / "1h" / "BTC-USDT.csv"
    assert Path(stats["path"]).exists()
    assert len(read_cache(stats["path"])) == 10


def test_update_cache_excludes_unclosed_candle(tmp_path):
    # current_ms is in the middle of the 10th candle (index 9): only 0..8 get into the cache
    ex = FakeExchange(hourly(12))
    stats = run_update(ex, tmp_path, T0 + 9 * H + 600_000)
    assert stats["rows"] == 9


def test_update_cache_rerun_without_new_data_adds_nothing(tmp_path):
    ex = FakeExchange(hourly(10))
    run_update(ex, tmp_path, T0 + 10 * H)
    stats = run_update(ex, tmp_path, T0 + 10 * H)
    assert stats["new_rows"] == 0
    assert stats["rows"] == 10
    saved = read_cache(stats["path"])
    assert saved["timestamp"].is_unique
    assert len(saved) == 10


def test_update_cache_downloads_only_the_tail(tmp_path):
    ex = FakeExchange(hourly(20))
    run_update(ex, tmp_path, T0 + 10 * H)
    ex.calls.clear()
    stats = run_update(ex, tmp_path, T0 + 13 * H)  # time moved 3 candles forward
    assert stats["new_rows"] == 3
    assert stats["rows"] == 13
    assert ex.calls, "a request for new candles must be made"
    # the last saved candle = T0+9h, requests start after it
    assert all(c["since"] >= T0 + 10 * H for c in ex.calls)
    saved = read_cache(stats["path"])
    assert ts_list(saved) == [T0 + i * H for i in range(13)]


def test_update_cache_old_data_survives_and_values_are_kept(tmp_path):
    ex = FakeExchange(hourly(20))
    run_update(ex, tmp_path, T0 + 5 * H)
    run_update(ex, tmp_path, T0 + 8 * H)
    saved = read_cache(cache_path("fakex", "BTC/USDT", "1h", tmp_path))
    assert saved["open"].tolist() == [100.0 + i for i in range(8)]


def test_update_cache_start_before_first_cached_candle_no_duplicates(tmp_path):
    # the exchange has no data before T0+5h, the config start is earlier
    ex = FakeExchange(hourly(10, start=T0 + 5 * H))
    first = run_update(ex, tmp_path, T0 + 15 * H)
    assert first["rows"] == 10
    again = run_update(ex, tmp_path, T0 + 15 * H)
    assert again["new_rows"] == 0
    assert again["rows"] == 10
    saved = read_cache(again["path"])
    assert saved["timestamp"].is_unique
    assert ts_list(saved)[0] == T0 + 5 * H


def test_update_cache_fills_head_when_start_moves_earlier(tmp_path):
    ex = FakeExchange(hourly(10))
    run_update(ex, tmp_path, T0 + 10 * H, start="2021-01-01")
    # the cache already exists from T0; extend the period back by the previous day
    ex2 = FakeExchange(hourly(34, start=T0 - 24 * H))
    stats = run_update(ex2, tmp_path, T0 + 10 * H, start="2020-12-31")
    assert stats["rows"] == 34
    assert stats["new_rows"] == 24
    saved = read_cache(stats["path"])
    assert saved["timestamp"].is_unique
    assert saved["timestamp"].is_monotonic_increasing


def test_update_cache_explicit_end_is_exclusive(tmp_path):
    ex = FakeExchange(hourly(48))
    stats = run_update(ex, tmp_path, T0 + 1000 * H, end="2021-01-02")
    assert stats["rows"] == 24
    assert stats["last"].startswith("2021-01-01 23:00")


def test_update_cache_reports_gaps(tmp_path):
    candles = [c for i, c in enumerate(hourly(10)) if i not in (3, 4)]
    ex = FakeExchange(candles)
    stats = run_update(ex, tmp_path, T0 + 10 * H)
    assert stats["rows"] == 8
    assert stats["gaps"] == [(T0 + 3 * H, 2)]


def test_update_cache_empty_exchange_does_not_crash(tmp_path):
    stats = run_update(FakeExchange([]), tmp_path, T0 + 10 * H)
    assert stats["rows"] == 0
    assert stats["new_rows"] == 0
    assert stats["first"] is None and stats["last"] is None
    assert stats["gaps"] == []


def test_update_cache_pairs_do_not_mix(tmp_path):
    ex = FakeExchange(hourly(5))
    a = run_update(ex, tmp_path, T0 + 5 * H, symbol="BTC/USDT")
    b = run_update(ex, tmp_path, T0 + 5 * H, symbol="ETH/USDT")
    assert a["path"] != b["path"]
    assert b["new_rows"] == 5


def test_update_cache_network_error_propagates_and_keeps_old_cache(tmp_path):
    good = FakeExchange(hourly(10))
    run_update(good, tmp_path, T0 + 5 * H)
    path = cache_path("fakex", "BTC/USDT", "1h", tmp_path)
    before = path.read_text()
    bad = FlakyExchange(hourly(10), ccxt.NetworkError("down"), fail_times=100)
    with pytest.raises(ccxt.NetworkError):
        run_update(bad, tmp_path, T0 + 10 * H)
    assert path.read_text() == before  # the cache is not spoiled


# ---------- load_candles ----------

def test_load_candles_missing_file_hints_download_command(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m bot download"):
        load_candles("fakex", "BTC/USDT", "4h", data_dir=tmp_path)


def daily_cache(tmp_path, n=5):
    rows = [candle(T0 + i * 86_400_000, 100.0 + i) for i in range(n)]
    write_cache(make_df(rows), cache_path("fakex", "BTC/USDT", "1d", tmp_path))


def test_load_candles_returns_utc_datetime_index_named_time(tmp_path):
    daily_cache(tmp_path)
    df = load_candles("fakex", "BTC/USDT", "1d", data_dir=tmp_path)
    assert isinstance(df.index, pd.DatetimeIndex)
    assert str(df.index.tz) == "UTC"
    assert df.index.name == "time"
    assert df.index[0] == pd.Timestamp("2021-01-01", tz="UTC")  # candle open time
    assert len(df) == 5
    assert df["open"].tolist() == [100.0, 101.0, 102.0, 103.0, 104.0]


def test_load_candles_filters_half_open_period(tmp_path):
    daily_cache(tmp_path)
    df = load_candles("fakex", "BTC/USDT", "1d", "2021-01-02", "2021-01-04", data_dir=tmp_path)
    # Jan 2 and 3; Jan 4 (exactly end) is not included
    assert df.index.tolist() == [pd.Timestamp("2021-01-02", tz="UTC"), pd.Timestamp("2021-01-03", tz="UTC")]


def test_load_candles_only_start_or_only_end(tmp_path):
    daily_cache(tmp_path)
    assert len(load_candles("fakex", "BTC/USDT", "1d", start="2021-01-04", data_dir=tmp_path)) == 2
    assert len(load_candles("fakex", "BTC/USDT", "1d", end="2021-01-03", data_dir=tmp_path)) == 2


def test_load_candles_period_outside_data_gives_empty_frame(tmp_path):
    daily_cache(tmp_path)
    df = load_candles("fakex", "BTC/USDT", "1d", "2030-01-01", "2030-02-01", data_dir=tmp_path)
    assert df.empty
    assert list(df.columns) == COLUMNS
