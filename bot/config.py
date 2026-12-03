"""Loading and validation of the config from configs/*.json.

Description of all fields is in CLAUDE.md, section "Configuration".
Secrets (API keys) are not read here: they live only in .env.
"""

import json
from datetime import date
from pathlib import Path

# Project root: the folder that contains bot/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "default.json"

# Candle timeframes supported by Bybit
ALLOWED_TIMEFRAMES = {"1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "12h", "1d", "1w"}

# Only safe modes are allowed in the config. live is enabled separately (.env + the --live flag)
ALLOWED_RUNTIME_MODES = {"paper", "demo"}


class ConfigError(ValueError):
    """A config error with a clear description of what is wrong."""


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> dict:
    """Reads the JSON config, validates it and returns it as a dict."""
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")

    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"JSON error ({path}): {e}") from e

    validate_config(config)
    return config


def validate_config(config: dict) -> None:
    """Validates all config sections. Raises ConfigError on the first error."""
    _check_exchange(config)
    _check_symbols(config)
    _check_timeframes(config)
    _check_history(config)
    _check_backtest(config)
    _check_strategies(config)
    _check_rotations(config)
    _check_risk(config)
    _check_runtime(config)


# ---------- helper functions ----------

def _require(section: dict, key: str, where: str):
    """Returns the field value or raises an error if the field is missing."""
    if not isinstance(section, dict) or key not in section:
        raise ConfigError(f"Required field is missing: {where}.{key}" if where else f"Required field is missing: {key}")
    return section[key]


def _number_in_range(value, name: str, low: float, high: float, low_inclusive=True, high_inclusive=True) -> None:
    """Checks that the value is a number in the required range."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{name} must be a number, got: {value!r}")
    ok_low = value >= low if low_inclusive else value > low
    ok_high = value <= high if high_inclusive else value < high
    if not (ok_low and ok_high):
        raise ConfigError(f"{name} = {value} is outside the allowed range ({low} .. {high})")


def _parse_date(value, name: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ConfigError(f"{name} must be a date in the format YYYY-MM-DD, got: {value!r}") from None


# ---------- checks per section ----------

def _check_exchange(config: dict) -> None:
    exchange = _require(config, "exchange", "")
    if not isinstance(_require(exchange, "id", "exchange"), str):
        raise ConfigError("exchange.id must be a string, for example 'bybit'")
    if _require(exchange, "market_type", "exchange") != "spot":
        raise ConfigError("exchange.market_type: only 'spot' is allowed (no leverage or futures)")


def _check_symbols(config: dict) -> None:
    quote = _require(config, "quote_currency", "")
    symbols = _require(config, "symbols", "")
    if not isinstance(symbols, list) or not symbols:
        raise ConfigError("symbols must be a non-empty list, for example ['BTC/USDT']")
    for symbol in symbols:
        if not isinstance(symbol, str) or symbol.count("/") != 1:
            raise ConfigError(f"Invalid coin format: {symbol!r}. Expected 'BTC/USDT'")
        if symbol.split("/")[1] != quote:
            raise ConfigError(f"Coin {symbol} is not in the currency {quote} (quote_currency)")
    if len(set(symbols)) != len(symbols):
        raise ConfigError("symbols contains duplicates")

    # coins only for validating strategies (not for trading), decision #24
    validation = config.get("validation_symbols", [])
    if not isinstance(validation, list):
        raise ConfigError("validation_symbols must be a list, for example ['SOL/USDT']")
    for symbol in validation:
        if not isinstance(symbol, str) or symbol.count("/") != 1:
            raise ConfigError(f"Invalid coin format in validation_symbols: {symbol!r}")
        if symbol.split("/")[1] != quote:
            raise ConfigError(f"Coin {symbol} in validation_symbols is not in the currency {quote}")
        if symbol in symbols:
            raise ConfigError(f"{symbol} is in both symbols and validation_symbols")
    if len(set(validation)) != len(validation):
        raise ConfigError("validation_symbols contains duplicates")


def _check_timeframes(config: dict) -> None:
    timeframes = _require(config, "timeframes", "")
    if not isinstance(timeframes, list) or not timeframes:
        raise ConfigError("timeframes must be a non-empty list, for example ['4h']")
    for tf in timeframes:
        if tf not in ALLOWED_TIMEFRAMES:
            raise ConfigError(f"Unknown timeframe {tf!r}. Allowed: {sorted(ALLOWED_TIMEFRAMES)}")


def _check_history(config: dict) -> None:
    history = _require(config, "history", "")
    sources = _require(history, "sources", "history")
    if not isinstance(sources, list) or not sources:
        raise ConfigError("history.sources must be a non-empty list of exchanges, for example ['binance']")
    for source in sources:
        if not isinstance(source, str) or not source.isidentifier():
            raise ConfigError(f"history.sources: invalid exchange name {source!r}")
    if len(set(sources)) != len(sources):
        raise ConfigError("history.sources contains duplicates")
    start = _parse_date(_require(history, "start", "history"), "history.start")
    end_value = _require(history, "end", "history")
    if end_value is not None:
        end = _parse_date(end_value, "history.end")
        if end <= start:
            raise ConfigError("history.end must be later than history.start")


def _check_backtest(config: dict) -> None:
    bt = _require(config, "backtest", "")
    if _require(bt, "data_source", "backtest") not in config["history"]["sources"]:
        raise ConfigError("backtest.data_source must be one of the exchanges in history.sources")
    _number_in_range(_require(bt, "initial_capital", "backtest"), "backtest.initial_capital",
                     0, float("inf"), low_inclusive=False)
    _number_in_range(_require(bt, "fee_rate", "backtest"), "backtest.fee_rate", 0, 0.05)
    _number_in_range(_require(bt, "slippage_rate", "backtest"), "backtest.slippage_rate", 0, 0.05)
    _number_in_range(_require(bt, "train_ratio", "backtest"), "backtest.train_ratio",
                     0, 1, low_inclusive=False, high_inclusive=False)
    if _require(bt, "benchmark", "backtest") != "buy_and_hold":
        raise ConfigError("backtest.benchmark: only 'buy_and_hold' is supported for now")


def _check_strategies(config: dict) -> None:
    strategies = _require(config, "strategies", "")
    if not isinstance(strategies, list) or not strategies:
        raise ConfigError("strategies must be a non-empty list")
    names = []
    for i, strat in enumerate(strategies):
        where = f"strategies[{i}]"
        name = _require(strat, "name", where)
        if not isinstance(name, str) or not name.isidentifier():
            raise ConfigError(f"{where}.name must be a module name, for example 'ema_cross'")
        if not isinstance(_require(strat, "enabled", where), bool):
            raise ConfigError(f"{where}.enabled must be true or false")
        if not isinstance(_require(strat, "params", where), dict):
            raise ConfigError(f"{where}.params must be an object {{...}}")
        if "id" in strat and (not isinstance(strat["id"], str) or not strat["id"].isidentifier()):
            raise ConfigError(f"{where}.id must be a name like 'ema_cross_ma200'")
        if "filter" in strat:
            flt = strat["filter"]
            if not isinstance(flt, dict):
                raise ConfigError(f"{where}.filter must be an object {{\"name\": ..., \"params\": {{...}}}}")
            fname = _require(flt, "name", f"{where}.filter")
            if not isinstance(fname, str) or not fname.isidentifier():
                raise ConfigError(f"{where}.filter.name must be a filter name, for example 'ma_regime'")
            if not isinstance(flt.get("params", {}), dict):
                raise ConfigError(f"{where}.filter.params must be an object {{...}}")
        if "sizing" in strat:
            # position sizing layer (decision #35), backtest only for now
            sz = strat["sizing"]
            if not isinstance(sz, dict):
                raise ConfigError(f"{where}.sizing must be an object {{\"name\": ..., \"params\": {{...}}}}")
            sname = _require(sz, "name", f"{where}.sizing")
            if not isinstance(sname, str) or not sname.isidentifier():
                raise ConfigError(f"{where}.sizing.name must be a layer name, for example 'vol_target'")
            if not isinstance(sz.get("params", {}), dict):
                raise ConfigError(f"{where}.sizing.params must be an object {{...}}")
        if "grid" in strat:
            grid = strat["grid"]
            if not isinstance(grid, dict) or not grid:
                raise ConfigError(f"{where}.grid must be a non-empty object "
                                  "{\"parameter\": [values], ...}")
            for key, values in grid.items():
                if not isinstance(values, list) or not values:
                    raise ConfigError(f"{where}.grid.{key} must be a non-empty list")
                if key.startswith("filter.") and "filter" not in strat:
                    raise ConfigError(f"{where}.grid.{key}: the strategy has no filter")
                if key.startswith("sizing."):
                    raise ConfigError(f"{where}.grid.{key}: sizing parameters are not part of the grid yet")
        names.append(strategy_id(strat))
    if len(set(names)) != len(names):
        raise ConfigError("strategies contains duplicate names (id). For variants of one "
                          "strategy set different ids")


def _check_rotations(config: dict) -> None:
    """rotations - variants of rotation between two coins (decision #38), backtest only. Optional."""
    rotations = config.get("rotations", [])
    if not isinstance(rotations, list):
        raise ConfigError("rotations must be a list")
    quote = config["quote_currency"]
    strategy_ids = {strategy_id(s) for s in config["strategies"]}
    ids = []
    for i, rot in enumerate(rotations):
        where = f"rotations[{i}]"
        if not isinstance(rot, dict):
            raise ConfigError(f"{where} must be an object")
        rid = _require(rot, "id", where)
        if not isinstance(rid, str) or not rid.isidentifier():
            raise ConfigError(f"{where}.id must be a name like 'rotation_90'")
        if rid in strategy_ids:
            raise ConfigError(f"{where}.id {rid!r} coincides with a strategy id")
        if not isinstance(_require(rot, "enabled", where), bool):
            raise ConfigError(f"{where}.enabled must be true or false")
        assets = _require(rot, "assets", where)
        if (not isinstance(assets, list) or len(assets) != 2
                or not all(isinstance(s, str) and s.count("/") == 1 for s in assets)
                or assets[0] == assets[1]):
            raise ConfigError(f"{where}.assets - two different coins, for example ['BTC/USDT', 'ETH/USDT']")
        for s in assets:
            if s.split("/")[1] != quote:
                raise ConfigError(f"{where}.assets: {s} is not in the currency {quote}")
        days = _require(rot, "lookback_days", where)
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            raise ConfigError(f"{where}.lookback_days must be an integer >= 1")
        if not isinstance(_require(rot, "cash_filter", where), bool):
            raise ConfigError(f"{where}.cash_filter must be true or false")
        if not isinstance(rot.get("direct_switch", True), bool):
            raise ConfigError(f"{where}.direct_switch must be true or false")
        ids.append(rid)
    if len(set(ids)) != len(ids):
        raise ConfigError("rotations contains duplicate ids")


def strategy_id(strat: dict) -> str:
    """Unique name of a strategy entry: id, or name if there is no id."""
    return strat.get("id", strat["name"])


def _check_risk(config: dict) -> None:
    risk = _require(config, "risk", "")
    _number_in_range(_require(risk, "max_position_pct", "risk"), "risk.max_position_pct",
                     0, 1, low_inclusive=False)
    _number_in_range(_require(risk, "daily_loss_limit_pct", "risk"), "risk.daily_loss_limit_pct",
                     0, 1, low_inclusive=False, high_inclusive=False)
    if not isinstance(_require(risk, "stop_file", "risk"), str):
        raise ConfigError("risk.stop_file must be a string, for example 'STOP'")


def _check_runtime(config: dict) -> None:
    rt = _require(config, "runtime", "")
    mode = _require(rt, "mode", "runtime")
    if mode not in ALLOWED_RUNTIME_MODES:
        raise ConfigError(
            f"runtime.mode = {mode!r}. Only {sorted(ALLOWED_RUNTIME_MODES)} is allowed in the config. "
            "live mode is enabled only through .env and the --live flag"
        )
    bots = _require(rt, "bots", "runtime")
    if not isinstance(bots, list) or not bots:
        raise ConfigError("runtime.bots must be a non-empty list of bots "
                          "[{\"name\": ..., \"capital_usdt\": ..., \"pairs\": [...]}]")
    names = []
    for b, bot in enumerate(bots):
        bwhere = f"runtime.bots[{b}]"
        name = _require(bot, "name", bwhere)
        if not isinstance(name, str) or not name.isidentifier():
            raise ConfigError(f"{bwhere}.name must be a name like 'champion' (letters, digits, _)")
        names.append(name)
        _number_in_range(_require(bot, "capital_usdt", bwhere), f"{bwhere}.capital_usdt",
                         0, float("inf"), low_inclusive=False)
        if "max_position_pct" in bot:
            _number_in_range(bot["max_position_pct"], f"{bwhere}.max_position_pct",
                             0, 1, low_inclusive=False)
        if "enabled" in bot and not isinstance(bot["enabled"], bool):
            raise ConfigError(f"{bwhere}.enabled must be true or false")
        pairs = _require(bot, "pairs", bwhere)
        if not isinstance(pairs, list) or not pairs:
            raise ConfigError(f"{bwhere}.pairs must be a non-empty list "
                              "[{\"strategy\": id, \"symbol\": \"BTC/USDT\", \"timeframe\": \"4h\"}]")
        symbols = []
        for i, pair in enumerate(pairs):
            where = f"{bwhere}.pairs[{i}]"
            for key in ("strategy", "symbol", "timeframe"):
                if not isinstance(_require(pair, key, where), str):
                    raise ConfigError(f"{where}.{key} must be a string")
            if pair["timeframe"] not in ALLOWED_TIMEFRAMES:
                raise ConfigError(f"{where}.timeframe: unknown timeframe {pair['timeframe']!r}")
            symbols.append(pair["symbol"])
        if len(set(symbols)) != len(symbols):
            # within one bot a coin is one position; different bots may trade the same coin
            raise ConfigError(f"{bwhere}.pairs lists one coin twice")
    if len(set(names)) != len(names):
        raise ConfigError("runtime.bots contains repeated bot names")
    _number_in_range(_require(rt, "poll_seconds", "runtime"), "runtime.poll_seconds", 1, 86400)

    # coins that only bots (paper/demo) may trade, not backtests - decision #50
    extra = rt.get("extra_symbols", [])
    if not isinstance(extra, list):
        raise ConfigError("runtime.extra_symbols must be a list, for example ['SOL/USDT']")
    for symbol in extra:
        if not isinstance(symbol, str) or symbol.count("/") != 1 or "" in symbol.split("/"):
            raise ConfigError(f"Invalid coin format in runtime.extra_symbols: {symbol!r}. Expected 'SOL/USDT'")
        if symbol.split("/")[1] != config["quote_currency"]:
            raise ConfigError(f"Coin {symbol} in runtime.extra_symbols is not in the currency {config['quote_currency']}")
        if symbol in config["symbols"]:
            raise ConfigError(f"{symbol} is in both symbols and runtime.extra_symbols")
    if len(set(extra)) != len(extra):
        raise ConfigError("runtime.extra_symbols contains duplicates")


def validate_bots(config: dict) -> None:
    """Check of the bots' references (before a run, not on every config load):
    the strategy is in strategies, the coin is in symbols or runtime.extra_symbols (#50)
    and is traded against quote_currency."""
    by_id = {strategy_id(s): s for s in config["strategies"]}
    allowed = set(config["symbols"]) | set(config["runtime"].get("extra_symbols", []))
    for b, bot in enumerate(config["runtime"]["bots"]):
        for i, pair in enumerate(bot["pairs"]):
            where = f"runtime.bots[{b}] ({bot['name']}).pairs[{i}]"
            if pair["strategy"] not in by_id:
                raise ConfigError(f"{where}.strategy {pair['strategy']!r} is not in strategies")
            if by_id[pair["strategy"]].get("sizing"):
                raise ConfigError(f"{where}.strategy {pair['strategy']!r}: the position sizing layer "
                                  "(sizing) works only in the backtest for now, the bot cannot handle "
                                  "partial positions (decision #35)")
            if pair["symbol"] not in allowed:
                raise ConfigError(f"{where}.symbol {pair['symbol']!r} is neither in symbols "
                                  "nor in runtime.extra_symbols")
            if pair["symbol"].split("/")[1] != config["quote_currency"]:
                raise ConfigError(f"{where}.symbol {pair['symbol']!r}: only pairs against "
                                  f"{config['quote_currency']} are supported for now")


def enabled_bots(config: dict, name: str | None = None) -> list[dict]:
    """Enabled bots; with name - only that bot (even if disabled). If there is no such bot - ConfigError."""
    bots = config["runtime"]["bots"]
    if name is not None:
        found = [b for b in bots if b["name"] == name]
        if not found:
            raise ConfigError(f"Bot {name!r} is not in runtime.bots. Available: {[b['name'] for b in bots]}")
        return found
    return [b for b in bots if b.get("enabled", True)]
