# Chapter 8: Lessons and failures from building Akaine 7.3.1

English | [Tiếng Việt](vi/08-lessons-and-failures.md)

![Akaine diagnostic map](../images/guides/08-diagnostic-map.svg)

Every guard inside `akaine_build`, `build_content_bundle.py`, and `server/` came out of something that actually broke while bringing Arcaea `7.3.1` (`1210500`) online. Use this map to narrow down failures fast instead of editing configs blind.

## 1. Content bundle `-1013` and infinite download loops

- **What you see:** The client re-downloads the bundle over and over, or stops dead with `-1013`.
- **Why it happens:**
  1. `pathToDetails` in the bundle manifest was signed with a different 64-byte HMAC key than the key embedded into the APK (`catalogue_auth`).
  2. `songs/songlist` or `songs/packlist` on the server drifted from the files inside the bundle (`tools.check_content` blocks this before restart).
  3. Someone overwrote an active R2 bundle file in place while Cloudflare was still serving a 1-year cached copy.
  4. A hand-crafted delta manifest emitted a partial `pathToHash` instead of the full target file map, or used a 5-segment version (`7.3.1.2.1`) instead of 4 segments (`7.3.1.21`).
- **Fix:** Pass the exact same `--catalogue-key` file to both `python -m akaine_build build` and `scripts/build_content_bundle.py` / `server/tools/bundle_manager.py`, validate delta releases with `bundle_manager.py verify` + `matrix-test` before uploading, never overwrite live R2 objects, and run `python -m tools.check_content` before restarting `arcaea-server.service`. If clients already installed a bad release, use `bundle_manager.py rollback --evacuate` ([Chapter 7](07-build-release-content-bundle.md)) instead of lowering `versionNumber`.

## 2. The 31-byte API base URL ceiling

- **What you see:** `akaine_build build` refuses `--api-url`.
- **Why it happens:** `libcocos2dcpp.so` stores the shared API base inside a static XOR buffer (`routes.shared_api`) with a 32-byte keystream (`31` ASCII bytes + null byte).
- **Fix:** Keep your API base short (`https://api.example.com/` is 24 bytes). `--login-url` lives in its own assembly gate (`routes_gates.S`) and does not share the 31-byte cap.

## 3. Android 15+ 16 KB ELF page alignment and `W^X`

- **What you see:** The APK runs fine on older phones, then crashes immediately on Android 15+ 16 KB devices (`dlopen failed: ... is not 16 KB aligned`).
- **Why it happens:** Growing `PHDR[1]` by a non-16 KB multiple, or skipping `-Wl,-z,max-page-size=16384` / `zipalign -P 16`.
- **Fix:** `akaine_build` inserts exact `0x4000` multiples into the `PHDR[1]` VA gap, checks `0x4000` `PT_LOAD` alignment + `W^X` on every built `.so`, and runs `zipalign -c -P 16 4` automatically.

## 4. Missing fan-chart `.wav` SFX (`libfmodProvider` `SIGABRT`)

- **What you see:** Loading a custom fan chart crashes natively inside FMOD when an arc-FX `.wav` is missing or unreadable.
- **Why it happens:** `libfmodProvider.so` throws an uncaught C++ exception when `FMOD::System::createSound` fails on `dl_<song>/<file>.wav`.
- **Fix:** `libakaine_wav73.so` resolves `dl_<song>/*.wav` from app cache and transparently substitutes a valid 172-byte silent PCM WAV (`_akaine_silent.wav`) if the file is absent.

## 5. Pack Append missing overlay texture crash (`NULL` `Sprite::create`)

- **What you see:** Opening Pack Select offline or without owning an append pack triggers a native crash.
- **Why it happens:** Stock `Sprite::create` returns `nullptr` when an append overlay texture is missing and the caller dereferences it immediately.
- **Fix:** `sprite_create_overlay_safe` in `gates/classic_gates.S` intercepts both overlay call sites (`0xc2c044`, `0xd5d658`) and falls back to `img/songselect/append_overlay_backshape.png`.

## 6. Hard / Nullified gauge 0-HP `TRACK COMPLETE` race

- **What you see:** Missing the very last note on a Hard-family gauge (including Lacrymira Nullified) can show `0` HP with `TRACK COMPLETE`.
- **Why it happens:** Finish ordering lets `hp <= 0.0f` reach `Result::init` without setting the lost flag, or rounds `0.0f < hp < 1.0f` down to `0`.
- **Fix:** `libakaine_perf73.so` hooks `Result::init` (`0x1bb0cc0 + 0x10`) to force `TRACK LOST` at `hp <= 0.0f` on Hard gauges and clamp surviving fractional HP up to `1.0f`.

## 7. Anomaly transition missing target chart

- **What you see:** Triggering an Anomaly (`axiumcrisis` -> `grievouslady`, `etherstrike` -> `fractureray`) crashes if the destination chart was never downloaded.
- **Why it happens:** The client only requested downloads for the source song.
- **Fix:** `server/core/download.py` expands Anomaly source downloads to pull the target song automatically, and `libakaine_replay73.so` checks target readiness before arming Anomaly Replay.

## 8. Two silent traps to watch out for

- **AKFC MD5 mismatch in `song_metadata.json`:** `DownloadList` compares against the **plaintext** `.aff` MD5 (`report["source"]["md5"]` from `encrypt_akfc_aff.py`), never the encrypted AKFC container's MD5. Putting the ciphertext hash in `song_metadata.json` leaves the song stuck in a download loop.
- **SQLite `WAL` mode:** Do not switch `arcaea_database.db` or `discord_bot.db` to `WAL`. `BotRepository.create_account` uses an atomic `ATTACH DATABASE` transaction across both files and intentionally refuses to run in `WAL` mode.

## 9. Quick server & TLS triage commands

Isolate local Python health from nginx and Cloudflare before touching any config file:

```bash
sudo systemctl status arcaea-server.service --no-pager
sudo journalctl -u arcaea-server.service -n 80 --no-pager
curl --fail --silent --show-error http://127.0.0.1:18080/
curl --head --fail --silent --show-error https://api.example.com/
```
