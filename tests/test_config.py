"""Tests of config loading and validation."""

import copy
import json

import pytest

from bot.config import DEFAULT_CONFIG_PATH, ConfigError, enabled_bots, load_config, validate_bots, validate_config


@pytest.fixture
def config() -> dict:
    """A fresh copy of the main config for each test; of the bots only the first one (champion),
    so that the tests do not depend on how many bots are currently in the config (decision #50 added more)."""
    cfg = copy.deepcopy(load_config(DEFAULT_CONFIG_PATH))
    cfg["runtime"]["bots"] = cfg["runtime"]["bots"][:1]
    return cfg


def test_real_default_config_bots_ok():
    # the real config as a whole, with all bots
    cfg = load_config(DEFAULT_CONFIG_PATH)
    validate_bots(cfg)
    assert cfg["runtime"]["bots"][0]["name"] == "champion"
    for bot in cfg["runtime"]["bots"]:
        for pair in bot["pairs"]:
            assert pair["symbol"] in cfg["symbols"] + cfg["runtime"].get("extra_symbols", [])


def test_default_config_is_valid(config):
    assert config["exchange"]["market_type"] == "spot"
    assert "BTC/USDT" in config["symbols"]


def test_live_mode_forbidden_in_config(config):
    config["runtime"]["mode"] = "live"
    with pytest.raises(ConfigError, match="live"):
        validate_config(config)


def test_only_spot_allowed(config):
    config["exchange"]["market_type"] = "futures"
    with pytest.raises(ConfigError, match="spot"):
        validate_config(config)


def test_symbol_must_match_quote_currency(config):
    config["symbols"] = ["BTC/EUR"]
    with pytest.raises(ConfigError, match="USDT"):
        validate_config(config)


def test_unknown_timeframe(config):
    config["timeframes"] = ["7h"]
    with pytest.raises(ConfigError, match="timeframe"):
        validate_config(config)


def test_missing_field(config):
    del config["backtest"]["fee_rate"]
    with pytest.raises(ConfigError, match="backtest.fee_rate"):
        validate_config(config)


def test_fee_rate_out_of_range(config):
    config["backtest"]["fee_rate"] = 0.5
    with pytest.raises(ConfigError, match="fee_rate"):
        validate_config(config)


def test_history_end_before_start(config):
    # dates are set explicitly so that the test does not depend on the current history.start in the config
    config["history"]["start"] = "2021-01-01"
    config["history"]["end"] = "2020-01-01"
    with pytest.raises(ConfigError, match="history.end"):
        validate_config(config)


def test_history_sources_must_be_non_empty(config):
    config["history"]["sources"] = []
    with pytest.raises(ConfigError, match="history.sources"):
        validate_config(config)


def test_history_sources_no_duplicates(config):
    config["history"]["sources"] = ["binance", "binance"]
    config["backtest"]["data_source"] = "binance"
    with pytest.raises(ConfigError, match="duplicates"):
        validate_config(config)


def test_history_source_with_bad_name(config):
    config["history"]["sources"] = ["../evil"]
    with pytest.raises(ConfigError, match="history.sources"):
        validate_config(config)


def test_backtest_data_source_not_string(config):
    config["backtest"]["data_source"] = 123
    with pytest.raises(ConfigError, match="data_source"):
        validate_config(config)


def test_backtest_data_source_must_be_downloaded(config):
    config["history"]["sources"] = ["bybit"]
    config["backtest"]["data_source"] = "binance"
    with pytest.raises(ConfigError, match="data_source"):
        validate_config(config)


def bot_of(config, i=0):
    return config["runtime"]["bots"][i]


def test_validate_bots_default_config_ok(config):
    validate_bots(config)


def test_runtime_bot_strategy_must_exist(config):
    # decision #25: runtime.pairs was replaced by runtime.bots[].pairs; references are checked before a run
    bot_of(config)["pairs"][0]["strategy"] = "magic"
    validate_config(config)  # the shape is correct
    with pytest.raises(ConfigError, match="magic"):
        validate_bots(config)


def test_runtime_bot_symbol_must_exist_in_symbols(config):
    bot_of(config)["pairs"][0]["symbol"] = "DOGE/USDT"
    validate_config(config)
    with pytest.raises(ConfigError, match="DOGE/USDT"):
        validate_bots(config)


# decision #50: coins only for bots (paper/demo) - runtime.extra_symbols
def test_runtime_extra_symbols_allow_bot_coin(config):
    config["runtime"]["extra_symbols"] = ["DOGE/USDT"]
    bot_of(config)["pairs"][0]["symbol"] = "DOGE/USDT"
    validate_config(config)
    validate_bots(config)


def test_runtime_extra_symbols_optional(config):
    config["runtime"].pop("extra_symbols", None)
    validate_config(config)
    validate_bots(config)
    bot_of(config)["pairs"][0]["symbol"] = "SOL/USDT"
    with pytest.raises(ConfigError, match="extra_symbols"):
        validate_bots(config)


def test_runtime_extra_symbols_do_not_change_backtest_symbols(config):
    config["runtime"]["extra_symbols"] = ["DOGE/USDT"]
    validate_config(config)
    assert "DOGE/USDT" not in config["symbols"]


@pytest.mark.parametrize("bad, match", [
    ("SOL/USDT", "list"),
    (["SOLUSDT"], "format"),
    (["SOL/"], "format"),
    ([None], "format"),
    (["SOL/EUR"], "currency"),
    (["BTC/USDT"], "both symbols"),
    (["SOL/USDT", "SOL/USDT"], "duplicates"),
])
def test_runtime_extra_symbols_invalid(config, bad, match):
    config["runtime"]["extra_symbols"] = bad
    with pytest.raises(ConfigError, match=match):
        validate_config(config)


@pytest.mark.parametrize("bad", [[], None, "BTC/USDT", {"name": "x"}])
def test_runtime_bots_must_be_non_empty_list(config, bad):
    config["runtime"]["bots"] = bad
    with pytest.raises(ConfigError, match="runtime.bots"):
        validate_config(config)


def test_runtime_bots_missing(config):
    del config["runtime"]["bots"]
    with pytest.raises(ConfigError, match="bots"):
        validate_config(config)


@pytest.mark.parametrize("bad", [[], None, [{"strategy": "x", "symbol": "BTC/USDT"}],
                                 [{"strategy": "x", "symbol": "BTC/USDT", "timeframe": "7h"}],
                                 ["BTC/USDT"]])
def test_runtime_bot_pairs_shape(config, bad):
    bot_of(config)["pairs"] = bad
    with pytest.raises(ConfigError):
        validate_config(config)


def test_runtime_bot_same_symbol_twice_inside_one_bot(config):
    pair = {"strategy": "ema_cross", "symbol": "BTC/USDT", "timeframe": "4h"}
    bot_of(config)["pairs"] = [pair, dict(pair, timeframe="1d")]
    with pytest.raises(ConfigError, match="twice"):
        validate_config(config)


def test_different_bots_may_trade_same_symbol(config):
    second = copy.deepcopy(bot_of(config))
    second["name"] = "second"
    config["runtime"]["bots"].append(second)
    validate_config(config)
    validate_bots(config)


def test_duplicate_bot_names_rejected(config):
    config["runtime"]["bots"].append(copy.deepcopy(bot_of(config)))
    with pytest.raises(ConfigError, match="names"):
        validate_config(config)


@pytest.mark.parametrize("name", ["bad name", "1abc", "", "a-b", 5, None])
def test_bot_name_must_be_identifier(config, name):
    bot_of(config)["name"] = name
    with pytest.raises(ConfigError):
        validate_config(config)


@pytest.mark.parametrize("value", [0, -1, "1000", None, True])
def test_bot_capital_must_be_positive_number(config, value):
    bot_of(config)["capital_usdt"] = value
    with pytest.raises(ConfigError, match="capital_usdt"):
        validate_config(config)


def test_bot_capital_missing(config):
    del bot_of(config)["capital_usdt"]
    with pytest.raises(ConfigError, match="capital_usdt"):
        validate_config(config)


@pytest.mark.parametrize("value", [0, -0.1, 1.01, "0.5", True])
def test_bot_max_position_pct_range(config, value):
    bot_of(config)["max_position_pct"] = value
    with pytest.raises(ConfigError, match="max_position_pct"):
        validate_config(config)


def test_bot_max_position_pct_exactly_one_is_ok(config):
    bot_of(config)["max_position_pct"] = 1
    validate_config(config)


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_bot_enabled_must_be_bool(config, value):
    bot_of(config)["enabled"] = value
    with pytest.raises(ConfigError, match="enabled"):
        validate_config(config)


@pytest.mark.parametrize("value", [0, 86401, "300", None])
def test_poll_seconds_range(config, value):
    config["runtime"]["poll_seconds"] = value
    with pytest.raises(ConfigError, match="poll_seconds"):
        validate_config(config)


def two_bots(config):
    second = copy.deepcopy(bot_of(config))
    second["name"] = "second"
    second["enabled"] = False
    config["runtime"]["bots"].append(second)
    return config


def test_enabled_bots_skips_disabled(config):
    two_bots(config)
    assert [b["name"] for b in enabled_bots(config)] == [bot_of(config)["name"]]


def test_enabled_flag_defaults_to_true(config):
    assert "enabled" not in bot_of(config)
    assert len(enabled_bots(config)) == 1


def test_enabled_bots_with_name_returns_even_disabled_bot(config):
    two_bots(config)
    assert [b["name"] for b in enabled_bots(config, "second")] == ["second"]


def test_enabled_bots_unknown_name_raises(config):
    with pytest.raises(ConfigError, match="nope"):
        enabled_bots(config, "nope")


def test_enabled_bots_all_disabled_gives_empty_list(config):
    bot_of(config)["enabled"] = False
    assert enabled_bots(config) == []


def test_old_runtime_pairs_field_is_not_enough(config):
    # the old format without bots is no longer accepted
    config["runtime"] = {"mode": "paper", "pairs": bot_of(config)["pairs"], "poll_seconds": 300}
    with pytest.raises(ConfigError, match="bots"):
        validate_config(config)


def test_broken_json_file(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ this is not json", encoding="utf-8")
    with pytest.raises(ConfigError, match="JSON"):
        load_config(bad)


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.json")


def test_config_roundtrip_through_file(tmp_path, config):
    path = tmp_path / "copy.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assert load_config(path) == config
