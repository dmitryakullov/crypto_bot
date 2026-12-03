---
description: Start a new strategy by the testing procedure (code, passport, tests, review, check)
argument-hint: <module_name> <one-line idea>
---

New strategy: `$ARGUMENTS`

Follow `docs/testing_flow.md` and decisions #15, #21, #26, #39. Stop and ask the user at every
point marked **ask**. Answer the user in Russian, write everything in the repository in English.

1. **Hypothesis first (ask).** Propose to the user: the hypothesis (which market feature it
   exploits), entry/exit rules, "textbook" parameters, and the failure criterion that will
   reject it. Wait for agreement. Do not run any backtest before this.
2. **Passport.** Create `docs/strategies/<module_name>.md` from `docs/strategies/_template.md`,
   status `idea`, with the agreed hypothesis and failure criterion. Commit it **before** any
   calculation (the hypothesis must be recorded before the result is known).
3. **Code.** `bot/strategy/<module_name>.py` as a pure function `signals(candles, **params)` and
   `label(params)`, like `bot/strategy/ema_cross.py`. No look-ahead: only past and current closed
   candles; the backtester trades at the next candle's open. Add the entry to
   `configs/default.json` with `enabled: false`.
4. **Tests.** Give the `test-writer` subagent the contract (what the function must do), not the
   implementation. Then check `git diff --stat` (only `tests/` changed) and run `pytest` yourself.
5. **Review.** Run the `code-reviewer` subagent on the diff. Fix `critical` and `important`;
   tell the user about `minor` ones.
6. **Check.** Run the `strategy-researcher` subagent: steps 1–4b and 5a of `docs/testing_flow.md`
   with the textbook parameters. Verify a few of its numbers yourself.
7. **Decision (ask).** Show the user the short table and the verdict against the failure
   criterion. The decision is the user's. Record it in `docs/decisions.md` (next number),
   update the passport status and conclusions, run `python -m bot report`, commit. No `git push`.

Never: tune parameters on the test part, move the failure threshold after seeing the result,
put the strategy into `runtime.bots`, run demo or live bots.
