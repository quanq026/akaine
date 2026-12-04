# Set up Akaine from scratch

English | [Tiếng Việt](vi/README.md)

Use this guide to stand up the server, prepare the content store, and build a patched Arcaea 7.3.1 Android APK from scratch. Before renting a VPS, check the [content kit](04-private-resources.md) and [client requirements](06-build-android-client.md) so you know what local inputs you need.

## Placeholder names used in this guide

Swap these placeholders for your real values whenever a step asks for them:

| Item | Placeholder |
| --- | --- |
| Domain | `example.com` |
| Game API | `api.example.com` |
| Link Play host (optional) | `link.example.com` |
| Asset host | `assets.example.com` |
| Lightsail instance | `akaine-server` |
| Lightsail region | Singapore (`ap-southeast-1`) |

Do not register `example.com`; it is reserved for documentation.

## Before you copy any command

Go one chapter at a time. Each step belongs to one of three places:

- **PowerShell**: a Windows PowerShell window on your PC;
- **server shell**: the Linux SSH session on Lightsail;
- **Cloudflare/AWS dashboard**: clicking the labeled buttons in your browser.

When a command prompts for input, type only the requested value. Strings like `example.com`, `ACCOUNT_ID`, and `MANIFEST-FILENAME` are placeholders until a step tells you to replace them. Keep the same PowerShell window open while a chapter uses `$` variables; if you close it, files remain on disk, but you will need to re-run that chapter's variable block.

Treat every verification check as a hard stop. If a hash differs, a command exits non-zero, or an expected file is missing, stop and read the first error before retrying. A leftover file from a failed command is never proof that the step worked.

## Part 1: foundation

1. [How Akaine works](01-architecture.md)
2. [Create AWS, Lightsail, Cloudflare and DNS](02-cloud-domain.md)
3. [Prepare your Windows workstation](03-workstation.md)
4. [Get and verify the private resource kit](04-private-resources.md)
5. [Configure R2](05-cloudflare-content.md), [install the game server](05a-install-game-server.md), [run the optional Discord bot](05b-discord-bot.md), and [set up backups](05c-backup-recovery.md)

After Part 1, you have secured cloud accounts, a live Lightsail API behind HTTPS, R2 content delivery, Cloudflare DNS, and the local Windows tools ready.

## Part 2: Android client

6. [Build, sign and verify the Android 7.3.1 client](06-build-android-client.md)
6a. [Drive QA builds with the semantic CLI](06a-semantic-cli.md)

Chapter 6 verifies the stock Arcaea `7.3.1` (`1210500`) ARM64 input, builds the optional AKFC BoringSSL library, and runs `python -m akaine_build build` to output a 16 KB-aligned, v2+v3 signed APK pointed at your domain. Chapter 6a covers `python -m akaine_cli` for automated ADB verification on `--with-cli --debuggable` builds.

## Part 3: content releases

7. [Build and release a 7.3.1 content bundle](07-build-release-content-bundle.md)

## Part 4: lessons from real breakages

8. [Lessons and failures from building Akaine](08-lessons-and-failures.md)

Chapter 8 documents the real bugs that forced the safety checks in this repo: split API routes, bundle boot loops, selector gates, download contract mismatches, emulator false positives, CDN cache traps, and rollbacks.

## Part 5: extending the catalogue

9. [Add a fan chart and place it in a pack](09-add-fan-chart.md)

Chapter 9 traces one custom fan chart end to end: `songlist`/`packlist`, selector jackets and audio previews, AKFC encryption, protected R2 delivery, `song_metadata.json`, `arcaea_database.db` chart constants, staging, and final playback checks.
