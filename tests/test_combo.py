"""Tests of bot/combo.py: daily returns, Sharpe, drawdown, comparison with the champion, journal."""

import csv

import numpy as np
import pandas as pd
import pytest

from bot import combo
from bot.combo import (
    COMBO_FIELDS,
    average_returns,
    compare,
    daily_returns,
    is_candidate,
    max_drawdown_pct,
    save_combo,
    sharpe,
)

SQ = np.sqrt(365)


def days(values, start="2021-01-01"):
    """A series of daily values with a UTC index."""
    idx = pd.date_range(start, periods=len(values), freq="1D", tz="UTC")
    return pd.Series(values, index=idx, dtype=float)


# ---------- daily_returns ----------

def test_daily_returns_takes_last_value_of_each_day_on_4h_curve():
    idx = pd.date_range("2021-01-01", periods=12, freq="4h", tz="UTC")
    eq = pd.Series([100, 101, 102, 103, 104, 110,   # day 1: last = 110
                    111, 112, 113, 114, 115, 132], index=idx, dtype=float)  # day 2: 132
    r = daily_returns(eq)
    assert len(r) == 1
    assert r.iloc[0] == pytest.approx(132 / 110 - 1)
    assert r.index[0] == pd.Timestamp("2021-01-02", tz="UTC")


def test_daily_returns_three_days_daily_curve():
    r = daily_returns(days([100, 110, 99]))
    assert list(r.values) == pytest.approx([0.10, -0.10])


def test_daily_returns_drops_empty_days():
    # the day 2021-01-02 is missing: the return is computed between 01-01 and 01-03, not NaN/0
    idx = pd.to_datetime(["2021-01-01", "2021-01-03", "2021-01-04"], utc=True)
    r = daily_returns(pd.Series([100.0, 120.0, 108.0], index=idx))
    assert list(r.values) == pytest.approx([0.2, -0.1])
    assert not r.isna().any()


def test_daily_returns_two_points_gives_one_value():
    assert len(daily_returns(days([100, 105]))) == 1


@pytest.mark.parametrize("n", [0, 1])
def test_daily_returns_less_than_two_points_raises(n):
    with pytest.raises(ValueError):
        daily_returns(days([100.0] * n))


# ---------- sharpe ----------

def test_sharpe_matches_manual_value():
    # mean 0.02, std(ddof=1) = 0.01*sqrt(2)
    assert sharpe(days([0.01, 0.03])) == pytest.approx(0.02 / (0.01 * np.sqrt(2)) * SQ)


def test_sharpe_uses_sample_std_ddof1():
    r = days([0.01, 0.02, 0.03])  # mean .02, std ddof1 = .01
    assert sharpe(r) == pytest.approx(2 * SQ)


def test_sharpe_negative_mean_is_negative():
    assert sharpe(days([-0.01, -0.03])) < 0


def test_sharpe_degenerate_inputs_give_zero():
    assert sharpe(days([])) == 0.0
    assert sharpe(days([0.05])) == 0.0
    assert sharpe(days([0.01, 0.01, 0.01])) == 0.0  # std = 0
    assert sharpe(days([0.0, 0.0])) == 0.0


# ---------- max_drawdown_pct ----------

def test_max_drawdown_manual():
    # curve 1, 1.1, 0.55, 0.66 -> drawdown 0.55/1.1 - 1 = -50%
    assert max_drawdown_pct(days([0.1, -0.5, 0.2])) == pytest.approx(-50.0)


def test_max_drawdown_includes_initial_point():
    # a fall from the very start: curve 1, 0.9 -> -10%
    assert max_drawdown_pct(days([-0.1])) == pytest.approx(-10.0)


def test_max_drawdown_zero_when_only_growth_or_empty():
    assert max_drawdown_pct(days([0.1, 0.2])) == 0.0
    assert max_drawdown_pct(days([])) == 0.0


def test_max_drawdown_picks_the_worst_of_several():
    # 1, 0.9 (-10%), 1.8 (peak), 1.08 (-40%), -> the worst is -40%
    assert max_drawdown_pct(days([-0.1, 1.0, -0.4])) == pytest.approx(-40.0)


# ---------- average_returns ----------

def test_average_returns_mean_on_common_days():
    a = days([0.02, 0.04, 0.06], start="2021-01-01")
    b = days([0.00, 0.02], start="2021-01-02")  # common days: 01-02, 01-03
    avg = average_returns([a, b])
    assert list(avg.index) == list(a.index[1:])
    assert list(avg.values) == pytest.approx([0.02, 0.04])


def test_average_returns_single_series_is_unchanged():
    a = days([0.01, -0.02, 0.03])
    assert list(average_returns([a]).values) == pytest.approx(list(a.values))


def test_average_returns_empty_list_raises():
    with pytest.raises(ValueError):
        average_returns([])


def test_average_returns_no_common_days_raises():
    with pytest.raises(ValueError):
        average_returns([days([0.1, 0.2], start="2021-01-01"), days([0.1, 0.2], start="2022-01-01")])


# ---------- compare ----------

A = [0.03, -0.01, 0.03, -0.01, 0.03, -0.01, 0.03, -0.01]
B = [0.03, 0.03, -0.01, -0.01, 0.03, 0.03, -0.01, -0.01]  # uncorrelated with A, same Sharpe


def test_compare_identical_series_corr_one_and_mix_equals_each():
    r = days([0.01, 0.03, -0.02, 0.02, 0.01, -0.01])
    res = compare(r, r.copy(), train_ratio=0.5)
    for part in ("full", "test"):
        m = res[part]
        assert m["corr"] == pytest.approx(1.0)
        assert m["mix_sharpe"] == pytest.approx(m["sharpe"])
        assert m["mix_sharpe"] == pytest.approx(m["champ_sharpe"])
        assert m["mix_max_dd_pct"] == pytest.approx(m["max_dd_pct"])


def test_compare_opposite_series_corr_minus_one_and_mix_is_zero():
    r = days([0.01, 0.03, -0.02, 0.02, 0.01, -0.01])
    res = compare(r, -r, train_ratio=0.5)
    for part in ("full", "test"):
        assert res[part]["corr"] == pytest.approx(-1.0)
        assert res[part]["mix_sharpe"] == 0.0
        assert res[part]["mix_max_dd_pct"] == 0.0


def test_compare_independent_equal_sharpe_mix_beats_each():
    champ, strat = days(A), days(B)
    res = compare(champ, strat, train_ratio=0.5)
    full = res["full"]
    assert full["corr"] == pytest.approx(0.0, abs=1e-9)
    assert full["sharpe"] == pytest.approx(full["champ_sharpe"])
    assert full["mix_sharpe"] > full["sharpe"]
    assert full["mix_sharpe"] > full["champ_sharpe"]
    assert res["test"]["mix_sharpe"] > res["test"]["champ_sharpe"]


def test_compare_metrics_match_manual_values():
    # champ = [0.01, 0.03], strat = [0.02, 0.02, ...] pick 4 days and check the mix by hand
    champ = days([0.01, 0.03, 0.01, 0.03])
    strat = days([0.03, 0.01, 0.03, 0.01])
    m = compare(champ, strat, train_ratio=0.5)["full"]
    # blend = 0.02 every day -> std 0 -> Sharpe 0; correlation -1
    assert m["mix_sharpe"] == 0.0
    assert m["corr"] == pytest.approx(-1.0)
    assert m["days"] == 4
    # Sharpe of each: mean .02, std ddof1 = 0.01*sqrt(4/3)
    assert m["sharpe"] == pytest.approx(0.02 / (0.01 * np.sqrt(4 / 3)) * SQ)
    assert m["champ_max_dd_pct"] == 0.0


def test_compare_split_index_and_test_dates():
    n = 10
    r = days(np.linspace(0.01, 0.02, n) * np.where(np.arange(n) % 2, -1, 1))
    res = compare(r, r.copy(), train_ratio=0.7)
    assert res["full"]["days"] == 10
    assert res["test"]["days"] == 3  # int(10*0.7)=7 -> days 7,8,9
    assert res["test"]["start"] == r.index[7]
    assert res["test"]["end"] == r.index[-1]
    assert res["full"]["start"] == r.index[0] and res["full"]["end"] == r.index[-1]


def test_compare_split_is_clamped_for_tiny_inputs():
    r = days([0.01, -0.02, 0.03])
    assert compare(r, r.copy(), train_ratio=0.99)["test"]["days"] == 2  # split = n-2 = 1
    assert compare(r, r.copy(), train_ratio=0.01)["test"]["days"] == 2  # split = max(0,1) = 1
    r5 = days([0.01, -0.02, 0.03, 0.01, -0.01])
    assert compare(r5, r5.copy(), train_ratio=0.01)["test"]["days"] == 4
    assert compare(r5, r5.copy(), train_ratio=0.99)["test"]["days"] == 2


def test_compare_uses_only_common_days_and_drops_nan():
    champ = days([0.01, 0.02, -0.01, 0.02, 0.01], start="2021-01-01")
    strat = days([0.01, np.nan, 0.02, -0.01, 0.01, 0.03], start="2020-12-31")
    # common days 01-01..01-05 -> strat's 01-02 = NaN drops out, 4 days remain
    res = compare(champ, strat, train_ratio=0.5)
    assert res["full"]["days"] == 4
    assert not any(pd.isna(v) for v in res["full"].values())


def test_compare_constant_series_corr_defaults_to_zero():
    champ = days([0.01, 0.01, 0.01, 0.01])
    strat = days([0.01, -0.02, 0.03, 0.0])
    res = compare(champ, strat, train_ratio=0.5)
    assert res["full"]["corr"] == 0.0
    assert res["full"]["champ_sharpe"] == 0.0


def test_compare_less_than_three_common_days_raises():
    with pytest.raises(ValueError):
        compare(days([0.01, 0.02]), days([0.01, 0.02]), train_ratio=0.5)
    with pytest.raises(ValueError):  # only 2 common days
        compare(days([0.01, 0.02, 0.03], start="2021-01-01"),
                days([0.01, 0.02, 0.03], start="2021-01-02"), train_ratio=0.5)


@pytest.mark.parametrize("ratio", [0, 1, -0.1, 1.5])
def test_compare_bad_train_ratio_raises(ratio):
    r = days([0.01, 0.02, -0.01, 0.01])
    with pytest.raises(ValueError):
        compare(r, r.copy(), train_ratio=ratio)


# ---------- is_candidate ----------

def make_result(sharpe_=1.0, corr=0.1, mix_full=2.0, champ_full=1.5, mix_test=2.0, champ_test=1.5):
    return {"full": {"sharpe": sharpe_, "corr": corr, "mix_sharpe": mix_full, "champ_sharpe": champ_full},
            "test": {"sharpe": 1.0, "corr": corr, "mix_sharpe": mix_test, "champ_sharpe": champ_test}}


def test_is_candidate_true_when_all_conditions_hold():
    assert is_candidate(make_result()) is True


def test_is_candidate_false_if_sharpe_not_positive():
    assert not is_candidate(make_result(sharpe_=0.0))
    assert not is_candidate(make_result(sharpe_=-0.5))


def test_is_candidate_false_if_corr_too_high_or_on_boundary():
    assert not is_candidate(make_result(corr=0.5))
    assert not is_candidate(make_result(corr=0.3))  # boundary: strictly less
    assert is_candidate(make_result(corr=0.2999))


def test_is_candidate_negative_corr_is_fine():
    assert is_candidate(make_result(corr=-0.8))


def test_is_candidate_false_if_full_mix_not_better():
    assert not is_candidate(make_result(mix_full=1.5, champ_full=1.5))  # equal -> no
    assert not is_candidate(make_result(mix_full=1.0, champ_full=1.5))


def test_is_candidate_false_if_test_mix_not_better():
    assert not is_candidate(make_result(mix_test=1.5, champ_test=1.5))
    assert not is_candidate(make_result(mix_test=1.0, champ_test=1.5))


def test_is_candidate_custom_max_corr():
    assert is_candidate(make_result(corr=0.4), max_corr=0.5)
    assert not is_candidate(make_result(corr=0.2), max_corr=0.1)


def test_is_candidate_corr_checked_on_full_part_only():
    res = make_result(corr=0.1)
    res["test"]["corr"] = 0.9  # by contract, the correlation is taken over the whole period
    assert is_candidate(res)


# ---------- save_combo ----------

def sample_row(**over):
    row = {k: "x" for k in COMBO_FIELDS}
    row.update(over)
    return row


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def test_save_combo_creates_file_with_header_and_rows(tmp_path):
    save_combo([sample_row(part="full"), sample_row(part="test")], results_dir=tmp_path / "new")
    rows = read(tmp_path / "new" / "combos.csv")
    assert rows[0] == COMBO_FIELDS
    assert len(rows) == 3
    assert rows[1][COMBO_FIELDS.index("part")] == "full"


def test_save_combo_appends_without_second_header(tmp_path):
    save_combo([sample_row(part="full")], results_dir=tmp_path)
    save_combo([sample_row(part="test")], results_dir=tmp_path)
    rows = read(tmp_path / "combos.csv")
    assert len(rows) == 3
    assert [r[0] for r in rows].count("run_time") == 1


def test_save_combo_missing_keys_become_empty(tmp_path):
    save_combo([{"strategy": "s"}], results_dir=tmp_path)
    row = read(tmp_path / "combos.csv")[1]
    assert row[COMBO_FIELDS.index("strategy")] == "s"
    assert row[COMBO_FIELDS.index("corr")] == ""


def test_save_combo_wrong_header_raises_and_file_unchanged(tmp_path):
    log = tmp_path / "combos.csv"
    log.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    before = log.read_bytes()
    with pytest.raises(ValueError):
        save_combo([sample_row()], results_dir=tmp_path)
    assert log.read_bytes() == before


def test_save_combo_default_dir_is_runs_results_dir(tmp_path, monkeypatch):
    from bot import runs
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "res")
    save_combo([sample_row()])
    assert (tmp_path / "res" / "combos.csv").exists()


def test_combo_fields_unique_and_parts():
    assert len(set(COMBO_FIELDS)) == len(COMBO_FIELDS)
    assert combo.PARTS == ("full", "test")
