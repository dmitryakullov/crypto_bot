"""Config tests: the optional grid field of a strategy (decisions #18, #21)."""

import copy

import pytest

from bot.config import DEFAULT_CONFIG_PATH, ConfigError, load_config, strategy_id, validate_config
from bot.walkforward import expand_grid


@pytest.fixture
def config() -> dict:
    return copy.deepcopy(load_config(DEFAULT_CONFIG_PATH))


def _strat(**extra):
    return {"id": "s", "name": "ema_cross", "enabled": True,
            "params": {"fast": 3, "slow": 8}, **extra}


def _with(config, strat):
    config["strategies"] = [strat]
    config["runtime"]["strategy"] = "s"
    return config


def test_default_config_is_valid_and_ema_cross_ma200_has_grid(config):
    validate_config(config)
    strat = next(s for s in config["strategies"] if strategy_id(s) == "ema_cross_ma200")
    assert strat["grid"]
    # the grid from default.json really expands: 3 * 3 * 4 combinations
    combos = expand_grid(strat["params"], strat.get("filter"), strat["grid"])
    assert len(combos) == 36


def test_grid_is_optional(config):
    validate_config(_with(config, _strat()))


def test_valid_grid_with_filter_key_accepted(config):
    strat = _strat(filter={"name": "ma_regime", "params": {"period": 5}},
                   grid={"fast": [2, 3], "filter.period": [3, 5]})
    validate_config(_with(config, strat))


@pytest.mark.parametrize("bad_grid", [
    {}, [], None, "fast", 5, [1, 2],
    {"fast": []}, {"fast": 3}, {"fast": "3"}, {"fast": None}, {"fast": {"a": 1}},
    {"fast": [2, 3], "slow": []},
])
def test_bad_grid_rejected(config, bad_grid):
    with pytest.raises(ConfigError):
        validate_config(_with(config, _strat(grid=bad_grid)))


def test_filter_key_without_filter_rejected(config):
    with pytest.raises(ConfigError, match="filter"):
        validate_config(_with(config, _strat(grid={"filter.period": [3, 5]})))
