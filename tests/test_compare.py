"""Tests of bot/compare.py: bot-vs-backtest comparison. No network, the data is small and hand-made."""

import csv

import pandas as pd
import pytest

from bot.compare import compare_bot, execution, expected_trades, format_report, match_trades
from bot.data import cache_path, write_cache

H4 = pd.Timedelta(hours=4)
T0 = pd.Timestamp("2026-11-20 00:00", tz="UTC")


def ts(text):
    return pd.Timestamp(text, tz="UTC")


def sig(values, tf_step=H4, start=T0):
    idx = [start + i * tf_step for i in range(len(values))]
    return pd.Series(values, index=pd.DatetimeIndex(idx))


def tr(side, candle, time=None, price=10.0, amount=1.0, fee=0.01, pair="p"):
    return {"side": side, "signal_candle": candle, "time": time or candle + ":05",
            "price": str(price), "amount": str(amount), "fee": str(fee), "pair": pair}


# ---------- expected_trades ----------

def test_expected_trades_buy_and_sell_on_signal_change():
    s = sig([0, 1, 1, 0])
    res = expected_trades(s, "4h", T0 + H4, T0 + 4 * H4)
    assert res == [(T0 + H4, "buy"), (T0 + 3 * H4, "sell")]


def test_expected_trades_signal_one_on_first_candle_is_buy():
    s = sig([1, 1, 0])
    res = expected_trades(s, "4h", T0 + H4, T0 + 3 * H4)
    assert res == [(T0, "buy"), (T0 + 2 * H4, "sell")]


def test_expected_trades_initial_position_suppresses_buy_and_allows_sell():
    s = sig([1, 1, 0])
    assert expected_trades(s, "4h", T0 + H4, T0 + 3 * H4, initial=1) == [(T0 + 2 * H4, "sell")]


def test_expected_trades_initial_one_and_signal_zero_gives_sell_first():
    s = sig([0, 0])
    assert expected_trades(s, "4h", T0 + H4, T0 + 2 * H4, initial=1) == [(T0, "sell")]


def test_expected_trades_empty_signals():
    s = pd.Series([], index=pd.DatetimeIndex([], tz="UTC"), dtype=int)
    assert expected_trades(s, "4h", T0, T0 + 10 * H4) == []


def test_expected_trades_end_boundary_is_inclusive():
    s = sig([0, 1])  # candle 1 closes at T0+8h
    assert expected_trades(s, "4h", T0, T0 + 2 * H4) == [(T0 + H4, "buy")]
    assert expected_trades(s, "4h", T0, T0 + 2 * H4 - pd.Timedelta(seconds=1)) == []


def test_expected_trades_candle_closed_exactly_one_step_before_start_is_excluded():
    s = sig([1, 0])
    # candle 0 closed at T0+4h = start - 4h: it is no longer "the last closed"; candle 1 (signal 0) changes nothing
    assert expected_trades(s, "4h", T0 + 2 * H4, T0 + 3 * H4) == []
    # and if start is a second earlier, candle 0 is still included
    res = expected_trades(s, "4h", T0 + 2 * H4 - pd.Timedelta(seconds=1), T0 + 3 * H4)
    assert res == [(T0, "buy"), (T0 + H4, "sell")]


def test_expected_trades_other_timeframe():
    h1 = pd.Timedelta(hours=1)
    s = sig([0, 1, 0], tf_step=h1)
    assert expected_trades(s, "1h", T0, T0 + 3 * h1) == [(T0 + h1, "buy"), (T0 + 2 * h1, "sell")]


@pytest.mark.parametrize("bad", [2, -1, None])
def test_expected_trades_bad_initial_raises(bad):
    with pytest.raises(ValueError):
        expected_trades(sig([0, 1]), "4h", T0, T0 + 2 * H4, initial=bad)


# ---------- match_trades ----------

def test_match_exact():
    exp = [(T0, "buy")]
    rows = match_trades(exp, [tr("buy", "2026-11-20 00:00")], "4h")
    assert len(rows) == 1
    assert rows[0]["status"] == "matched" and rows[0]["late"] == 0
    assert rows[0]["expected_candle"] == T0 and rows[0]["side"] == "buy"


def test_match_late_by_two_candles():
    rows = match_trades([(T0, "buy")], [tr("buy", "2026-11-20 08:00")], "4h")
    assert rows[0]["status"] == "late" and rows[0]["late"] == 2
    assert rows[0]["trade"]["signal_candle"] == "2026-11-20 08:00"


def test_match_missed_buy():
    rows = match_trades([(T0, "buy")], [], "4h")
    assert len(rows) == 1
    assert rows[0]["status"] == "missed" and rows[0]["trade"] is None


def test_match_extra_trade():
    rows = match_trades([], [tr("sell", "2026-11-20 04:00")], "4h")
    assert len(rows) == 1
    assert rows[0]["status"] == "extra" and rows[0]["expected_candle"] is None
    assert rows[0]["trade"] is not None


def test_match_wrong_side_not_counted():
    rows = match_trades([(T0, "buy")], [tr("sell", "2026-11-20 00:00")], "4h")
    statuses = sorted(r["status"] for r in rows)
    assert statuses == ["extra", "missed"]


def test_match_trade_not_before_expected_candle():
    # a bot trade earlier than the expected candle does not fit
    rows = match_trades([(T0 + H4, "buy")], [tr("buy", "2026-11-20 00:00")], "4h")
    assert sorted(r["status"] for r in rows) == ["extra", "missed"]


def test_match_trade_after_next_expected_not_counted_to_previous():
    exp = [(T0, "buy"), (T0 + 2 * H4, "sell")]
    rows = match_trades(exp, [tr("buy", "2026-11-20 08:00")], "4h")
    # a buy on the candle of the next expected trade is not counted for the first buy
    st = [r["status"] for r in rows]
    assert st.count("missed") == 2 and st.count("extra") == 1


def test_match_each_actual_used_once():
    rows = match_trades([(T0, "buy")],
                        [tr("buy", "2026-11-20 00:00"), tr("buy", "2026-11-20 04:00")], "4h")
    assert [r["status"] for r in rows] == ["matched", "extra"]


def test_match_full_cycle():
    exp = [(T0, "buy"), (T0 + 2 * H4, "sell")]
    act = [tr("buy", "2026-11-20 00:00"), tr("sell", "2026-11-20 12:00")]
    rows = match_trades(exp, act, "4h")
    assert [r["status"] for r in rows] == ["matched", "late"]
    assert rows[1]["late"] == 1


# ---------- execution ----------

def candles_df(opens):
    idx = pd.DatetimeIndex([T0 + i * H4 for i in range(len(opens))])
    return pd.DataFrame({"open": opens, "high": opens, "low": opens, "close": opens}, index=idx)


def test_execution_buy_adverse_fee_delay_value():
    c = candles_df([10.0, 11.0])
    t = tr("buy", "2026-11-20 00:00", time="2026-11-20 04:00:07", price=11.011, amount=10, fee=0.11011)
    e = execution(t, c, "4h")
    assert e["open"] == pytest.approx(11.0)
    assert e["adverse_pct"] == pytest.approx(0.1)
    assert e["fee_pct"] == pytest.approx(0.1)
    assert e["delay_s"] == pytest.approx(7)
    assert e["value"] == pytest.approx(110.11)


def test_execution_sell_adverse_sign():
    c = candles_df([10.0, 11.0])
    worse = execution(tr("sell", "2026-11-20 00:00", time="2026-11-20 04:00:01", price=10.989), c, "4h")
    better = execution(tr("sell", "2026-11-20 00:00", time="2026-11-20 04:00:01", price=11.011), c, "4h")
    assert worse["adverse_pct"] == pytest.approx(0.1)   # sold below the open - worse
    assert better["adverse_pct"] == pytest.approx(-0.1)


def test_execution_buy_below_open_is_negative():
    c = candles_df([10.0, 11.0])
    e = execution(tr("buy", "2026-11-20 00:00", time="2026-11-20 04:00:01", price=10.989), c, "4h")
    assert e["adverse_pct"] == pytest.approx(-0.1)


def test_execution_none_when_next_candle_missing():
    c = candles_df([10.0, 11.0])
    assert execution(tr("buy", "2026-11-20 04:00"), c, "4h") is None


# ---------- compare_bot ----------

PAIR_KEY = "t_ema|BTC/USDT|4h"
CLOSES = [10, 10, 11, 12, 11, 10, 10, 12]  # ema_cross 1/2 -> signals [0,0,1,1,0,0,0,1] (computed by hand)


def make_config():
    return {
        "exchange": {"id": "testex"},
        "quote_currency": "USDT",
        "backtest": {"fee_rate": 0.001, "slippage_rate": 0.0005},
        "strategies": [{"name": "ema_cross", "id": "t_ema", "params": {"fast": 1, "slow": 2}}],
    }


BOT = {"name": "b1", "capital_usdt": 1000,
       "pairs": [{"strategy": "t_ema", "symbol": "BTC/USDT", "timeframe": "4h"}]}


def write_candles(data_dir, closes=CLOSES):
    opens = [closes[0]] + closes[:-1]
    df = pd.DataFrame({
        "timestamp": [int((T0 + i * H4).timestamp() * 1000) for i in range(len(closes))],
        "open": [float(o) for o in opens], "high": [float(max(o, c)) for o, c in zip(opens, closes)],
        "low": [float(min(o, c)) for o, c in zip(opens, closes)],
        "close": [float(c) for c in closes], "volume": [1.0] * len(closes),
    })
    write_cache(df, cache_path("testex", "BTC/USDT", "4h", data_dir))


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


TRADE_FIELDS = ["time", "pair", "side", "signal_candle", "price", "amount", "fee"]


def every_5min(first, last):
    """Bot steps without pauses: a real bot writes a row to equity.csv at every step."""
    times = [f"{t:%Y-%m-%d %H:%M:%S}" for t in pd.date_range(ts(first), ts(last), freq="5min")]
    return times if times[-1] == last else times + [last]


def write_logs(log_dir, trades, equity_times, positions=None):
    d = log_dir / "demo" / "b1"
    write_csv(d / "trades.csv", [{**{k: t[k] for k in TRADE_FIELDS}} for t in trades], TRADE_FIELDS)
    write_csv(d / "equity.csv", [{"time": x, "equity": 1000, "positions": (positions or {}).get(x, "{}")}
                                 for x in equity_times], ["time", "equity", "positions"])


def buy_t2():
    return tr("buy", "2026-11-20 08:00", time="2026-11-20 12:00:05", price=11.011, amount=10,
              fee=0.11011, pair=PAIR_KEY)


def sell_t4():
    return tr("sell", "2026-11-20 16:00", time="2026-11-20 20:00:03", price=10.989, amount=10,
              fee=0.10989, pair=PAIR_KEY)


def run(tmp_path, trades, equity_times, *, continuous=True, positions=None, **kw):
    """equity_times = [first step, last step]; continuous=True - the bot ran without pauses (a step every 5 minutes),
    False - steps only at the given moments (pauses between them)."""
    data = tmp_path / "data"
    write_candles(data, kw.pop("closes", CLOSES))
    times = every_5min(equity_times[0], equity_times[-1]) if continuous and len(equity_times) == 2 else equity_times
    write_logs(tmp_path / "logs", trades, times, positions)
    return compare_bot(make_config(), BOT, "demo", log_dir=tmp_path / "logs", data_dir=data, **kw)


def test_compare_bot_no_logs_gives_note(tmp_path):
    res = compare_bot(make_config(), BOT, "demo", log_dir=tmp_path / "logs", data_dir=tmp_path / "data")
    assert isinstance(res["note"], str) and res["note"]
    assert res["pairs"] == {}


def test_compare_bot_matching_trades_and_extra_cost(tmp_path):
    res = run(tmp_path, [buy_t2(), sell_t4()], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"])
    assert res["note"] is None
    rows = res["pairs"][PAIR_KEY]["rows"]
    assert [r["status"] for r in rows] == ["matched", "matched"]
    assert [r["signal_ok"] for r in rows] == [True, True]
    assert res["start"] == ts("2026-11-20 09:00") and res["end"] == ts("2026-11-20 20:00:03")
    # buy: 110.11 * (0.1 + 0.1 - 0.15)/100 = 0.055055; sell: 109.89 * 0.05/100 = 0.054945
    assert res["pairs"][PAIR_KEY]["extra_cost"] == pytest.approx(0.11)
    assert res["pairs"][PAIR_KEY]["stale"] is False


def test_compare_bot_signal_not_ok_when_backtest_signal_differs(tmp_path):
    bad_buy = tr("buy", "2026-11-20 16:00", time="2026-11-20 20:00:03", price=11.0, amount=1,
                 fee=0.01, pair=PAIR_KEY)  # on the 16:00 candle the backtest signal is 0
    res = run(tmp_path, [bad_buy], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"])
    rows = res["pairs"][PAIR_KEY]["rows"]
    extra = [r for r in rows if r["status"] == "extra"]
    assert len(extra) == 1 and extra[0]["signal_ok"] is False
    assert any(r["status"] == "missed" for r in rows)


def test_compare_bot_missed_trade(tmp_path):
    res = run(tmp_path, [sell_t4()], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"])
    rows = res["pairs"][PAIR_KEY]["rows"]
    st = [(r["side"], r["status"]) for r in rows]
    assert ("buy", "missed") in st


def test_compare_bot_stale_cache_flag(tmp_path):
    # the cache ends with the 16:00 candle, and the log goes up to 11-21 00:00 (= the last candle + 2 steps)
    res = run(tmp_path, [buy_t2()], ["2026-11-20 09:00:00", "2026-11-21 00:00:00"], closes=CLOSES[:5])
    assert res["pairs"][PAIR_KEY]["stale"] is True


def test_compare_bot_not_stale_just_below_threshold(tmp_path):
    res = run(tmp_path, [buy_t2()], ["2026-11-20 09:00:00", "2026-11-20 23:59:59"], closes=CLOSES[:5])
    assert res["pairs"][PAIR_KEY]["stale"] is False


def test_compare_bot_since_uses_last_trade_before_since_as_initial(tmp_path):
    res = run(tmp_path, [buy_t2(), sell_t4()], ["2026-11-20 12:00:00", "2026-11-20 20:00:03"],
              since="2026-11-20 13:00")
    rows = res["pairs"][PAIR_KEY]["rows"]
    # position at since = 1 (bought before since), we do not expect a buy again and do not count its trade
    assert [(r["side"], r["status"]) for r in rows] == [("sell", "matched")]
    assert res["start"] == ts("2026-11-20 13:00")


def test_compare_bot_pause_hides_flips_inside_it(tmp_path):
    # the bot ran at 09:00 and again from 20:00:03: the 08:00 (buy) and 12:00 candles closed during the pause - the bot did not see them.
    # At the 20:00:03 step it sees only the 16:00 candle (signal 0) - no own coins, no trades expected.
    res = run(tmp_path, [], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"], continuous=False)
    rows = res["pairs"][PAIR_KEY]["rows"]
    assert rows == []
    assert res["pauses"] == [(ts("2026-11-20 09:00"), ts("2026-11-20 20:00:03"))]
    text = "\n".join(format_report("b1", res, make_config()))
    assert "the bot was not running" in text and "MISSED" not in text


def test_compare_bot_without_pause_expects_flip(tmp_path):
    # the same period, but without a pause: the bot was obliged to make the buy on the 08:00 candle
    res = run(tmp_path, [], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"])
    st = [(r["side"], r["status"]) for r in res["pairs"][PAIR_KEY]["rows"]]
    assert ("buy", "missed") in st
    assert res["pauses"] == []


def test_compare_bot_freshest_candle_not_expected_without_trade(tmp_path):
    # the last step 3 s after the 16:00 candle closed: the exchange may not have returned it yet - we do not expect a sell
    res = run(tmp_path, [buy_t2()], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"])
    st = [(r["side"], r["status"]) for r in res["pairs"][PAIR_KEY]["rows"]]
    assert st == [("buy", "matched")]


def test_compare_bot_initial_position_from_equity_positions(tmp_path):
    # there are no trades in the log before since, but equity.csv has its own BTC position -> we expect a sell, not a buy
    first = "2026-11-20 12:00:00"
    res = run(tmp_path, [sell_t4()], [first, "2026-11-20 20:00:03"], since="2026-11-20 13:00",
              positions={x: '{"BTC": 10.0}' for x in every_5min(first, "2026-11-20 12:55:00")})
    assert [(r["side"], r["status"]) for r in res["pairs"][PAIR_KEY]["rows"]] == [("sell", "matched")]


def test_compare_bot_late_trade_reports_price_vs_expected_candle(tmp_path):
    # the backtest would have bought at the 12:00 open (= 11), the bot bought on a later candle at 12.012
    late_buy = tr("buy", "2026-11-20 12:00", time="2026-11-20 16:00:05", price=12.012, amount=1,
                  fee=0.012, pair=PAIR_KEY)
    res = run(tmp_path, [late_buy], ["2026-11-20 09:00:00", "2026-11-20 16:30:00"])
    row = res["pairs"][PAIR_KEY]["rows"][0]
    assert row["status"] == "late" and row["late"] == 1
    assert row["late_pct"] == pytest.approx((12.012 / 11 - 1) * 100)


def test_read_rows_skips_partial_last_line(tmp_path):
    from bot.compare import read_rows
    p = tmp_path / "trades.csv"
    p.write_text("time,side,price\n2026-11-20 12:00:05,buy,11\n2026-11-20 1", encoding="utf-8")
    rows = read_rows(p)
    assert len(rows) == 1 and rows[0]["side"] == "buy"


# ---------- format_report ----------

def test_format_report_note_does_not_crash():
    res = {"pairs": {}, "start": None, "end": None, "note": "the bot has not run yet"}
    lines = format_report("b1", res, make_config())
    assert any("the bot has not run yet" in x for x in lines)


def test_format_report_normal_and_missed(tmp_path):
    res = run(tmp_path, [sell_t4()], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"])
    text = "\n".join(format_report("b1", res, make_config()))
    assert "MISSED" in text
    assert "b1" in text


def test_format_report_normal_without_problems(tmp_path):
    res = run(tmp_path, [buy_t2(), sell_t4()], ["2026-11-20 09:00:00", "2026-11-20 20:00:03"])
    text = "\n".join(format_report("b1", res, make_config()))
    assert "MISSED" not in text and "⚠" not in text


def test_format_report_stale_warning(tmp_path):
    res = run(tmp_path, [buy_t2()], ["2026-11-20 09:00:00", "2026-11-21 00:00:00"], closes=CLOSES[:5])
    text = "\n".join(format_report("b1", res, make_config()))
    assert "⚠ the candle cache is older than the logs" in text


# ---------- command ----------

def test_compare_command_is_registered():
    from bot.__main__ import COMMANDS, cmd_compare
    assert COMMANDS["compare"] is cmd_compare
