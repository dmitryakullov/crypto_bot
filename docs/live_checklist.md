# Checklist before trading real money

Decision #27. We do **not** enable `live` until ALL items are done.
Tick `[x]` as items are completed, with the date and commit. Real trading is started only by the user (#7).

## 1. Code security audit
- [ ] A separate audit of the whole code focused on security (`code-reviewer` with the task "security only, all code"), all found problems fixed.
- [ ] Dependency check for known vulnerabilities: `pip-audit` (add it to `requirements.txt`), vulnerable versions updated.
- [ ] Search for secrets in the whole git history (keys never got into commits).

## 2. New protective checks in the code (with tests and review)
- [ ] **API key permission check at startup:** the bot asks Bybit for the key's permissions (read-only) and refuses to work if withdrawals, transfers or futures are enabled.
- [ ] **Single-order cap:** an absolute limit on the order amount in USDT (in the config), independent of the bot's capital — protection against an extra zero in the config or a code error.
- [ ] **Price check before an order:** if the ticker price differs from the last candle's close by more than N%, the order is not sent, a warning goes to the log.
- [ ] **Exchange data check:** zero, empty, NaN or absurd prices and candles — the step is skipped.
- [ ] **Order count limit** per day per bot (protection against "looping").
- [x] **Ban on Claude reading `.env`:** a `deny` rule in `.claude/settings.json` (a technical guarantee, not just a promise). Done 2026-11-27: deny rules + the `block_env.py` hook, decision #28.

## 3. Live mode in the code
- [ ] A broker for the real Bybit: keys `BYBIT_API_KEY/SECRET`, spot only, all checks from section 2.
- [ ] Double confirmation of launch: `LIVE_TRADING=yes` in `.env` **and** the `--live` flag (decision #7); at startup a warning with the capital amount.
- [ ] Separate journals and state `logs/live/`, `state/live/`.
- [ ] Tests and review of the live path specifically.

## 4. Confirmation on demo
- [ ] Demo trading of the champion for at least several weeks (better 2–3 months), without failures and manual interventions.
- [ ] Demo results compared with the backtest: trade frequency, share of winners, drawdowns are similar.
- [ ] Not a single double trade, ledger-vs-account mismatch or error requiring manual fixing.

## 5. Server (not the home computer)
- [ ] A Linux VPS, the bot as a service (systemd) with automatic restart.
- [ ] Login only by SSH key, a firewall, nothing extra.
- [ ] Verified that Bybit is available from the server's region.
- [ ] Telegram notifications about trades, errors, limit triggers.

## 6. API key for real money
- [ ] A new key of the main account: **spot trading** only, **no withdrawals and transfers**.
- [ ] The key is **bound to the IP** of the server.
- [ ] The key is stored only in `.env` on the server.

## 7. Money and rules
- [ ] The starting amount is small — one you do not mind losing.
- [ ] Stop rules are written down: at what drawdown we turn the bot off and reconsider the strategy.
- [ ] Taxes on trading profit clarified (an accountant, tax residency).
- [ ] The user made the decision and starts `live` themselves.
