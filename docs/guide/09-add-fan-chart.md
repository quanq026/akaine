# Chapter 9: Add a fan chart and place it in a pack

English | [Tiếng Việt](vi/09-add-fan-chart.md)

![Fan chart dual pipeline](../images/guides/09-fan-chart-dual-pipeline.svg)

Adding a playable native fan chart in Akaine 7.3.1 touches **two synchronized lanes**:

1. **Catalogue & selector lane (Content Bundle):** `songs/songlist`, `songs/packlist`, pack banners, plus each song's selector assets under `songs/dl_<song_id>/` (`1080_base.jpg`, `1080_base_256.jpg`, `preview.ogg`) built into a new `7.3.1.<N>` bundle via `scripts/build_content_bundle.py` (standalone full root) or `server/tools/bundle_manager.py` (Bundle Matrix delta release).
2. **Per-song download lane (Server / R2):** `base.ogg`, `0.aff`/`1.aff`/`2.aff`/`3.aff` (optionally AKFC-encrypted), optional custom `*.wav` arc-FX, and optional Video BGA (`video_1080.mp4`, `video_720.mp4`, or `video.mp4`), indexed in `server/database/song_metadata.json`, `server/database/arcaea_database.db` (`chart` table), and `private/asset-manifest.json` on R2 (when using the protected-assets Worker).

## 7.3.1 fan-chart features built into the client

- **Mod sidebar category:** put fan charts in `xd_fan_album` (or your custom fan pack) with `"section": "variety"` in `songs/packlist`. `libakaine_mod73.so` promotes `xd_fan_album` into section `8` (**Mod** tab) at runtime without breaking stock `packlist` parsing.
- **4th difficulty slot (`BYD` / `ETR`):** any song with `ratingClass == 3` and `rating > 0` registers for the 4th-slot toggle via `byd_registry_gate`. Always set `"world_unlock": false` on `ratingClass == 3` fan charts so the client does not lock them behind a World map.
- **April Fools AFF syntax:** unlocked natively at `0x1816c00` year-round.
- **Native Video BGA:** include `video_1080.mp4` (or `video_720.mp4` / `video.mp4`) in the download folder and in `song["additional_files"]`; `gates/video_bga_gates.S` plays it automatically.
- **Custom arc-FX `.wav`:** declare extra `.wav` files in `song["additional_files"]` so the client downloads them; `libakaine_wav73.so` routes `dl_<song>/<name>.wav` from cache and substitutes a silent WAV if one is missing.

## Step 1: Prepare the song assets

Pick a lowercase ASCII `song_id` matching `^[a-z0-9_]+$` (for example `myfanchart`) and split its assets into the two lanes:

- **For the Content Bundle (`$workRoot\bundle-overlay\songs\dl_myfanchart\`):**
  - `1080_base.jpg` (`768x768`) and `1080_base_256.jpg` (`384x384`)
  - `preview.ogg` (Ogg Vorbis 44.1 kHz stereo preview clip)
- **For per-song download (R2 / server `songs/myfanchart/`):**
  - `base.ogg` (Ogg Vorbis 44.1 kHz stereo full track)
  - Chart files (`0.aff`, `1.aff`, `2.aff`, and/or `3.aff`)
  - Optional `*.wav` SFX and `video_1080.mp4` / `video_720.mp4` / `video.mp4`

## Step 2: Encrypt `.aff` charts with AKFC (optional)

If your APK includes `libakfcloader.so` ([Chapter 6](06-build-android-client.md)), encrypt each `.aff` using `akfc_public.pem` and save the `--receipt` JSON so you have the exact plaintext MD5 for Step 3:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
Set-Location $repoRoot

.\.venv\Scripts\python scripts\encrypt_akfc_aff.py `
    --source "$workRoot\staging\myfanchart\2.aff" `
    --public-key "$workRoot\keys\akfc_public.pem" `
    --song-id "myfanchart" `
    --file-name "2.aff" `
    --output "$workRoot\staging\myfanchart_akfc\2.aff" `
    --receipt "$workRoot\staging\myfanchart_akfc\2.aff.receipt.json"
```

Keep plaintext `.aff` sources off the server and R2—only upload the encrypted `.aff` output.

## Step 3: Update `songlist`, `packlist`, `song_metadata.json`, and `arcaea_database.db`

1. **`songs/songlist` and `songs/packlist`:**
   - Add the song entry to `songs/songlist` with `"remote_dl": true`, `"set": "xd_fan_album"` (or another valid pack ID in `songs/packlist`), `"world_unlock": false` on any `ratingClass == 3` difficulty, and `"additional_files": [...]` listing any custom `*.wav` or `video*.mp4` files the client must download alongside `base.ogg` and `.aff`.
   - In `songs/packlist`, declare `"id": "xd_fan_album"` with `"section": "variety"` (runtime Mod promotion moves it to the 6th **Mod** tab).
2. **`server/database/song_metadata.json`:**
   - `DownloadList` expects **only** `files` and `hashes` (32-char lowercase hex MD5), with **no** jackets, `preview.ogg`, byte sizes, or SHA-256 fields:

```json
"myfanchart": {
  "files": ["base.ogg", "2.aff"],
  "hashes": {
    "base.ogg": "<32-hex-md5-of-base.ogg>",
    "2.aff": "<32-hex-md5-of-PLAINTEXT-2.aff>"
  }
}
```

   - **Important:** Even when uploading an AKFC-encrypted `2.aff`, `hashes["2.aff"]` MUST be the **plaintext** `.aff` MD5 (`report["source"]["md5"]` from `2.aff.receipt.json`), never the ciphertext MD5. Include every custom `.wav` and `.mp4` listed in `additional_files` here as well.
3. **Chart constants in `server/database/arcaea_database.db`:**
   - Insert or update the song row in the `chart` table (`rating * 10`, using `-1` for unused difficulties) so `ptt_v7` scores and Potential calculate cleanly:

```sql
INSERT OR REPLACE INTO chart
  (song_id, name, rating_pst, rating_prs, rating_ftr, rating_byn, rating_etr)
VALUES
  ('myfanchart', 'My Fan Chart', -1, -1, 104, -1, -1);
```

## Step 4: Upload assets, refresh Worker manifest, and release the bundle

1. Upload the playable download folder (`myfanchart/`) to your R2 bucket (`private/songs/myfanchart/` if protected, or `songs/myfanchart/` if public; or `/srv/akaine/repo/server/database/songs/myfanchart/` if serving from Lightsail).
2. If you use the Cloudflare protected-assets Worker, add `"myfanchart": ["base.ogg", "2.aff"]` (plus any custom `.wav`/`.mp4`) to `private/asset-manifest.json` and upload it to R2 (the Worker picks up changes within 60 seconds).
3. Copy the updated `songs/songlist`, `songs/packlist`, and `songs/dl_myfanchart/` selector assets (`1080_base.jpg`, `1080_base_256.jpg`, `preview.ogg`) into `$workRoot\bundle-overlay\`, then build and publish the new `7.3.1.<N>` release via [Chapter 7](07-build-release-content-bundle.md) (either a standalone full root or a small Bundle Matrix delta). Sync server `songlist` / `packlist` / `song_metadata.json` and their `config.py` SHA-256 pins, then validate and restart the server:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
```

## Step 5: Live playtest checklist

1. Launch your signed Akaine 7.3.1 APK and confirm the new `7.3.1.<N>` bundle installs once with no `-1013` or restart loop.
2. Open Pack Select -> **Mod** (or your target pack), pick `myfanchart`, and check jacket display plus `preview.ogg`.
3. Download the chart (confirm the download icon clears instead of looping), play through to Result, and verify score save and Best 50 Potential on the server.
