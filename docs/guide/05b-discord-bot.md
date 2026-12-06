# Run the Discord bot

English | [Tiếng Việt](vi/05b-discord-bot.md)

Lygus Bot is optional. It runs next to the game server on the same SQLite database and handles account provisioning, Discord linking, recent scores, 7.3.1 Best 50 `/whatif` planning, B30/B39 card rendering, and paginated server rankings. Finish [Chapter 5a](05a-install-game-server.md) first so `arcaea_database.db` exists.

## Create the Discord application

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and create an application.
2. Under **Bot**, generate/reset the bot token and save it in your password manager (Discord shows it once).
3. Under **Installation** / OAuth2, invite the bot to your server with the `bot` and `applications.commands` scopes and minimal permissions (view channels, send messages, embed links, attach files).

See Discord's [slash-command docs](https://docs.discord.com/developers/docs/interactions/slash-commands) if commands fail to appear. Remember the bot token is a password, not the public Application ID.

## Configure `.lygus.env` on Lightsail

```bash
sudo install -o akaine -g akaine -m 0600 /srv/akaine/repo/server/.env.example /srv/akaine/repo/server/.lygus.env
sudo -u akaine nano /srv/akaine/repo/server/.lygus.env
```

Paste your token after `LYGUS_BOT_TOKEN=`, verify every path starts with `/srv/akaine/repo/server`, and swap `api.example.com` for your real API hostname.

Verify the token and DB path without printing the secret:

```bash
sudo -u akaine /srv/akaine/repo/.venv/bin/python - <<'PY'
from pathlib import Path
path = Path('/srv/akaine/repo/server/.lygus.env')
rows = dict(line.split('=', 1) for line in path.read_text().splitlines()
            if line and not line.startswith('#') and '=' in line)
assert rows.get('LYGUS_BOT_TOKEN'), 'Bot token is empty'
assert Path(rows['LYGUS_GAME_DB']).is_file(), 'Game database is missing'
print('Discord bot environment ready')
PY
```

Supported path variables: `LYGUS_SERVER_ROOT`, `LYGUS_GAME_DB`, `LYGUS_MAPPING_DB`, `LYGUS_LOG_PATH`, and optional `LYGUS_B30_GENERATOR` (defaults to `tools/b30_generator.py`). Drop any leftover `LYGUS_CREATE_CLI` from older configs—account creation runs inside an atomic Python transaction with no password argv.

**SQLite journal mode:** `BotRepository.create_account` attaches `arcaea_database.db` and `discord_bot.db` in one atomic transaction and fails closed if either DB uses `WAL`. Fresh Chapter 5a installs already use standard rollback-journal mode; do not flip either DB to `WAL`.

## Start and verify

```bash
set -e
sudo install -o root -g root -m 0644 /srv/akaine/repo/server/lygus-bot.service /etc/systemd/system/lygus-bot.service
sudo systemctl daemon-reload
sudo systemctl enable --now lygus-bot.service
sudo systemctl is-active lygus-bot.service
```

Once it shows `active`, check that the bot is online in Discord and try `/help`.

## First account and command overview

1. Make sure [Chapter 5a's content files](05a-install-game-server.md#3-supply-the-verified-content-files) are installed—`/create` grants items from your server's active catalogue.
2. Run `/create` in Discord and enter a username and password in the modal. Check `/profile` right after.
3. Log in on your 7.3.1 client, tap **Cloud Sync → Download**, and confirm packs and partners appear. See [account repair](05a-install-game-server.md#create-an-account-and-check-access) if you add more songs later.

What the bot gives players:

- **Accounts & keys:** `/link` (up to 3 Discord accounts per Akaine account with primary-owner control, 5-attempt lockout, and DM alerts), `/account` (manage links, `⭐ Set Default`, `💎 Memories`, `🏅 Hide/Show #Rank`), `/default` (quick default-account switcher), `/memories` (primary owner sets `0–9999` once every 30 min), `/hiderank` (primary owner hides or shows their `#rank` badge inside the Arcaea client without affecting Potential or leaderboards), and `/dev_key` (issues a personal read-only Bearer key for [External API v1](../EXTERNAL_API.md), rate-limited to `60 req / 60s`, public profiles only).
- **Profiles, scores & B30/B39 cards:** `/profile`, `/recent` (`/rs`), `/score`, `/compare`, `/top`, `/progress`, `/b30`, `/b30n` (Chieri vertical card using 7.3.1 B50 `MAX` math), and `/b30n2` (16:10 widescreen) all accept an Akaine `username` or `discord_profile` and refuse lookups on private profiles unless the caller owns that account. Cards render via Pillow using your local `assets/jackets/`, `assets/char/`, and optional Apache-2.0 theme files (`assets/card_theme/` from `SkyDynamic/nonebot-plugin-arcaeabot`).
- **7.3.1 Best 50 `/whatif` planner:** runs on your own linked account (`target_ptt`, `chart_query`, `target_score`, `max_cc`, `include_custom`). Estimates your comfort ceiling from existing B50 plays so small PTT jumps suggest realistic charts instead of walls outside your skill range, plans single-chart or multi-chart paths, lets you toggle `xd_fan_album` custom charts on/off, and includes quick buttons (including a jump straight from `/rs`).
- **Catalogue & leaderboards:** `/song`, `/random` (filters to a sensible comfort band for linked players unless you pick an explicit difficulty/level range), `/lb`, and `/ranking` (5 players per page).

If the service fails to start, inspect recent logs without posting tokens or unredacted player data:

```bash
sudo systemctl status lygus-bot.service --no-pager
sudo journalctl -u lygus-bot.service -n 60 --no-pager
```

Next: [Back up and restore the server](05c-backup-recovery.md).
