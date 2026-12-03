# Demo bot on a server (Hetzner Cloud, Ubuntu 24.04)

Decision #49. The server is needed so that the demo bot runs around the clock without depending on the home computer.
Who does what: **the user** — Hetzner account and payment, creating the server, a read-only GitHub key, Bybit keys in `.env`, starting the service;
**Claude** — everything else over SSH from the home computer, with the user's permission. Claude does not read `.env` (#28) and does not run the demo bot with orders (#23).

## 0. The result
```
/home/bot/crypto_bot/           # the project (git clone), owner — user bot
  .venv/                   # Python environment
  .env                     # Bybit Demo keys (entered by the user, permissions 600)
  state/demo/champion/     # the bot's ledger (transferred from the home computer)
  logs/demo/champion/      # trade and capital journals
/etc/systemd/system/crypto_bot.service   # service: deploy/crypto_bot.service
```

## 1. SSH key on the home computer (once)
A separate key only for this server (Claude creates it itself, without a passphrase, only for this server):
```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\crypto_bot_server -C "crypto_bot server" -N '""'
```
The public part is `$HOME\.ssh\crypto_bot_server.pub` (it can be shown, it is not secret). The private one (`crypto_bot_server` without `.pub`) — to nobody.

## 2. The server in Hetzner Cloud (done by the user)
1. Register at hetzner.com → Cloud → new project.
2. **Add Server:** Location — **Falkenstein / Nuremberg (Germany) or Helsinki (Finland)**; Image — **Ubuntu 24.04**;
   Type — the smallest (Shared vCPU, x86 or Arm; the bot barely loads the machine); **SSH key** — paste the contents of `crypto_bot_server.pub`;
   Backups — optional; everything else default.
3. Note the server's **IPv4 address** and tell it to Claude.

Billing is hourly: if something is wrong (for example, Bybit does not respond from this region), the server can be deleted, it costs cents.

## 3. Basic setup (Claude over SSH, as root)
- system update, UTC time zone, time synchronization (`timedatectl`);
- user `bot` without a password; SSH login only by key, root password login forbidden;
- `ufw` firewall: only SSH open;
- automatic security updates (`unattended-upgrades`);
- `python3.12-venv`, `git`.

## 4. Code: `git clone` with a read-only key
The repository is private (#34). A **deploy key** (a read-only key for one repository) is created on the server:
1. Claude creates the key on the server and shows its public part.
2. **The user** adds it on GitHub: repository `crypto_bot` → Settings → Deploy keys → Add deploy key, **without** the "Allow write access" tick.
3. Claude does `git clone`, creates `.venv`, installs `requirements.txt`, runs `pytest` and `python -m bot` (config check):
```bash
.venv/bin/pip install -r requirements.txt
```
   `yfinance` (research only, #42) is in `requirements-research.txt` and is not needed on the server: it conflicts with `ccxt`
   (ccxt requires `cffi==2.0.0`, the new `curl-cffi` from yfinance requires `cffi>=2.1.1`). Until 2026-12-03 it was in
   `requirements.txt` and was filtered out here with `grep -v`.
4. Bybit candles (4h and 1d, BTC and ETH) are downloaded by the bot itself into `data/bybit/`; at installation they were downloaded in advance so that the first step is fast.

Done 2026-11-29: server in Helsinki, Bybit responds (main and demo address), 1169 tests green, the `champion` ledger transferred, service installed (not started).

## 5. Transferring the bot's ledger
- On the home computer the demo bot is **not running** (stopped 2026-11-27, #29). After the move — **do not run** it at home: the `.lock` lock protects only within one machine.
- Claude copies `state/demo/champion/` and `logs/demo/champion/` to the server (`scp`), not via git.

## 6. Bybit Demo keys (done by the user)
1. On Bybit (Demo Trading mode) create a **new** API key: read and spot trading only, **no** withdrawals and transfers, **bound to the server's IP**.
2. Log in to the server and enter the keys:
```powershell
ssh -i $HOME\.ssh\crypto_bot_server bot@<server-IP>
```
```bash
cd ~/crypto_bot && cp .env.example .env && chmod 600 .env && nano .env
```
   Enter `BYBIT_DEMO_API_KEY` and `BYBIT_DEMO_API_SECRET`, save (Ctrl+O, Enter, Ctrl+X).
3. Check (reads the balance only; Claude can run it too):
```bash
~/crypto_bot/.venv/bin/python -m bot demo-check
```

## 7. Service and launch
- Claude installs the service: `deploy/crypto_bot.service` → `/etc/systemd/system/crypto_bot.service`, `systemctl daemon-reload`.
- **Starting the demo bot with orders — the user** (as root):
```bash
systemctl enable --now crypto_bot
```
- The service restarts the bot on failure (after a minute) and after a server reboot. Stop — `systemctl stop crypto_bot` (like Ctrl+C) or a `STOP` file in the project folder.

## 8. How to see what the bot is doing
```bash
systemctl status crypto_bot                       # is it running
journalctl -u crypto_bot -f                       # the bot's output in real time
cd ~/crypto_bot && .venv/bin/python -m bot status --mode demo   # capital, the bot's money and coins, trades, reconciliation
cd ~/crypto_bot && .venv/bin/python -m bot compare --mode demo  # bot vs backtest: are the trades, prices and fees the same
```
`compare` only reads the journals and the candle cache (the bot updates it itself), does not touch orders or keys — it can be run while the service is running.
There are no Telegram notifications yet (`docs/live_checklist.md`, section 5) — we will add them separately.

## 9. Updating the code (after changes in git)
```bash
cd ~/crypto_bot && git pull && .venv/bin/python -m pytest -q
```
```bash
systemctl restart crypto_bot
```
Recomputing the champion's parameters (~2027-05-28) is done at home; the new parameters reach the server through `git pull`.

## 10. How to finish (decision #52)
1. **Comparison before stopping** (Claude can run it itself, it is read-only):
```bash
cd ~/crypto_bot && git pull && .venv/bin/python -m bot compare --mode demo && .venv/bin/python -m bot status --mode demo
```
2. **Stop the bot** (the user, as root): the bot finishes its step as with Ctrl+C and will not start after a reboot.
```bash
systemctl disable --now crypto_bot
```
3. **Save the journals home** (from the home computer, PowerShell) — optional, for the trade history:
```powershell
scp -i $HOME\.ssh\crypto_bot_server -r bot@<server-ip>:crypto_bot/logs/demo .\logs\demo_server
```
4. **Delete the server** in the Hetzner console (Server → Delete) — billing is hourly, after deletion you stop paying.
5. **Revoke the keys:** on Bybit Demo delete the server's API key; on GitHub — Settings → Deploy keys → delete `hetzner-server`.
6. At home you can delete the key `~/.ssh/crypto_bot_server` (and `.pub`) and the server's line in `~/.ssh/known_hosts`.
