"""Bot ledger (bot/ledger.py): own cash and coins, saving, reconciliation with the account."""

import json

import pytest

from bot.ledger import DUST, Ledger, reconcile


def test_load_without_file_gives_initial_capital(tmp_path):
    led = Ledger.load(tmp_path / "none" / "ledger.json", 1000)
    assert led.cash == 1000.0 and led.initial_capital == 1000.0 and led.positions == {}
    assert not (tmp_path / "none").exists()  # loading creates nothing


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "b" / "ledger.json"
    led = Ledger.load(path, 500)
    led.apply("BTC", 0.5, -100.0)
    led.save(path)
    again = Ledger.load(path, 999)  # initial_capital from the argument does not matter: the file takes priority
    assert again.cash == pytest.approx(400.0)
    assert again.initial_capital == 500.0
    assert again.positions == {"BTC": 0.5}
    assert again.created == led.created


def test_save_is_atomic_no_tmp_left_and_valid_json(tmp_path):
    path = tmp_path / "ledger.json"
    Ledger(cash=1.0, initial_capital=1.0).save(path)
    assert not list(tmp_path.glob("*.tmp"))
    assert json.loads(path.read_text(encoding="utf-8"))["cash"] == 1.0


def test_save_skips_zero_and_dust_positions(tmp_path):
    path = tmp_path / "ledger.json"
    Ledger(cash=1.0, initial_capital=1.0, positions={"BTC": 0.0, "ETH": 1e-13, "SOL": 2.0}).save(path)
    assert json.loads(path.read_text(encoding="utf-8"))["positions"] == {"SOL": 2.0}


def test_position_never_negative_and_zero_for_unknown():
    led = Ledger(cash=0, initial_capital=0, positions={"BTC": -0.5})
    assert led.position("BTC") == 0.0
    assert led.position("ETH") == 0.0


def test_equity_is_cash_plus_positions_at_prices():
    led = Ledger(cash=100.0, initial_capital=100.0, positions={"BTC": 2.0, "ETH": 3.0})
    assert led.equity({"BTC": 10.0, "ETH": 5.0}) == pytest.approx(135.0)
    assert led.equity({"BTC": 10.0}) == pytest.approx(120.0)   # ETH without a price is not counted
    assert led.equity({}) == pytest.approx(100.0)


def test_apply_buy_then_sell_round_trip():
    led = Ledger(cash=1000.0, initial_capital=1000.0)
    led.apply("BTC", 4.995, -500.0)
    assert led.cash == pytest.approx(500.0) and led.position("BTC") == pytest.approx(4.995)
    led.apply("BTC", -4.995, 499.0)
    assert led.cash == pytest.approx(999.0)
    assert led.position("BTC") == 0.0


def test_apply_selling_slightly_more_than_owned_clamps_to_zero():
    # fee in the coin: slightly more left than there was -> position 0, not negative
    led = Ledger(cash=0.0, initial_capital=0.0, positions={"BTC": 0.01})
    led.apply("BTC", -0.01001, 500.0)
    assert led.positions["BTC"] == 0.0


def test_apply_dust_left_becomes_zero():
    led = Ledger(cash=0.0, initial_capital=0.0, positions={"BTC": 0.3})
    led.apply("BTC", -0.3 + DUST / 2, 10.0)
    assert led.positions["BTC"] == 0.0


def test_apply_does_not_touch_other_coins():
    led = Ledger(cash=0.0, initial_capital=0.0, positions={"ETH": 1.0})
    led.apply("BTC", 1.0, 0.0)
    assert led.positions == {"ETH": 1.0, "BTC": 1.0}


# ---------- reconcile ----------

def L(cash=0.0, **pos):
    return Ledger(cash=cash, initial_capital=cash, positions=dict(pos))


def test_reconcile_ok_when_totals_fit_and_foreign_coins_exist():
    ledgers = {"a": L(100.0, BTC=0.5), "b": L(200.0, BTC=0.25)}
    # the account has more than the bots (someone else's 1 BTC and extra USDT) - this is normal
    assert reconcile(ledgers, {"BTC": 1.75, "USDT": 10_000.0}, "USDT") == []


def test_reconcile_exact_equality_is_ok():
    assert reconcile({"a": L(100.0, BTC=0.5)}, {"BTC": 0.5, "USDT": 100.0}, "USDT") == []


def test_reconcile_warns_when_coins_exceed_real_balance():
    ledgers = {"a": L(0.0, BTC=0.5), "b": L(0.0, BTC=0.25)}
    warnings = reconcile(ledgers, {"BTC": 0.5, "USDT": 0.0}, "USDT")
    assert len(warnings) == 1 and "BTC" in warnings[0]


def test_reconcile_warns_when_coin_missing_on_account_entirely():
    warnings = reconcile({"a": L(0.0, BTC=0.5)}, {"USDT": 0.0}, "USDT")
    assert len(warnings) == 1 and "BTC" in warnings[0]


def test_reconcile_warns_when_cash_exceeds_real_quote():
    ledgers = {"a": L(600.0), "b": L(600.0)}
    warnings = reconcile(ledgers, {"USDT": 1000.0}, "USDT")
    assert len(warnings) == 1 and "USDT" in warnings[0]


def test_reconcile_both_problems_give_two_warnings():
    warnings = reconcile({"a": L(500.0, ETH=2.0)}, {"USDT": 100.0, "ETH": 1.0}, "USDT")
    assert len(warnings) == 2


def test_reconcile_empty_ledgers_is_ok():
    assert reconcile({}, {}, "USDT") == []
