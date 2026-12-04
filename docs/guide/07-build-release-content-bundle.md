# Chapter 7: Build and release a 7.3.1 content bundle

English | [Tiếng Việt](vi/07-build-release-content-bundle.md)

![Content bundle release lanes](../images/guides/07-content-bundle-release-lanes.svg)

Every in-game catalogue change (updated `songs/songlist`, `songs/packlist`, pack jackets, or bundled assets) ships as an immutable **Arcaea `7.3.1` full-root content bundle** built with [`scripts/build_content_bundle.py`](../../scripts/build_content_bundle.py).

## Core release rules

1. **Immutable release aliases:** never overwrite an active `<alias>_N.cb` or `<alias>.json` object on Cloudflare R2. Every release uses a new monotonically increasing version (`7.3.1.2`, `7.3.1.3`, ...) and a new alias.
2. **Matching catalogue HMAC key:** pass the exact same 64-byte `--catalogue-key` file embedded into your APK in [Chapter 6](06-build-android-client.md). If the bundle's `pathToDetails` HMAC does not match the client's key, the game fails bundle verification with `-1013`.
3. **256 MiB part ceiling:** the default `--max-part-bytes` is 256 MiB so mobile downloads and Cloudflare R2 caching remain reliable.
4. **Unlimited packs:** `libakaine_packs73.so` removes the stock 100-pack limit, so `build_content_bundle.py` validates pack IDs, parent references, and acyclic `pack_parent` chains without capping pack count.

## Step 1: Prepare your baseline and overlay directories

Place your verified `7.3.1` baseline root (containing `manifest.json` and `<prefix>_0.cb`, `<prefix>_1.cb`, ...) in `$workRoot\bundle-source\`, and place only the added or modified files (using bundle-relative paths such as `songs/songlist`, `songs/packlist`, `img/...`) in `$workRoot\bundle-overlay\`.

## Step 2: Build and self-verify the new bundle

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
$alias    = "7.3.1.2-r1"
$version  = "7.3.1.2"
Set-Location $repoRoot

.\.venv\Scripts\python scripts\build_content_bundle.py `
    --source "$workRoot\bundle-source" `
    --overlay "$workRoot\bundle-overlay" `
    --output "$workRoot\bundles\$alias" `
    --alias "$alias" `
    --version "$version" `
    --catalogue-key "$workRoot\keys\catalogue.key"
```

The script verifies every baseline span hash, checks `songs/songlist` against `songs/packlist`, re-signs every `pathToDetails` entry with HMAC-SHA256, writes `<alias>_0.cb ...` + `<alias>.json`, reads every byte back to verify SHA-256 hashes, and atomically creates `build-report.json` and `ready-manifest.json`. Do not upload anything if exit code is non-zero.

## Step 3: Upload immutable bundle parts to Cloudflare R2

Upload the newly generated `<alias>_*.cb` files to your R2 bucket under your bundle prefix (for example `bundles/7.3.1.2-r1/`) via `rclone` or the Cloudflare dashboard, then verify each public URL returns `HTTP 200` and the exact byte size reported in `build-report.json`.

```bash
curl --head --fail --silent --show-error "https://assets.example.com/bundles/7.3.1.2-r1/7.3.1.2-r1_0.cb"
```

## Step 4: Activate on the game server

On the Linux game server, copy the new manifest, `songlist`, and `packlist` into place, update `CONTENT_BUNDLE_TARGET_VERSION`, `CONTENT_BUNDLE_EPOCH`, and the four pinned SHA-256 values in `server/config.py`, then validate with `tools.check_content` before restarting:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

`tools.check_content` must print `7.3.1 content ready` before restarting.

## Step 5: Fast rollback

Because previous bundle aliases remain untouched on R2, rolling back takes less than 30 seconds:

1. Restore the previous manifest, `songlist`, `packlist`, and `config.py` hashes on the server.
2. Re-run `sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content`.
3. Restart `arcaea-server.service`.
