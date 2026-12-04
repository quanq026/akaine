# How Akaine works

English | [Tiếng Việt](vi/01-architecture.md)

Before we touch a server, it helps to see how the pieces fit together. Akaine splits into five parts: an Android client, a Python server, SQLite files, Cloudflare/R2, and an optional Discord bot.

## The five parts

### 1. Android client

This is the patched Arcaea `7.3.1` (`1210500`) `arm64-v8a` app on your phone or emulator. It renders menus, plays audio and charts, decrypts optional AKFC charts, and talks to your server over HTTPS instead of the stock endpoints.

### 2. Game server

A Python app (`waitress` + Flask) running on a Linux VPS. It handles accounts, login, owned songs and packs, partners, cloud saves, scores, World Mode, Best 50 Potential (`ptt_v7`), and content/song download URLs.

The guide uses Amazon Lightsail because pricing is flat per month and setup over SSH is straightforward.

### 3. Database

Player accounts, scores, and progress live in local SQLite files (`arcaea_database.db` and, if you run the bot, `discord_bot.db`) on the same box. You do not need a separate PostgreSQL or MySQL server.

Keep both SQLite files in standard rollback-journal mode (`DELETE` / `TRUNCATE` / `PERSIST`), not `WAL`. Account provisioning uses an atomic cross-database `ATTACH DATABASE` transaction and refuses to run if either file is in `WAL` mode. Never commit database files to Git or include them in a shared resource kit.

### 4. Cloudflare and R2

Cloudflare handles two jobs here:

- **DNS & HTTPS proxy**: maps names like `api.example.com` to your Lightsail IP and puts HTTPS in front of your server.
- **R2 object storage + Worker**: holds big files (content bundles, song audio, encrypted charts) outside Git and serves protected assets through short-lived HMAC-signed URLs.

### 5. Discord bot (optional)

Lygus Bot runs alongside the game server and reads the same SQLite database. It handles account creation and Discord linking, profiles, recent scores, `/whatif` B50 planning, and B30/B39 card rendering.

## Hostnames used in this guide

Never use `example.com` literally—swap in the domain you own. Each service gets its own hostname:

| Role | Example | Purpose | Cloudflare mode |
| --- | --- | --- | --- |
| Game API | `api.example.com` | Login, account, score, save, and content-bundle APIs | Proxied (orange cloud) after HTTPS is up |
| Link Play (optional) | `link.example.com` | Optional legacy TCP/UDP multiplayer rooms | DNS only (grey cloud) |
| Asset host | `assets.example.com` | Public bundles/songs plus signed protected downloads | R2 Custom Domain + Worker route |

Do not collapse everything onto one hostname just because login works. The Android client uses separate routes for different API families, and Link Play cannot run behind Cloudflare's standard HTTP proxy.

Terms you will see again:

| Term | Meaning |
| --- | --- |
| App version | Android client version. This repo targets `7.3.1`. |
| Content version | Downloadable bundle version (`7.3.1.<N>`). Updates without rebuilding the APK. |
| Bundle | Manifest (`<ver>.json`) plus `.cb` part files carrying catalogues and selector assets. |
| Remote song | A song whose playable audio and `.aff` files download on demand after the bundle installs. |
| Staging | Isolated test environment checked before touching production. |
| Production | The live server players connect to. |
| Artifact | A concrete build output (APK, manifest, bundle part) tracked by SHA-256 hash. |

## Login flow

1. The Android client sends HTTPS requests to `api.example.com`.
2. Cloudflare resolves DNS and forwards traffic to your Lightsail static IP.
3. nginx terminates TLS and proxies to the local Python server on `127.0.0.1`.
4. The Python server queries SQLite and returns JSON back through nginx and Cloudflare.

```text
Android client
      |
      | HTTPS request to api.example.com
      v
Cloudflare DNS and HTTPS proxy
      |
      v
Lightsail fixed IP
      |
      v
nginx -> Python game server -> SQLite database
```

## Song download flow

The game server does not stream large song files itself. It validates the player's session, signs short-lived URLs for protected files, and hands those URLs to the client so R2/Cloudflare does the heavy lifting.

```text
Client asks game server for a song
      |
Game server checks the account and creates download URLs
      |
Client downloads approved files from assets.example.com / R2
```

## Optional Link Play

Standard single-player 7.3.1 gameplay only needs `api.example.com` and `assets.example.com` over HTTPS. Link Play is optional legacy multiplayer over raw TCP (`10901`) and UDP (`10900`). Because Cloudflare's free HTTP proxy does not pass those ports, `link.example.com` stays **DNS only** and points straight at the Lightsail IP if you decide to run it.

## Narrow down the failing layer first

A single broken screen can come from DNS, nginx, Python, R2, or the APK. Check the right boundary before changing files:

| What you see | Check first |
| --- | --- |
| Domain will not resolve | Cloudflare DNS records and nameserver status |
| Browser hits nginx, API returns an error | `systemd` logs and `server/config.py` |
| Login works, another API call fails | The client route patch for that specific API family |
| Bundle fails to download or loops | `/game/content_bundle` response, R2 URL path, manifest/part hashes |
| Song shows up, download icon never clears | `song_metadata.json`, Worker allowlist manifest, and R2 objects |
| Song downloads, crashes on Play | Requested `.aff`/`.ogg`, AKFC loader/key match, and `logcat` |
| Score saves, Potential looks wrong | `chart` table constant in `arcaea_database.db` and `ptt_v7` math |

Working DNS does not prove Python is healthy, and a downloaded bundle does not prove its `songlist` or hashes are valid.

## What lives where

GitHub holds the server code, Discord bot, Android patcher, scripts, and docs. Your private resource kit holds the stock game baseline and commercial/custom assets that do not belong in Git.

Your AWS, Cloudflare, and Discord credentials, player SQLite databases, logs, and APK/AKFC signing keys stay strictly on machines you control.

Next: [Create the cloud server and connect a domain](02-cloud-domain.md).
