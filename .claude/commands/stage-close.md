---
description: Close a stage or a larger change - tests, lint, review, fixes, decision log, commit
argument-hint: [what was done, optional]
---

Close the current piece of work: $ARGUMENTS

Order from `CLAUDE.md` ("Code review", "Definition of Done"): code → tests → checks → review → fixes → commit.

1. **Scope.** `git status` and `git diff --stat`. If there are files you did not change in this
   chat (another session), tell the user and leave them out of the commit.
2. **Tests.** New or noticeably changed modules in `bot/` (data, backtest, risk, broker,
   strategies) → `test-writer` subagent with the contract; small changes → write the tests
   yourself. Each change needs a normal case, a boundary case and an invalid input.
3. **Checks**, all must pass:
   ```
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\ruff.exe check .
   .\.venv\Scripts\mypy.exe
   ```
   Run the changed command by hand (for example `python -m bot` for the config check).
4. **Review.** `code-reviewer` subagent — always when `broker`, `runner`, `ledger`, `risk`,
   `config` or `.claude/` changed. Fix `critical` and `important`; if a finding is wrong,
   explain why to the user instead of fixing.
5. **Records.** Decisions made with the user → `docs/decisions.md` (next number); changed
   rules → `CLAUDE.md`; new config fields → the table in `CLAUDE.md`; strategy results → the
   passport and `python -m bot report`.
6. **Commit** with an English message. No `git push` unless the user asks.
7. Tell the user in Russian, in a few lines: what was done, what was checked, what was left
   (for example `minor` review findings).
