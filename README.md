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

Akaine is a self-contained public repository and zero-to-production setup guide for running a private server and building a patched **Android `arm64-v8a` client for Arcaea `7.3.1` (`versionCode 1210500`)**. The guide starts from a clean Windows workstation and a fresh cloud account—no prior Linux, Cloudflare, or Android NDK experience required.

Everything in this repository targets **Arcaea `7.3.1` (`1210500`, Android `arm64-v8a`)**. Older and newer releases use different binary layouts and native offsets and are intentionally excluded. Commercial game packages, audio, charts, and private keys are never stored in Git; you supply them locally at build and deploy time.

| What you want to do | Where to start |
| --- | --- |
| Build a patched 7.3.1 Android APK in one command | [Chapter 6: Build, sign and verify the Android client](docs/guide/06-build-android-client.md) |
| Set up a complete server from scratch | [Start from a clean machine](docs/guide/README.md) |
| Inspect the 7.3.1 native patch architecture | [Arcaea 7.3.1 ARM64 patch tree & architecture](patches/arcaea-7.3.1-arm64/README.md) |

**Three inputs to check before renting a VPS:**

1. **Stock client input:** the unmodified Arcaea `7.3.1` (`1210500`) ARM64 XAPK (verified by SHA-256 and merged automatically by `python -m akaine_build`).
2. **Content kit for self-hosting:** an authorized [7.3.1 content baseline](docs/guide/04-private-resources.md) containing the manifest, bundle parts, song/pack catalogues, and per-song download files.
3. **Operator keys (generated locally, kept outside Git):** an Android APK signing keystore, a 64-byte catalogue HMAC key (`--generate-catalogue-key`), and an optional AKFC RSA-3072 keypair + BoringSSL archive for encrypted fan charts.

## Features

### Server

| Feature | Supported capabilities |
| --- | --- |
| Accounts & security | Registration, login, `scrypt` password hashing (with automatic legacy SHA-256 upgrade), IP rate limiting, CSRF protection, and 8-hour web-admin sessions. |
| Scores and Potential | Score submission/checks, play history, Best 50 Potential (`ptt_v7`), and chart rankings. |
| Friends & Cloud Sync | Friend lists, score comparisons, cloud save upload/download, and shared unlock policies. |
| World & Course Mode | Maps, stamina, progression, partners, levels, awakening, supported partner skills, and Course Mode. |
| Songs, packs & content | Dynamic catalogue, pack/song ownership, in-game content bundle updates, per-song downloads, anomaly target expansion, and AKFC-encrypted charts. |
| Administration & Discord bot | Optional web admin (disabled by default), CLI user provisioning, account linking, profiles, recent plays, and B30 image generation. |

Setup: [game server](docs/guide/05a-install-game-server.md) ·
[Discord bot](docs/guide/05b-discord-bot.md) ·
[content bundles](docs/guide/07-build-release-content-bundle.md).

### Android `arm64-v8a` 7.3.1 client (`python -m akaine_build build`)

| Feature | Supported capabilities |
| --- | --- |
| One-command 4-phase builder | Verifies stock `7.3.1` (`1210500`), runs single-pass ELF VA-gap patching with bit-exact revert self-check, compiles native `.so` modules in parallel, patches DEX/AXML/ARSC/CSB, aligns to 16 KB pages, and signs v2+v3. |
| Custom server & catalogue key | Routes all API/login/bundle traffic to any operator HTTPS domain (`<= 31` ASCII chars for the base URL) and embeds an operator-owned 64-byte catalogue HMAC key. |
| Unlimited packs & Mod library | Dynamic owned-pack store (`libakaine_packs73.so`) removing the stock 100-pack ceiling, plus a dedicated 6th **Mod** sidebar category (`libakaine_mod73.so`). |
| Native fan charts, AKFC & BGA | Native chart engine with AKFC encrypted `.aff` decryption (`libakfcloader.so`), custom WAV routing + silent fallback (`libakaine_wav73.so`), April Fools AFF syntax unlock, and native `video_1080.mp4`/`video_720.mp4`/`video.mp4` Video BGA playback. |
| 120 FPS & gameplay fixes | API 30+ 60/120 Hz pacing, viewport culling, VBO orphaning, Hard/Nullified 0-HP result fix, Pack Append missing-overlay guard, Lagrange skill bypass, BYD/ETR 4th-slot switcher, and Anomaly Replay toggle. |
| Optional semantic CLI over ADB | Optional `--with-cli` (`libakaine_cli73.so`) paired with `python -m akaine_cli` for deterministic QA automation without coordinate taps. |

Usage: [build the client](docs/guide/06-build-android-client.md) ·
[CLI commands](docs/guide/06a-semantic-cli.md) ·
[add a native fan chart](docs/guide/09-add-fan-chart.md).

## What you will build

By the end of the guide, you will have:

- a Linux server running on Amazon Lightsail behind nginx + HTTPS + Cloudflare
- a private Cloudflare R2 store for 7.3.1 content bundles and protected song assets
- a patched, 16 KB-aligned, operator-signed **Akaine 7.3.1** Android APK pointed at your domain
- a repeatable 7.3.1 content bundle release workflow (`scripts/build_content_bundle.py`)
- an optional Discord bot for accounts and B30 tools, plus automated backups

![Akaine platform overview](docs/images/akaine-platform-overview.svg)

## Repository layout

- [akaine_build/](akaine_build/): One-command 7.3.1 Android APK patcher (`prepare` and `build`), ELF/DEX/AXML/CSB tooling, and 16 KB alignment + v2/v3 signing.
- [patches/arcaea-7.3.1-arm64/](patches/arcaea-7.3.1-arm64/): Self-contained 7.3.1 `arm64-v8a` lock table, 14 feature specs, ARM64 assembly gates, native C++ modules, Smali bindings, and Mod divider artwork.
- [akaine_cli/](akaine_cli/): Host-side semantic ADB controller for optional `--with-cli` QA builds.
- [server/](server/): Hardened Arcaea 7.3.1 private server (`waitress` + SQLite + content policy + AKFC tools).
- [scripts/](scripts/): 7.3.1 content bundle builder, AKFC key/chart encryption scripts, BoringSSL Android build script, workstation doctor, and public-repo CI guards.
- [cloudflare/protected-assets/](cloudflare/protected-assets/): Cloudflare Worker for signed R2 asset delivery.
- [server/tools/discord_bot.py](server/tools/discord_bot.py): Optional Discord bot for account linking, recent scores, and B30 cards.

## Start the guide

- [Build the Android 7.3.1 APK right away](docs/guide/06-build-android-client.md) if you already have a server and Android build tools.
- [Follow the full zero-to-production guide](docs/guide/README.md) if you are starting from scratch.

1. [Understand how Akaine works](docs/guide/01-architecture.md).
2. [Create the cloud server and connect a domain](docs/guide/02-cloud-domain.md).
3. [Prepare your Windows computer](docs/guide/03-workstation.md).
4. [Get and verify the private resource kit](docs/guide/04-private-resources.md).
5. [Configure R2](docs/guide/05-cloudflare-content.md), [install the game server](docs/guide/05a-install-game-server.md), [run the optional Discord bot](docs/guide/05b-discord-bot.md), and [set up backups](docs/guide/05c-backup-recovery.md).
6. [Build, sign and verify the Android 7.3.1 client](docs/guide/06-build-android-client.md).
7. [Build and release a 7.3.1 content bundle](docs/guide/07-build-release-content-bundle.md).
8. [Learn from the failures encountered while building Akaine](docs/guide/08-lessons-and-failures.md).
9. [Add a fan chart and place it in a pack](docs/guide/09-add-fan-chart.md).

## Credits

Akaine credits [Lost-MSth/Arcaea-server](https://github.com/Lost-MSth/Arcaea-server) as an upstream reference for its server work.

## License and ownership

Akaine-owned source contributions are published under the MIT License. Third-party code keeps its original license. The MIT License does not grant permission to redistribute commercial game clients, music, charts, artwork, or other material owned by someone else.
