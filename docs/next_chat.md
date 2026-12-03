# Handoff between chats

This file is included in `CLAUDE.md` and is **read automatically at the start of every chat**.
It is updated when the user asks "make a prompt for the next chat" (decision #46).
**Updated:** 2026-11-29.

## Where we are now
- The champion has not changed: `ema_cross` + `ma_regime` filter on daily BTC, 4h (`champion_btc_4h` 20/150 + MA150, `champion_eth_4h` 10/150 + MA200), recomputation ~2027-05-28.
- **The demo bots ran on a server** (#49, #50) from 2026-11-28 to 2026-11-30: Hetzner, Helsinki, systemd service `crypto_bot` (`deploy/crypto_bot.service`); bots `champion`, `champion_alts` (SOL, XRP 4h), `fast_test` (15m, BTC/ETH/SOL/XRP). **The server was deleted on 2026-11-30** after the comparison (#52). If needed again — `docs/server.md` (it also covers the `yfinance`/`cffi` conflict).
- The champion has withstood many checks; the results are in `docs/research/*.md` (each note has a script `.py` next to it, run from the project root). Main points:
  - the idea is robust, exact numbers matter little (almost the whole grid is better than buy & hold);
  - on 99 years of the S&P 500 and 6 stock indices: drawdown is half as large in all eras (proven), Sharpe is probably higher, return is **not** higher than buy & hold (`long_history.md`, section "How well is this proven");
  - parameters transfer "in candles" (1 day of stocks = 1 candle of crypto 4h), not "in days";
  - walk-forward: the champion's procedure is not worse than fixed sets from stocks; a wide grid is worse than a narrow one (`wf_compare.md`);
  - the BTC filter reduces drawdown on all coins, its effect depends on the period, not on the coin (`filter_per_coin.md`); an ETH filter for altcoins — a borderline result (`filter_eth_ref.md`);
  - a portfolio of many coins (11 or 24) is worse than BTC + ETH by Sharpe and drawdown — the demo stays on BTC + ETH (#47, `multi_coin_portfolio.md`);
  - ADX at entry against "chop" rejected: half as many small losses, but good entries come late; BTC and ETH in opposite directions, validation coins 13 of 24 (`adx_filter.md`);
  - relative volume at entry: rejected by the protocol, but the effect is broad (20 of 24 coins, drawdown smaller almost everywhere) — recheck on new candles ~2027-05 (#48, `rel_volume.md`); on stocks (S&P since 1950, 6 indices) volume was **not confirmed**: Sharpe lower almost everywhere, drawdown smaller only because of less time in the market (`volume_stocks.md`);
  - Bitstamp 2013–2017 (years where the strategy had not been tested before): by Sharpe the champion is not worse than buy & hold, but the drawdown is only −76% against −85% — the criterion is not met; the whole drawdown is the crash of 10–12 April 2013 (−76% in a day and a half): **the champion does not protect against a crash within hours**, but does against a slow bear market (since 2014: −50% against −82%); volume was not confirmed here either (`bitstamp_history.md`);
  - a fast exit on a crash (stop 3 daily ATR from the peak) rejected on all 5 criteria: it shakes out in ordinary pullbacks and barely reduces the worst 3 days; a tight stop by 4h ATR — a mixed picture, observation only (`atr_stop.md`); what protects against a crash within hours is position size, not an exit rule;
  - "grid voting" (hold if ≥ 19 of 36 sets say "yes"): rejected by the protocol — on BTC and ETH the selection procedure is slightly better (1.18 against 1.09), but on validation coins voting is better on 15 of 24 (`grid_vote.md`);
  - 12-month momentum ("price above where it was a year ago") is worse than the champion everywhere, especially in drawdown (BTC −54% against −39%), correlation 0.67 — not suitable for a blend; **the #21 list is fully worked through** (`momentum_12m.md`);
  - "price returns to fill the gap" (FVG): no effect — the return comes before a move as far in the other direction in 49.3% of cases (26 coins, 1h/4h/1d); on 4h/1d a slight skew toward continuation (`fvg_fill.md`); CME gaps: "always close" — almost true (96%), but the mirror level is reached even more often; the gap closes before the mirror only in 41% (BTC) / 44% (ETH) — after weekends the price more often continues the move (found after the calculation, not checked in advance; `cme_gaps.md`);
  - MVRV (on-chain, "overheating > 3.5"): after the indicator's publication (2018-10) the threshold fired once (2021-01/03), missed the tops of 2021-11 and 2025 — rejected, insufficient data (`mvrv.md`);
  - funding: the overheating filter rejected (BTC better, ETH worse, everything decided by 2020–2021); "spot + short futures" earned 17–38% in 2020–2021, but only 2–5% in 2025–2026 (`funding.md`);
  - futures (allowed in research, #51): short in a bear market on top of the champion rejected — BTC is worse in 0 of 36 sets, on 6 indices the short loses everywhere (99 years of S&P), on coins 13 of 23 (it wins only on the collapsed ones); leverage 2–3x — drawdown −70…−96%; long via futures instead of spot — half the return because of funding 21–28% a year (`long_short.md`, `long_short_wide.md`);
  - after a crash (≤ −3σ in a day) BTC and ETH 7 days later are on average **lower** by another 4% (in profit in 29–36% of cases against 51–53% on an ordinary day) — continuation, not a rebound; on 24 coins — like an ordinary day; with 3x leverage the account is wiped out (`crash_rebound.md`);
  - share of aggressive buys at entry: rejected — BTC unchanged, coins 11 of 24 (`taker_share.md`);
  - volatility-based leverage (up to 2x): rejected (coins 13 of 23); leverage was on only 2–10% of the time — crypto is rarely calm; the whole effect is a smaller position in a stormy market: drawdown −43…−50% → −25…−28%, return 1.3–3 times lower (`vol_leverage.md`);
  - rejected: `vol_target` (#36), `bb_reversion` (#37), BTC↔ETH rotation (#40), halving filter (#44); the fear and greed index lags the price by a day (`fear_greed.md`);
  - 24 validation coins, including DOGE as an experiment (#45); a summary of "where the strategy is bad" — `coin_scoreboard.md` (bad: TRX, PAXG, XMR, DASH; best: SOL, NEAR, AVAX, BNB, DOGE, XRP);
  - fees on 4h hardly matter; futures funding is not yet accounted for (`fees.md`);
  - proving superiority over buy & hold on the demo within months is impossible; the main goal of the demo is the bot-vs-backtest comparison on the same candles.
- Open questions for the 2027-05 recomputation are at the end of `docs/decisions.md`.

## The experiment is finished (decision #52)
The user decided: the project is not developed further. 2026-11-30 — the `compare` check: all 26 `fast_test` trades matched the backtest, the ledger
is exact (result — in #52, "Done"). **The Hetzner server was deleted on 2026-11-30**; there are no bots anywhere. If we come back to the demo — a new server per
`docs/server.md` (the ledger on the home computer `state/demo/` is outdated: the `fast_test` trades are not in it — start with new bot names or a clean folder).
ML, Telegram, `live`, the ~2027-05 recomputation and the rechecks #44/#48 — only if the user decides to come back.
Former queue (not doing): Telegram; ML on 6 indices; forecasts on future candles ("short only ETH", a 30-day window for rotation, "crash + negative funding").
Done 2026-11-29: ~~share of aggressive buys~~ (`taker_share.md`, rejected), ~~rebound after a crash~~ (`crash_rebound.md`, no effect),
~~volatility-based leverage~~ (`vol_leverage.md`, rejected), ~~funding~~ (`funding.md`).
**Bot-vs-backtest comparison** — the command is ready: `python -m bot compare --mode demo` (on the server, once every week or two; the first trades will come from `fast_test`).

## How we work
- Every hypothesis: the procedure and criteria are written to `docs/research/<topic>.md` and **committed before the calculation**; the check on crypto is done once; the threshold is not moved after the result; the outcome is appended and committed separately.
- One-off research — in `docs/research/` (note + script), the backtest journal is not written. Decisions — in `docs/decisions.md` (next number — **56**). The repository is in English, the chat with the user is in Russian (#53). In research futures, short and leverage are allowed; the bot on the exchange — spot only (#51).
- `git push` — only at the user's request. The repository is private (#34).
- The GitHub token `GITHUB_PAT` is absent in the session (MCP `github` does not work); push works through git. Do not read the token or `.env`.
- PowerShell 5.1: pass commit messages containing quotes or the word ".env" through a file (`git commit -F`); exit code 255 after `| Select-Object -First` is not an error; run long calculations in the background.
- Commits and files from another session may appear in the working folder — before a commit or push look at what they are and tell the user.

## How to start a new chat
The experiment is finished (#52), the server is deleted. Ask the user what they want: come back to the project (what exactly) or just a question about the work done.
