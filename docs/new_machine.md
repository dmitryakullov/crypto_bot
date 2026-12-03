# The project on a new computer (after `git clone`)

What to do if the repository is cloned onto another laptop or into another folder.
Windows 11, PowerShell. All commands are run in the project folder.

## What comes with `git clone` and what does not

| In the repository | Not (in `.gitignore`), must be created or transferred |
|---|---|
| code, tests, `configs/` | `.venv/` — the Python environment → create (step 2) |
| `results/` — journals of all runs and the summary | `data/` — candles (~80 MB) → download (step 4) |
| `docs/` — decisions, passports, checklists | `.env` — keys → create manually (step 5) |
| `.claude/` — hooks and subagent roles | `state/` — bot ledgers → transfer if a bot is needed (step 6) |
| | `logs/`, `reports/` — bot journals, run details → optional |

## 1. What you need beforehand
- **Python 3.12** (tick "Add to PATH" during installation) and **git**.
- Access to GitHub: the repository is **private** (decision #34), `git clone` will ask you to sign in.

```powershell
git clone https://github.com/<owner>/crypto_bot.git
```
```powershell
cd crypto_bot
```

## 2. The Python environment
The Claude Code hooks (`.claude/settings.json`) start through `.claude/hooks/run.sh`: it uses
`.venv` if it exists, otherwise `python3` / `python` / `py` from PATH (the hooks need only the standard
library). If no Python is found at all, the `.env` and bot-run guards **block all Claude tools**
(deliberately: on failure — block, decision #54). On Windows the hooks run in Git Bash (comes with Git).
Without `.venv` the tests hook only warns that pytest is not installed. Create the environment in a normal terminal:

```powershell
python -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```
Research scripts that download stock and gold history also need `yfinance` (decision #42). It is in a separate
file because of a dependency conflict with `ccxt` (pip will warn about `cffi`, this does not break anything):
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-research.txt
```

- **Do not run** `pip install --upgrade pip` inside `.venv`: on one of the machines the antivirus broke pip. If pip is broken, delete `.venv` and create it again.
- Activating the environment is not required: you can always write `.\.venv\Scripts\python.exe ...`. If `Activate.ps1` does not run because of the PowerShell policy, do that.

## 3. Check
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
```powershell
.\.venv\Scripts\python.exe -m bot
```
- `pytest` — all tests green (the tests need neither network nor data).
- `python -m bot` — the config loads without errors.

## 4. Candles (public data, no keys needed)
```powershell
.\.venv\Scripts\python.exe -m bot download
```
```powershell
.\.venv\Scripts\python.exe -m bot download --validation
```
- `download` — BTC and ETH from Binance and Bybit, all timeframes since 2017 (needed for backtests).
- `download --validation` — 14 validation coins (step 2c in `docs/testing_flow.md`), Binance only.
- It can take several minutes, hourly candles take the longest. Running it again only downloads what is new.
- Without this step `backtest` prints a "no data" error. The live bot (`run`) does not need a separate `download` — it downloads its own coins itself.
- Only for the Fear & Greed index research (`docs/research/fear_greed.md`): `.\.venv\Scripts\python.exe -X utf8 docs/research/fear_greed_fetch.py` — downloads the index into `data/feargreed/`.
- Only for the long-history research (`docs/research/long_history.md`): `.\.venv\Scripts\python.exe -X utf8 docs/research/long_history_fetch.py` — downloads the S&P 500 and gold from Yahoo into `data/yahoo/1d/`.

## 5. The `.env` keys — only if a demo bot is needed
```powershell
Copy-Item .env.example .env
```
- Open `.env` in Notepad and enter the **Bybit Demo Trading** keys (`BYBIT_DEMO_API_KEY`, `BYBIT_DEMO_API_SECRET`). Only the user enters the keys; Claude has no access to `.env` (decision #28).
- Key check (reads the balance only):
```powershell
.\.venv\Scripts\python.exe -m bot demo-check
```

## 6. Bot: transferring the ledger — only if the bot is moving
`state/demo/<name>/ledger.json` — how much money and how many coins on the demo account belong to the bot (decision #25).
Without this file the bot in the new place starts "from zero" and will not know that some of the coins on the account are its own.

Options:
- **Transfer:** stop the bot on the old computer, copy the `state/` and `logs/` folders into the new project folder (flash drive, cloud — not via git), start it on the new one.
- **Start clean:** on the old computer sell the bot's coins in the Bybit Demo interface, on the new one start the bot without `state/`.

> ⚠ **One bot — one place.** Do not run the same bot on two computers with one demo account at the same time: the `.lock` lock protects only within a single computer, and the bots will trade "through each other". Before starting in the new place, stop the old one (Ctrl+C or the `STOP` file).

## 7. GitHub for Claude — optional (decision #41)
- **GitHub CLI** (`gh`) — the main way Claude works with GitHub (issues, PRs, checks):
```powershell
winget install --id GitHub.cli -e --source winget
```
```powershell
gh auth login
```
  The user signs in themselves (GitHub.com → HTTPS → via browser). After installing, restart the terminal and Claude so that `gh` appears in PATH.
- **GitHub MCP** is described in `.mcp.json` (in git, without a token). The token — a fine-grained PAT for the `crypto_bot` repository only — goes into the user environment variable `GITHUB_PAT` (not in `.env` and not in `.mcp.json`):
```powershell
[Environment]::SetEnvironmentVariable("GITHUB_PAT", (Read-Host "GitHub PAT"), "User")
```
  Then restart Claude and approve the `github` server on first launch. Without `GITHUB_PAT` the server simply will not connect — `gh` works without it.

## 8. Synchronization between computers
- Before work: `git pull`. After: commit and `git push` (Claude does `push` only on request, decision #34).
- `results/backtests.csv` and other journals are append-only. If runs were made in parallel on two computers, `git pull` may produce a conflict in the journal: keep **both** groups of rows (journal rows are never deleted, decision #15).
- `data/` is separate on each computer; if the candles were downloaded on different days, the results of the last days may differ slightly — that is normal.
