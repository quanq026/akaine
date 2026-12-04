# Arcaea 7.3.1 ARM64 patch source

| Folder | Source |
| --- | --- |
| [native](native/) | Menu news limit, WAV playback, Mod UI, replay behavior, and 120 FPS rendering optimizations |
| [android](android/) | Android bindings for dynamic packs, WAV playback, and API 30+ frame rate pacing |
| [cli](cli/) | Device-side semantic CLI and scene actions |

The original ARM64 package is Arcaea 7.3.1, build 1210500.
[Download the ARM64 XAPK on APKPure](https://d.apkpure.net/b/XAPK/moe.low.arc?versionCode=1210500&nc=arm64-v8a&sv=24).
The input verifier in [akaine_build](../../akaine_build/android.py) checks the
XAPK, merges its five modules and verifies the merged APK hash.

This is a source checkpoint. The native modules still need generated ABI
headers and a public packaging step. See the [client input guide](../../docs/guide/06-build-android-client.md) to prepare the original package.

## r5 bugfix notes

- **Lagrange (partner ID `45`) skill bypass** (`libcocos2dcpp.so`):
  - `0x14e1bc8`: `01030054` -> `18000014` (`b #0x14e1c28`, UI gate)
  - `0x1a049f0`: `41030054` -> `1a000014` (`b #0x1a04a58`, gameplay gate)
  - Preserves partner level, uncapped, Skill Seal, and `replay_pins` checks.
- **Anomaly transition crash fix** (`axiumcrisis` -> `grievouslady`, `etherstrike` -> `fractureray`):
  - Server `DownloadList.add_songs()` in `server/core/download.py` automatically expands requested Anomaly source songs to include their unlocked target charts.
  - Client `native/official_code73.h` checks `target_song_ready()` via `0x1a3a2bc` in `official_init()` before arming Anomaly Replay if target song files are absent locally.

## r6-perf 120 FPS notes

- `android/AkainePerf73.smali`: Syncs Android API 30+ `Surface.setFrameRate(120.0f | 60.0f, FRAME_RATE_COMPATIBILITY_FIXED_SOURCE)` in `onSurfaceCreated` and `setAnimationInterval`, and exposes JNI hooks for `libakaine_perf73.so`.
- `native/akaine_perf73.cpp`: Preserves `r5` `libcocos2dcpp.so` bit-for-bit; adds orthographic viewport AABB cell culling on `PackSelectionCell` (`64px`), `SongGroupCell` (`48px`/`120px`), and `SongSelectionCell` (`96px`), FNV-1a static bypass for `SongListLayer::visit` (`0x1b77930` -> `Layout::visit` `0xaba3cc`), full-buffer `GL_ARRAY_BUFFER` driver orphaning (`glBufferSubData` -> `glBufferData(..., GL_STREAM_DRAW)`), and `clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME)` 60Hz native frame pacer (`paceCap60`).

## r7 & r8 bugfix notes

- `native/akaine_perf73.cpp` (`mode=production-r8`):
  - **Song Select stale/overlapping cells:** Removed `SongListLayer::visit` layout-skip cache and `SongGroupCell::visit` container culling while retaining `PackSelectionCell` (`160px`) / `SongSelectionCell` (`180px`) viewport culling, VBO orphaning, and 60Hz/120Hz frame pacing.
  - **Unplayable / stub difficulty guard:** Fail-closed vtable hooks on difficulty button closure (`0x1ba9358 + 0x30 -> 0x803320`) and `SongSelectScene` delegate thunk (`0x1b74518 + 0x30 -> 0x16a1780`) reject `rating <= 0`, missing, stub (`<48B`), or truncated/corrupt AKFC charts and redirect cleanly to a playable difficulty.
  - **Hard / Nullified 0-HP `TRACK COMPLETE` fix:** Fail-closed vtable hook on `Result::init` (`0x1bb0cc0 + 0x10 = 0x1bb0cd0 -> 0x96a630`) for Hard-family gauges (`mode == 2` and `6..13`, including Lacrymira (Nullified) `mode == 11`): forces `hp = -1.0f` and `Result + 0xb7 = 1` (`TRACK LOST`) when the song-end miss race leaves `hp <= 0.0f`, and clamps survived fractional `0.0f < hp < 1.0f` to `1.0f` so integer floor health never displays `0 + TRACK COMPLETE`.
- `native/wave_bridge73.cpp`:
  - Resolves custom `dl_<song>/<file>.wav` paths dynamically and falls back to a valid 172-byte silent PCM WAV (`_akaine_silent.wav`) on FMOD `createSound` failure so missing arc-FX `.wav` files never trigger `libfmodProvider` `SIGABRT`.

## r9-features notes

- **April Fools AFF syntax unlock** (`libcocos2dcpp.so`):
  - `0x1816c00`: `mov w0, #1; ret` enables custom April Fools AFF commands (`scenecontrol`, camera/flick/timing extensions) outside the stock date gate.
- **Native Video BGA support** (`native/r9_video_bga73.S`):
  - Hooks `0x7a9d40`, `0xa463d8`, and `0xc80008` in `libcocos2dcpp.so` so custom songs shipping a `video_background.mp4` (or per-difficulty video asset) trigger native background video playback cleanly.

## r10-ux & Pack Append guard notes

- `native/akaine_perf73.cpp` (`mode=production-r10`):
  - **4th-slot BYD/ETR tap UX:** Relaxes the Song Select difficulty button guard to allow `diff < 3` and valid 4th-slot (`BYD`/`ETR`) switching when the song provides a playable chart, while keeping fail-closed rejection for `rating <= 0`, missing, stub (`<48B`), or corrupt charts.
- `native/r10_byd_ux73.S`:
  - **`byd_registry_gate`:** Auto-registers songs with `ratingClass == 3 && rating > 0` into the BYD/ETR toggle registry so fan charts and custom BYD/ETR songs expose the difficulty switcher immediately without clicking empty slot space.
  - **`sprite_create_overlay_safe`:** Hooks `0xc2c044` and `0xd5d658` to guard `Sprite::create` calls for Pack Append overlays and fall back to `img/songselect/append_overlay_backshape.png` when a pack overlay texture is missing in offline/unpurchased states, preventing a `NULL` dereference crash.
