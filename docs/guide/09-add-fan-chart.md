# Chapter 9: Add a fan chart and place it in a pack

English | [Tiếng Việt](vi/09-add-fan-chart.md)

![Fan chart dual pipeline](../images/guides/09-fan-chart-dual-pipeline.svg)

A playable native fan chart in Akaine 7.3.1 travels through **two synchronized lanes**:

1. **Catalogue & jacket lane (Content Bundle):** `songs/songlist`, `songs/packlist`, and optional pack/jacket imagery shipped in a new `7.3.1.x` bundle built with `scripts/build_content_bundle.py`.
2. **Per-song download lane (Server / R2):** `base.ogg`, `preview.ogg`, `0.aff`/`1.aff`/`2.aff`/`3.aff` (optionally AKFC-encrypted), `1080_base.jpg`, `1080_base_256.jpg`, optional custom `*.wav` arc-FX, and optional Video BGA (`video_1080.mp4`, `video_720.mp4`, or `video.mp4`), indexed in `server/database/song_metadata.json` and `server/database/arcsong.db`.

## Supported 7.3.1 fan-chart features

- **Mod category:** set `"pack_parent"` or place your custom pack in the `Mod` category so it appears cleanly under the 6th sidebar tab (`libakaine_mod73.so`).
- **4th difficulty slot (`BYD` / `ETR`):** any song with a `ratingClass == 3` entry and `rating > 0` automatically registers for the 4th-slot toggle via `byd_registry_gate`.
- **April Fools AFF syntax:** unlocked natively at `0x1816c00` without date restrictions.
- **Native Video BGA:** include `video_1080.mp4` (and/or `video_720.mp4`, `video.mp4`) in the song's download folder; `gates/video_bga_gates.S` automatically detects and plays it.
- **Custom arc-FX `.wav`:** `libakaine_wav73.so` loads custom `dl_<song>/<name>.wav` files from cache and falls back silently if an optional `.wav` is missing.

## Step 1: Prepare and validate the song folder

Create a clean song folder named after your lowercase alphanumeric `song_id` (for example `myfanchart`):

- `base.ogg` (Ogg Vorbis 44.1 kHz stereo) and `preview.ogg`
- `1080_base.jpg` (`512x512`) and `1080_base_256.jpg` (`256x256`)
- Chart files (`0.aff`, `1.aff`, `2.aff`, and/or `3.aff`)
- Optional `*.wav` SFX and `video_1080.mp4` / `video_720.mp4` / `video.mp4`

## Step 2: Encrypt `.aff` charts with AKFC (optional)

If your APK was built with `libakfcloader.so` ([Chapter 6](06-build-android-client.md)), encrypt each `.aff` file using the public key derived from your operator RSA-3072 key (`akfc_private.pem`):

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
Set-Location $repoRoot

.\.venv\Scripts\python scripts\encrypt_akfc_aff.py `
    --private-key "$workRoot\keys\akfc_private.pem" `
    --song-id "myfanchart" `
    --difficulty 2 `
    --input "$workRoot\staging\myfanchart\2.aff" `
    --output "$workRoot\staging\myfanchart_akfc\2.aff"
```

Keep plaintext `.aff` sources outside the server and R2; upload only the AKFC-encrypted `.aff` files to your server/R2 song directory.

## Step 3: Update `songlist`, `packlist`, and `song_metadata.json`

1. Add the song entry to `songs/songlist` (with `remote_dl: true`, matching `set` pointing to a valid pack ID in `songs/packlist`, and accurate `difficulties` / `rating` values).
2. Add the chart constants to your server's `arcsong.db` (`charts` table) so Potential (`ptt_v7`) calculates correctly on score submission.
3. Add every downloadable file (`base.ogg`, `2.aff`, jackets, optional `.wav` and `.mp4`) with its exact byte size and MD5/SHA-256 to `server/database/song_metadata.json`.

## Step 4: Upload song files and release the updated 7.3.1 bundle

1. Upload the song directory (`myfanchart/`) to your R2 song bucket (or `/srv/akaine/repo/server/database/songs/myfanchart/` if serving directly from Lightsail).
2. Place the updated `songs/songlist` and `songs/packlist` into `$workRoot\bundle-overlay\songs\`.
3. Build, upload, and activate the new `7.3.1.x` bundle following [Chapter 7](07-build-release-content-bundle.md):

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
```

## Step 5: Live playtest checklist

1. Launch your signed Akaine 7.3.1 APK and allow the new `7.3.1.x` bundle update to complete cleanly (zero `-1013` or restart loops).
2. Open Pack Select -> **Mod** (or your target pack), select `myfanchart`, verify jacket and `preview.ogg` playback.
3. Download the song, play the chart through to the Result screen, and confirm score submission and Potential calculation succeed on the server.
