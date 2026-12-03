"""Config tests: strategy ids and filters (decisions #18, #19)."""

import copy

import pytest

from bot.config import DEFAULT_CONFIG_PATH, ConfigError, load_config, strategy_id, validate_bots, validate_config


@pytest.fixture
def config() -> dict:
    return copy.deepcopy(load_config(DEFAULT_CONFIG_PATH))


def test_default_config_valid_and_has_filtered_strategies(config):
    validate_config(config)
    ids = [strategy_id(s) for s in config["strategies"]]
    assert len(set(ids)) == len(ids)
    assert any("filter" in s for s in config["strategies"])


def test_strategy_id_uses_id_then_name():
    assert strategy_id({"name": "ema_cross", "id": "ema_x"}) == "ema_x"
    assert strategy_id({"name": "ema_cross"}) == "ema_cross"


def test_same_name_different_ids_allowed(config):
    config["strategies"] = [
        {"name": "ema_cross", "id": "a", "enabled": True, "params": {}},
        {"name": "ema_cross", "id": "b", "enabled": True, "params": {}},
    ]
    config["runtime"]["strategy"] = "a"
    validate_config(config)


def test_duplicate_ids_rejected(config):
    config["strategies"] = [
        {"name": "ema_cross", "id": "a", "enabled": True, "params": {}},
        {"name": "donchian_breakout", "id": "a", "enabled": True, "params": {}},
    ]
    config["runtime"]["strategy"] = "a"
    with pytest.raises(ConfigError, match="duplicate"):
        validate_config(config)


def test_duplicate_names_without_id_rejected(config):
    config["strategies"] = [
        {"name": "ema_cross", "enabled": True, "params": {}},
        {"name": "ema_cross", "enabled": True, "params": {}},
    ]
    with pytest.raises(ConfigError, match="duplicate"):
        validate_config(config)


def test_id_equal_to_other_name_is_duplicate(config):
    config["strategies"] = [
        {"name": "ema_cross", "enabled": True, "params": {}},
        {"name": "donchian_breakout", "id": "ema_cross", "enabled": True, "params": {}},
    ]
    with pytest.raises(ConfigError, match="duplicate"):
        validate_config(config)


@pytest.mark.parametrize("bad_id", ["not valid", "1abc", "", 5, None, "a-b"])
def test_bad_id_rejected(config, bad_id):
    config["strategies"][0]["id"] = bad_id
    with pytest.raises(ConfigError):
        validate_config(config)


@pytest.mark.parametrize("bad_filter", [
    "ma_regime", ["ma_regime"], None, 5, {}, {"params": {}},
    {"name": "bad name"}, {"name": 5}, {"name": "ma_regime", "params": [1]},
    {"name": "ma_regime", "params": "x"},
])
def test_bad_filter_rejected(config, bad_filter):
    config["strategies"][0]["filter"] = bad_filter
    with pytest.raises(ConfigError):
        validate_config(config)


def test_filter_without_params_is_ok(config):
    config["strategies"][0]["filter"] = {"name": "ma_regime"}
    validate_config(config)


# Decision #25: references to a strategy are checked by validate_bots (runtime.bots[].pairs[].strategy)
def test_bot_pair_strategy_must_match_id(config):
    config["strategies"].append({"name": "ema_cross", "id": "variant", "enabled": True, "params": {}})
    config["runtime"]["bots"][0]["pairs"][0]["strategy"] = "variant"
    validate_bots(config)
    # name "ema_cross" on an entry with a different id: if there is no plain entry, the name does not fit
    config["strategies"] = [{"name": "ema_cross", "id": "variant", "enabled": True, "params": {}}]
    config["runtime"]["bots"] = [{"name": "b", "capital_usdt": 100, "pairs": [
        {"strategy": "ema_cross", "symbol": "BTC/USDT", "timeframe": "4h"}]}]
    with pytest.raises(ConfigError, match="strategy"):
        validate_bots(config)


def test_bot_pair_strategy_unknown_rejected(config):
    config["runtime"]["bots"][0]["pairs"][0]["strategy"] = "nope"
    with pytest.raises(ConfigError, match="nope"):
        validate_bots(config)


def test_second_bot_pair_is_also_checked(config):
    config["runtime"]["bots"].append({"name": "b2", "capital_usdt": 100, "pairs": [
        {"strategy": "nope", "symbol": "BTC/USDT", "timeframe": "4h"}]})
    validate_config(config)
    with pytest.raises(ConfigError, match="nope"):
        validate_bots(config)
