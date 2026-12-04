# Chapter 8: Lessons and failures from building Akaine 7.3.1

English | [Tiếng Việt](vi/08-lessons-and-failures.md)

![Akaine diagnostic map](../images/guides/08-diagnostic-map.svg)

Every safety check in `akaine_build`, `build_content_bundle.py`, and `server/` exists because of a real failure encountered while bringing up Arcaea `7.3.1` (`1210500`) in production. Use this map to diagnose issues quickly instead of guessing.

## 1. Content bundle `-1013` and infinite download loops

- **Symptom:** The client downloads the bundle repeatedly or stops with `-1013`.
- **Root causes:**
  1. `pathToDetails` in the bundle manifest was signed with a different 64-byte HMAC key than the key embedded into the APK (`catalogue_auth`).
  2. The `songs/songlist` or `songs/packlist` files on the server do not match the files inside the bundle (`tools.check_content` catches SHA-256 drift before restart).
  3. An active R2 bundle part was overwritten in place instead of publishing a new immutable alias.
- **Fix:** Always pass the same `--catalogue-key` file to both `python -m akaine_build build` and `scripts/build_content_bundle.py`, always publish a new version (`7.3.1.x`) and alias, and always run `python -m tools.check_content` before restarting `arcaea-server.service`.

## 2. API base URL length ceiling (31 ASCII bytes)

- **Symptom:** `akaine_build build` rejects `--api-url`.
- **Root cause:** `libcocos2dcpp.so` stores the base API URL inside a static pure-XOR obfuscated buffer (`routes.shared_api`) with a 32-byte keystream prefix (`31` ASCII bytes + null terminator).
- **Fix:** Keep your API host concise (for example `https://api.example.com/` is 24 bytes). Login URLs live in a separate assembly gate (`routes_gates.S`) and do not share the 31-byte cap.

## 3. Android 15+ 16 KB ELF page alignment & `W^X`

- **Symptom:** The APK installs on older Android devices but crashes immediately on launch on Android 15+ 16 KB page-size devices (`dlopen failed: ... is not 16 KB aligned`).
- **Root cause:** Extending `PHDR[1]` by a non-16 KB multiple or omitting `-Wl,-z,max-page-size=16384` / `zipalign -P 16`.
- **Fix:** `akaine_build` inserts exact `0x4000` multiples into the `PHDR[1]` VA gap, enforces `0x4000` `PT_LOAD` alignment + `W^X` on every compiled `.so`, and verifies `zipalign -c -P 16 4` automatically.

## 4. Missing fan-chart `.wav` SFX (`libfmodProvider` `SIGABRT`)

- **Symptom:** Entering a custom fan chart crashes natively inside FMOD when an arc-FX `.wav` file is missing or unreadable.
- **Root cause:** `libfmodProvider.so` throws an unhandled C++ exception when `FMOD::System::createSound` fails on a custom `dl_<song>/<file>.wav`.
- **Fix:** `libakaine_wav73.so` dynamically resolves `dl_<song>/*.wav` from app cache and transparently falls back to a valid 172-byte silent PCM WAV (`_akaine_silent.wav`) on failure.

## 5. Pack Append missing overlay texture crash (`NULL` `Sprite::create`)

- **Symptom:** Opening Pack Select in an unpurchased or offline state crashes natively when rendering Pack Append overlays.
- **Root cause:** Stock `Sprite::create` returns `nullptr` when an append overlay asset is missing, and the caller immediately dereferences the pointer.
- **Fix:** `sprite_create_overlay_safe` in `gates/classic_gates.S` intercepts both overlay call sites (`0xc2c044`, `0xd5d658`) and falls back to `img/songselect/append_overlay_backshape.png`.

## 6. Hard / Nullified gauge 0-HP `TRACK COMPLETE` race

- **Symptom:** Missing the very last note on a Hard-family gauge (including Lacrymira Nullified) can show `0` HP alongside `TRACK COMPLETE`.
- **Root cause:** Song-end finish order allows `hp <= 0.0f` to enter `Result::init` without setting the lost flag, or floors `0.0f < hp < 1.0f` to `0`.
- **Fix:** `libakaine_perf73.so` hooks `Result::init` (`0x1bb0cc0 + 0x10`) to force `TRACK LOST` when `hp <= 0.0f` on Hard gauges and clamp survived fractional `hp` up to `1.0f`.

## 7. Anomaly transition missing target chart

- **Symptom:** Triggering an Anomaly transition (`axiumcrisis` -> `grievouslady`, `etherstrike` -> `fractureray`) crashes if the target song was never downloaded.
- **Root cause:** The client only requested the source song's download list.
- **Fix:** `server/core/download.py` automatically expands Anomaly source downloads to include the target chart, and `libakaine_replay73.so` verifies target song readiness before arming Anomaly Replay.

## 8. Quick server & TLS triage commands

When clients cannot connect, isolate local server health from nginx/Cloudflare before editing configs:

```bash
sudo systemctl status arcaea-server.service --no-pager
sudo journalctl -u arcaea-server.service -n 80 --no-pager
curl --fail --silent --show-error http://127.0.0.1:18080/
curl --head --fail --silent --show-error https://api.example.com/
```
