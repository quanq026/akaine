# Chapter 7: Build and release a 7.3.1 content bundle

English | [Tiếng Việt](vi/07-build-release-content-bundle.md)

![Content bundle release lanes](../images/guides/07-content-bundle-release-lanes.svg)

Every catalogue update (`songs/songlist`, `songs/packlist`, pack jackets, or bundled selector assets) ships as an immutable **Arcaea `7.3.1` full-root content bundle** built with [`scripts/build_content_bundle.py`](../../scripts/build_content_bundle.py).

## Release rules you should not break

1. **Never overwrite an active bundle on R2:** every release gets a new monotonically increasing 4-segment version (`7.3.1.2`, `7.3.1.3`, ...) and a new alias (`7.3.1.2-r1`). Cloudflare caches `/bundle/*` for a full year (Chapter 5), so overwriting an existing object in place poisons client hashes.
2. **Use the exact APK catalogue HMAC key:** pass the same 64-byte `--catalogue-key` file embedded into your APK in [Chapter 6](06-build-android-client.md). If `pathToDetails` HMACs do not match the client key, the game stops with `-1013`.
3. **256 MiB part ceiling:** `--max-part-bytes` defaults to 256 MiB to keep mobile downloads and R2 caching smooth.
4. **Unlimited packs:** `libakaine_packs73.so` lifts the stock 100-pack cap, so `build_content_bundle.py` checks pack IDs, `pack_parent` references, and cycle safety without capping pack count.

## Step 1: Prepare source and overlay folders

Put your verified `7.3.1` baseline root (`<prefix>.json` manifest plus `<prefix>_0.cb`, `<prefix>_1.cb`, ...) in `$workRoot\bundle-source\`, and put only added or modified files in `$workRoot\bundle-overlay\` using bundle-relative paths (`songs/songlist`, `songs/packlist`, `songs/dl_<id>/1080_base.jpg`, `img/...`).

## Step 2: Build and self-verify the bundle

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

The builder checks every baseline span hash, cross-checks `songs/songlist` against `songs/packlist`, re-signs every `pathToDetails` entry with HMAC-SHA256, writes `<alias>.json` + `<alias>_0.cb ...`, reads every output byte back to verify SHA-256, and writes `build-report.json` and `ready-manifest.json`. Stop if the exit code is non-zero.

## Step 3: Upload manifest and parts to flat `bundle/` on R2

Upload **both** `<alias>.json` and every `<alias>_*.cb` file directly into the flat `bundle/` prefix of your R2 bucket (so URLs match `bundle_download_url_prefix = 'https://assets.example.com/bundle'` and Chapter 5's `/bundle/` Cache Rule), then verify `HTTP 200` and byte sizes against `build-report.json`:

```bash
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1.json"
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1_0.cb"
```

## Step 4: Activate on the game server

Copy the new `<alias>.json` into `server/database/bundle/`, update `database/songs/songlist` and `database/client_catalogs/7.3.1/packlist`, then update these fields in `server/config.py`:

- `FRESH_INSTALL_APP_BUNDLE_OVERRIDES = {'7.3.1': '7.3.1.2-r1'}` (matching your new bundle `versionNumber` / alias)
- `DYNAMIC_CLIENT_7_3_CATALOG_EPOCH` (bump to the new release epoch)
- `bundle_download_url_prefix = 'https://assets.example.com/bundle'`
- the four pinned SHA-256 hashes (`songlist`, `song_metadata.json`, `packlist`, and bundle manifest)

Validate with `tools.check_content` before restarting `systemd`:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

Do not restart until `tools.check_content` prints `7.3.1 content ready`.

## Step 5: Fast rollback

Because older bundle aliases stay untouched on R2, rolling back takes under 30 seconds:

1. Restore the previous manifest, `songlist`, `packlist`, and `config.py` values on the server.
2. Re-run `sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content`.
3. Restart `arcaea-server.service`.
