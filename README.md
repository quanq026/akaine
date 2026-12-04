# Akaine 7.3.1

English | [Tiếng Việt](README.vi.md)

![Akaine](docs/images/akaine-hero.png)

<p align="center">
  <a href="https://discord.gg/9BBXhX7DkN"><img alt="Join Discord" src="https://img.shields.io/badge/Discord-Join-5865F2?style=flat&amp;logo=discord&amp;logoColor=white"></a>
  <a href="patches/arcaea-7.3.1-arm64/"><img alt="Patch source for 7.3.1" src="https://img.shields.io/badge/Patch_source-7.3.1-547EA8?style=flat"></a>
  <a href="docs/guide/06-build-android-client.md"><img alt="Android arm64" src="https://img.shields.io/badge/Android-arm64-3DDC84?style=flat&amp;logo=android&amp;logoColor=white"></a>
  <a href="https://github.com/quanq026/akaine/search?l=python"><img alt="Python and C++" src="https://img.shields.io/badge/Code-Python%20%2B%20C%2B%2B-3776AB?style=flat"></a>
  <br>
  <a href="README.vi.md"><img alt="Documentation in English and Vietnamese" src="https://img.shields.io/badge/Docs-EN%20%2F%20VI-547EA8?style=flat"></a>
  <a href="https://github.com/quanq026/akaine/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/quanq026/akaine.svg?style=flat&amp;label=Stars&amp;color=D5A64E"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/github/license/quanq026/akaine?style=flat&amp;color=6B7280"></a>
</p>

<p align="center">
  <strong><a href="docs/guide/06-build-android-client.md">Build the Android 7.3.1 client</a></strong> ·
  <a href="docs/guide/README.md">Start the server guide</a>
</p>

Akaine is a private server, native Android `arm64-v8a` patcher, and full setup guide built specifically for **Arcaea `7.3.1` (`versionCode 1210500`)**. If you are starting from a fresh Windows PC and a blank cloud account, the guide walks through every piece without assuming you already know Linux, Cloudflare, or Android NDK.

Everything here targets **Arcaea `7.3.1` (`1210500`, Android `arm64-v8a`)**. Other game versions have different binary layouts and native offsets, so they are out of scope. Commercial game packages, audio, charts, and private keys stay out of Git and are supplied locally when you build or deploy.

| Goal | Start here |
| --- | --- |
| Build a patched 7.3.1 Android APK in one command | [Chapter 6: Build, sign and verify the Android client](docs/guide/06-build-android-client.md) |
| Stand up the server from a blank machine | [Start from scratch](docs/guide/README.md) |
| Read how the 7.3.1 ARM64 patches work | [Arcaea 7.3.1 ARM64 patch tree](patches/arcaea-7.3.1-arm64/README.md) |

**Check these three local inputs before renting a VPS:**

1. **Stock client package:** the unmodified Arcaea `7.3.1` (`1210500`) ARM64 XAPK. `python -m akaine_build` checks its SHA-256 and merges the splits for you.
2. **Self-hosted content baseline:** your own [7.3.1 content kit](docs/guide/04-private-resources.md) with the manifest, bundle parts, song/pack catalogues, and per-song download files.
3. **Operator keys (generated locally, always outside Git):** an Android APK signing keystore, a 64-byte catalogue HMAC key (`--generate-catalogue-key`), and an optional AKFC RSA-3072 keypair + BoringSSL archive if you plan to ship encrypted fan charts.

## Features

### Server

| Area | What is built in |
| --- | --- |
| Accounts & security | Registration, login, `scrypt` password hashing (auto-upgrading legacy SHA-256 hashes), IP rate limiting, `ProxyFix` behind nginx, CSRF protection, and 8-hour web-admin sessions. |
| Scores & Potential | Score submission and checks, play history, 7.3.1 Best 50 Potential (`ptt_v7`), and chart leaderboards. |
| Friends & Cloud Sync | Friend lists, score comparisons, cloud save upload/download, and shared content unlock rules. |
| World & Course Mode | Maps, stamina, progression, partners, levels, awakening, supported partner skills, and Course Mode. |
| Songs, packs & content | Dynamic catalogue, pack/song ownership, standalone full-root or Bundle Matrix delta updates (`bundle_registry.json` hot-reload), per-song downloads, anomaly target expansion, and AKFC-encrypted charts. |
| Admin, API & Discord bot | Optional web admin (off by default), CLI user creation, Bearer-protected External API v1, and Lygus Discord bot for account linking, profiles, recent plays, `/whatif` B50 planning, and B30/B39 cards. |

Setup: [game server](docs/guide/05a-install-game-server.md) ·
[Discord bot](docs/guide/05b-discord-bot.md) ·
[content bundles](docs/guide/07-build-release-content-bundle.md) ·
[External API](docs/EXTERNAL_API.md).

### Android `arm64-v8a` 7.3.1 client (`python -m akaine_build build`)

| Area | What is built in |
| --- | --- |
| One-command 4-phase builder | Verifies stock `7.3.1` (`1210500`), runs single-pass ELF VA-gap patching with a bit-exact revert self-check, compiles native `.so` modules in parallel, patches DEX/AXML/ARSC/CSB, aligns to 16 KB pages, and signs v2+v3. |
| Custom server & catalogue key | Points API/login/bundle traffic at your HTTPS domain (base URL up to 31 ASCII bytes) and embeds your own 64-byte catalogue HMAC key. |
| Unlimited packs & Mod tab | Dynamic owned-pack store (`libakaine_packs73.so`) lifting the stock 100-pack cap, plus a 6th **Mod** sidebar category (`libakaine_mod73.so`). |
| Native fan charts, AKFC & BGA | Native chart engine with AKFC encrypted `.aff` decryption (`libakfcloader.so`), custom WAV routing + silent fallback (`libakaine_wav73.so`), April Fools AFF syntax unlock, and native `video_1080.mp4`/`video_720.mp4`/`video.mp4` BGA playback. |
| 120 FPS & gameplay fixes | API 30+ 60/120 Hz pacing, viewport culling, VBO orphaning, Hard/Nullified 0-HP result fix, Pack Append missing-overlay guard, Lagrange skill bypass, BYD/ETR 4th-slot switcher, and Anomaly Replay toggle. |
| Optional semantic CLI over ADB | Optional `--with-cli --debuggable` (`libakaine_cli73.so`) paired with `python -m akaine_cli` for deterministic QA automation without blind screen taps. |

Usage: [build the client](docs/guide/06-build-android-client.md) ·
[CLI commands](docs/guide/06a-semantic-cli.md) ·
[add a native fan chart](docs/guide/09-add-fan-chart.md).

## What you end up with

By the end of the guide, you will have:

- an Ubuntu 24.04 server on Amazon Lightsail behind nginx + HTTPS + Cloudflare
- a private Cloudflare R2 bucket for 7.3.1 content bundles and signed song downloads
- a patched, 16 KB-aligned, operator-signed **Akaine 7.3.1** Android APK pointed at your domain
- a repeatable 7.3.1 content bundle workflow (`scripts/build_content_bundle.py` for full roots and `server/tools/bundle_manager.py` for delta releases + instant rollback)
- an optional Lygus Discord bot for accounts, B30/B39 cards, and `/whatif` planning, plus scheduled backups

![Akaine platform overview](docs/images/akaine-platform-overview.svg)

## Repository layout

- [akaine_build/](akaine_build/): One-command 7.3.1 Android APK builder (`prepare` and `build`), ELF/DEX/AXML/CSB tooling, 16 KB alignment, and v2/v3 signing.
- [patches/arcaea-7.3.1-arm64/](patches/arcaea-7.3.1-arm64/): Self-contained 7.3.1 `arm64-v8a` lock table, 14 feature specs, ARM64 assembly gates, native C++ modules, Smali bindings, and Mod divider artwork.
- [akaine_cli/](akaine_cli/): Host-side semantic ADB controller for optional `--with-cli --debuggable` QA builds.
- [server/](server/): Hardened Arcaea 7.3.1 private server (`waitress` + SQLite + content policy + Bundle Matrix router/CLI + AKFC tools).
- [scripts/](scripts/): 7.3.1 content bundle builder, AKFC key/chart encryption tools, Android BoringSSL build script, workstation doctor, and CI guards.
- [cloudflare/protected-assets/](cloudflare/protected-assets/): Cloudflare Worker for signed R2 asset delivery.
- [server/tools/discord_bot.py](server/tools/discord_bot.py): Optional Lygus Discord bot for account linking, recent plays, `/whatif` B50 planning, and B30/B39 cards.

## Start the guide

- [Jump straight to building the Android 7.3.1 APK](docs/guide/06-build-android-client.md) if your server and Android build tools are already ready.
- [Follow the full zero-to-production guide](docs/guide/README.md) if you are starting from scratch.

1. [How Akaine works](docs/guide/01-architecture.md)
2. [Create the cloud server and connect a domain](docs/guide/02-cloud-domain.md)
3. [Prepare your Windows workstation](docs/guide/03-workstation.md)
4. [Get and verify the private resource kit](docs/guide/04-private-resources.md)
5. [Configure R2](docs/guide/05-cloudflare-content.md), [install the game server](docs/guide/05a-install-game-server.md), [run the optional Discord bot](docs/guide/05b-discord-bot.md), and [set up backups](docs/guide/05c-backup-recovery.md)
6. [Build, sign and verify the Android 7.3.1 client](docs/guide/06-build-android-client.md) and [drive QA builds with the semantic CLI](docs/guide/06a-semantic-cli.md)
7. [Build and release a 7.3.1 content bundle](docs/guide/07-build-release-content-bundle.md)
8. [Lessons and failures from building Akaine](docs/guide/08-lessons-and-failures.md)
9. [Add a fan chart and place it in a pack](docs/guide/09-add-fan-chart.md)

## Credits

Akaine builds on [Lost-MSth/Arcaea-server](https://github.com/Lost-MSth/Arcaea-server) as an upstream server reference.

## License and ownership

Akaine-authored code is under the MIT License. Third-party code keeps its own license. The MIT License does not grant permission to redistribute commercial game clients, audio, charts, artwork, or other third-party assets.
