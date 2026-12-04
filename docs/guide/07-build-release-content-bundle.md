# Chapter 7: Build and release a 7.3.1 content bundle

English | [Tiếng Việt](vi/07-build-release-content-bundle.md)

![Content bundle release lanes](../images/guides/07-content-bundle-release-lanes.svg)

Every catalogue change (`songs/songlist`, `songs/packlist`, pack jackets, or bundled selector assets) ships to players as an immutable **Arcaea `7.3.1` content bundle**. Akaine includes two ways to build and serve them:

| Workflow | Tool | Best for | Player download on update | Server apply |
| --- | --- | --- | --- | --- |
| **Option A: Standalone full root** | [`scripts/build_content_bundle.py`](../../scripts/build_content_bundle.py) | First server bring-up or rare static updates | Full bundle (all parts) | Update `config.py` + restart |
| **Option B: Bundle Matrix (recommended for live updates)** | [`server/tools/bundle_manager.py`](../../server/tools/bundle_manager.py) | Ongoing song/fan-chart drops, alpha testing, fast rollbacks | Tiny 1-hop delta (`delta_from_*.cb`), reusing untouched `.cb` head parts | Atomic `bundle_registry.json` hot-reload (no restart) |

Both tools share the exact same 64-byte catalogue HMAC key format (`catalogue.key` from [Chapter 6](06-build-android-client.md)), and `bundle_manager.py import-existing` imports any full root produced by `build_content_bundle.py` without rebuilding it.

## Release rules you should not break

1. **Strict 4-segment wire versions only (`7.3.1.<N>`):** never emit 5-segment versions like `7.3.1.2.1` or leading zeros like `7.3.1.02`. Bump the 4th integer monotonically (`7.3.1.1` -> `7.3.1.2` -> `7.3.1.20` -> `7.3.1.21`). `bundle_manager.py` allocates base-10 wire slots automatically (`v2` -> `7.3.1.20`, `v2.1` -> `7.3.1.21`).
2. **Never overwrite an active bundle on R2:** Cloudflare caches `/bundle/*` for a full year (Chapter 5). Overwriting an existing `.json` or `.cb` in place poisons client hashes and destroys rollback. Every release writes to a fresh versioned path.
3. **Sign with the exact APK catalogue HMAC key:** pass the same 64-byte `--catalogue-key` file embedded into your APK in Chapter 6 (or extract it straight from your built APK via `--apk-path` in `bundle_manager.py`). Every manifest—full root **and** delta—must carry valid `pathToDetails` HMACs for `songs/songlist`, `songs/packlist`, and `songs/unlocks` **plus the complete target `pathToHash` map**; otherwise the client stops with `-1013`.
4. **Never chain multi-hop deltas:** `/game/content_bundle` always returns at most 1 item (`len(orderedResults) <= 1`). Bundle Matrix generates direct 1-hop deltas from each track anchor and falls back to full root automatically whenever a delta reaches 70% of full-root size (`--delta-cutoff 0.70`).
5. **256 MiB part ceiling & unlimited packs:** both builders default to 256 MiB per `.cb` partition, and `libakaine_packs73.so` lifts the stock 100-pack cap so pack count is unbounded.

---

## Option A: Standalone full-root release (`scripts/build_content_bundle.py`)

Use this when bringing a server online for the first time or if you want a single pinned manifest in `config.py`.

### A1. Prepare source and overlay folders

Put your verified `7.3.1` baseline root (`<prefix>.json` manifest plus `<prefix>_0.cb`, `<prefix>_1.cb`, ...) in `$workRoot\bundle-source\`, and put only added or modified files in `$workRoot\bundle-overlay\` using bundle-relative paths (`songs/songlist`, `songs/packlist`, `songs/dl_<id>/1080_base.jpg`, `img/...`).

### A2. Build and self-verify the full root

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

The script verifies every baseline span hash, cross-checks `songs/songlist` against `songs/packlist`, signs all three `pathToDetails` entries with HMAC-SHA256, writes `<alias>.json` + `<alias>_0.cb ...`, reads every output byte back to verify SHA-256, and writes `build-report.json` and `ready-manifest.json`. Stop if the exit code is non-zero.

### A3. Upload to flat `bundle/` on R2

Upload **both** `<alias>.json` and every `<alias>_*.cb` file into the flat `bundle/` prefix of your R2 bucket (matching `BUNDLE_DOWNLOAD_LINK_PREFIX_APP_OVERRIDES['7.3.1'] = 'https://assets.example.com/bundle/'` and Chapter 5's `/bundle/` Cache Rule), then verify `HTTP 200` and byte sizes against `build-report.json`:

```bash
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1.json"
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1_0.cb"
```

### A4. Activate on the game server

Copy `<alias>.json` into `server/database/bundle/`, update `database/songs/songlist` and `database/client_catalogs/7.3.1/packlist`, then update `server/config.py`:

- `FRESH_INSTALL_APP_BUNDLE_OVERRIDES = {'7.3.1': '7.3.1.2'}` (the 4-segment `versionNumber` inside the manifest)
- `BUNDLE_DOWNLOAD_LINK_PREFIX_APP_OVERRIDES = {'7.3.1': 'https://assets.example.com/bundle/'}`
- `DYNAMIC_CLIENT_7_3_CATALOG_EPOCH = '7.3.1.2'`
- the four pinned SHA-256 hashes (`SONGLIST_7_3_SHA256`, `SONG_METADATA_7_3_SHA256`, `DYNAMIC_CLIENT_7_3_PACKLIST_SHA256`, and `BUNDLE_MANIFEST_7_3_SHA256`)

Validate with `tools.check_content` before restarting `systemd`:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

Do not restart until `tools.check_content` prints `7.3.1 content ready`. To roll back an Option A release, restore the previous manifest, catalogue files, and `config.py` pins, re-run `tools.check_content`, and restart `arcaea-server.service`.

---

## Option B: Bundle Matrix delta releases (`server/tools/bundle_manager.py`)

Once players are live, forcing everyone to re-download hundreds of megabytes just to add one song or tweak `songlist` gets painful fast. Bundle Matrix solves four things at once:

- **Tail-Partition Reuse:** untouched base `.cb` partitions keep their original R2 URL and SHA-256 verbatim across releases, while mutable files (`songs/songlist`, `songs/packlist`, `songs/unlocks`) pack into a small `tail_*.cb` at the end.
- **Direct-Jump Anchor Deltas:** every release emits 1-hop `delta_from_<wire>.json` + `.cb` files from each track anchor (`v1 -> v3`, `v2 -> v3`) and simulates every delta byte-for-byte before writing it so `-1013` bugs fail locally on your PC, not on players' phones.
- **Zero-restart hot-reload:** `server/core/bundle_matrix.py` watches `bundle_registry.json` by `(st_mtime_ns, st_size)` and swaps routes in memory with no `systemd` restart. If a corrupt file ever hits disk, the server logs an error and keeps serving the last known-good snapshot.
- **Alpha canary channel & instant rollback:** test a new release on your own device (`alpha` channel, gated by `DeviceId` allowlist so headers cannot be spoofed), promote `alpha -> prod` in under a second, or rescue broken devices with `--evacuate`.

### B1. Import your existing baseline once (`import-existing`)

Register the full-root bundle already live on R2 into a local workspace (`$workRoot\bundle-workspace`) without re-packing or re-uploading anything:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
$ws       = "$workRoot\bundle-workspace"
Set-Location $repoRoot

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws import-existing `
    --track android-online `
    --label v1 `
    --bundle-dir "$workRoot\bundle-source" `
    --cdn-base-url "https://assets.example.com/bundle" `
    --catalogue-key "$workRoot\keys\catalogue.key" `
    --channel prod
```

This writes `$ws\bundle_registry.json` and `$ws\android-online\v1\tree_index.json`, verifies all catalogue hashes + HMAC tags, and marks `v1` as both the active `prod` release and a delta anchor.

### B2. Build a delta release and verify every upgrade path

Put only your changed/added files into `$workRoot\bundle-overlay\` (`songs/songlist`, `songs/packlist`, `songs/dl_<song_id>/...`), then build `v2` onto the `alpha` channel first:

```powershell
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws build `
    --track android-online `
    --label v2 `
    --base v1 `
    --overlay "$workRoot\bundle-overlay" `
    --cdn-base-url "https://assets.example.com/bundle" `
    --catalogue-key "$workRoot\keys\catalogue.key" `
    --channel alpha `
    --add-anchor

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws verify
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws matrix-test --track android-online --release v2
```

Check the output:
- `reused X/Y parts` confirms head partitions from `v1` were reused without copying or re-uploading them.
- `matrix-test` simulates fresh installs (`0.0.0`), legacy clients (`7.1.0.1`), `v1` clients (direct `DELTA`), already-updated clients (`NOOP (0 B)`), and spoofed `Akaine-Channel: alpha` headers, verifying every case stays at `<= 1` hop.

### B3. Upload new release objects and enable `BUNDLE_REGISTRY_PATH`

Preview the exact objects to upload first (reused `v1` head `.cb` files are automatically skipped):

```powershell
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws publish `
    --track android-online `
    --release v2 `
    --dry-run
```

You can upload automatically with the built-in pure-stdlib R2 SigV4 uploader (it checks `HEAD` to skip immutable objects, uploads only new manifests + tail/delta `.cb` files, probes every public CDN URL for exact byte size, and atomically pushes `bundle_registry.json` over SSH):

```powershell
# Set R2 and SSH details in your current shell (or pass --env-file C:\AkaineWork\keys\deploy.env)
$env:AKAINE_R2_ENDPOINT          = "https://<account-id>.r2.cloudflarestorage.com"
$env:AKAINE_R2_BUCKET            = "<your-r2-bucket>"
$env:AKAINE_R2_ACCESS_KEY_ID     = "<r2-access-key-id>"
$env:AKAINE_R2_SECRET_ACCESS_KEY = "<r2-secret-access-key>"

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws publish `
    --track android-online `
    --release v2 `
    --channel alpha `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem" `
    --remote-registry-path /srv/akaine/repo/server/database/bundle/bundle_registry.json
```

Prefer manual uploads instead of giving the CLI R2/SSH credentials? Upload the files listed by `--dry-run` from `$ws\android-online\v2\` into `bundle/android-online/v2/` on R2, then `scp` `$ws\bundle_registry.json` to `/srv/akaine/repo/server/database/bundle/bundle_registry.json` (ensure `akaine:akaine` owns it).

**One-time server switch to Bundle Matrix mode:** edit `/srv/akaine/repo/server/config.py` and set:

```python
BUNDLE_REGISTRY_PATH = './database/bundle/bundle_registry.json'
```

Validate with `tools.check_content` (it prints `7.3.1 content ready: 7.3.1.<N> (matrix), ...`) and restart `arcaea-server.service` **once**:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

After this one-time switch, pushing an updated `bundle_registry.json` takes effect immediately with **no server restart**. (If a release also adds new songs or changes `song_metadata.json` / server `songlist` / `packlist`, update those server files and their SHA-256 pins in `config.py` first before promoting the bundle to `prod`.)

### B4. Canary test on `alpha`, then promote to `prod` (`<1s`)

Add your test account's `DeviceId` (looked up from SQLite over SSH, or pass `alpha add-device --device-id <id>`), verify the live download and gameplay on your own phone, then promote `alpha -> prod`:

```powershell
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws alpha add-user `
    --username TestPlayer `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"

# Open your Akaine 7.3.1 APK -> confirm delta downloads once with no -1013 -> playtest new chart

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws promote `
    --track android-online `
    --from alpha `
    --to prod `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"
```

### B5. Instant rollback: soft pointer vs `--evacuate`

Every registry mutation automatically archives the previous snapshot under `history/`. Choose the rollback mode that matches the blast radius:

- **Soft rollback (`<1s`):** flips `channels.prod` back to `v1` immediately. Stops any new player from downloading `v2`, with zero R2 uploads.
- **Evacuation rollback (`<5s`, `--evacuate`):** Arcaea clients ignore lower `contentBundleVersion` numbers, so players who **already** installed a broken `v2` (`7.3.1.20`) will not downgrade on a soft rollback. `--evacuate` mints the next monotonic wire version (`7.3.1.21`, labeled `v1-rb1`), reuses 100% of `v1`'s existing `.cb` head parts on R2, lists `7.3.1.1` in `equivalent_versions` so healthy `v1` players download `0 B`, and uploads a tiny reverse-delta (`delta_from_7.3.1.20`) that cleanly reverts broken `v2` devices back to byte-exact `v1` content.

```powershell
# Soft rollback (<1s): stop new upgrades immediately
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws rollback `
    --track android-online `
    --channel prod `
    --to v1 `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"

# Evacuation rollback (<5s): rescue players already stuck on broken v2
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws rollback `
    --track android-online `
    --channel prod `
    --to v1 `
    --evacuate `
    --cdn-base-url "https://assets.example.com/bundle" `
    --catalogue-key "$workRoot\keys\catalogue.key" `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"
```
