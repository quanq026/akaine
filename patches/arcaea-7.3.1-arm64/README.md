# Arcaea 7.3.1 ARM64 Patch Architecture (`versionCode 1210500`)

Self-contained source tree for patching stock **Arcaea `7.3.1` (`1210500`, Android `arm64-v8a`)**. Compiled, aligned, and signed in one command by [`python -m akaine_build build`](../../docs/guide/06-build-android-client.md).

## Directory layout

| Path | What lives here |
| --- | --- |
| [`lock73.json`](lock73.json) | Verified stock SHA-256 hashes for `libcocos2dcpp.so` and `libfmodProvider.so`, plus the 210 `arm64-v8a` symbol addresses used by the patcher |
| [`specs/`](specs/) | 15 JSON feature specs (`android_identity`, `catalogue_auth`, `routes`, `akfc`, `packs`, `downloads`, `classic_fixes`, `menu_fixes`, `mod`, `replay_skill`, `wav_fmod`, `video_af`, `linkplay_unlock`, `perf_120fps`, `cli`) |
| [`gates/`](gates/) | 9 ARM64 assembly gate files compiled into the 16 KB-aligned `PHDR[1]` VA gap of `libcocos2dcpp.so` |
| [`native/`](native/) | 7 standalone C++20 native modules compiled with Android NDK (`-Wl,-z,max-page-size=16384`, zero `libc++_shared.so` dependency) |
| [`smali/`](smali/) | Android lifecycle loader bindings + `bundle_partials/` (`AkaineBundlePartialCache`) |
| [`assets/`](assets/) | Mod divider artwork (`mod-divider.png`) and default `sfx_files.json` |

## 4-Phase Build Pipeline (`akaine_build`)

1. **Phase A — Single-Pass Core ELF Patching (`akaine_build/phase_a.py`):**
   - Verifies stock SHA-256 of `libcocos2dcpp.so` and `libfmodProvider.so` before changing a byte.
   - Reserves contiguous `.bss` mailboxes at the end of `PHDR[RW]` and compiles enabled `gates/*.S` into a 16 KB-congruent `PHDR[1]` VA-gap insertion.
   - Patches route gates (`login`, `aggregate`, `bundle`), XOR-encodes your `<= 31`-byte HTTPS base URL into `routes.shared_api`, and embeds your 64-byte catalogue HMAC key into `catalogue_auth.initializer`.
   - Enforces zero byte overlaps, 16 KB RELRO page grouping, intact `.eh_frame` unwind tables, and a **bit-exact revert self-check** (`apply_revert(patched) == stock`).
2. **Phase B — ABI/Pin Headers & Parallel NDK Build (`akaine_build/phase_b.py`):**
   - Reads the post-Phase-A ELF layout (`rx_end`, `rw_va`, `relro_end`, gate sections, pinned code windows) to emit exact C++ headers (`packs_abi.h`, `akfc_core73_pins.h`, `mod_abi73.h`, `replay_abi73.h`, `sfx_provider_pins.h`, `perf_abi.h`, `cli73_pins.h`).
   - Compiles all enabled C++20 `.so` modules in parallel with NDK `clang++`, verifying `0x4000` `PT_LOAD` alignment, `W^X`, zero `libc++_shared.so` dependency, and JNI exports via `llvm-nm`.
   - Links `libakfcloader.so` against your prefixed static BoringSSL archive ([`scripts/build_boringssl_android.py`](../../scripts/build_boringssl_android.py)) and `embedded_key.h` ([`scripts/generate_akfc_key_header.py`](../../scripts/generate_akfc_key_header.py)).
3. **Phase C — Surgical DEX, Manifest, Resources & Mod UI CSBs (`akaine_build/dex_res.py`):**
   - Uses `SurgicalDexTool` (`dexlib2`/`smali`/`baksmali` from JADX + `d8.jar`) to touch only target classes in `classes.dex` and `classes3.dex`, then verifies a Smali round-trip readback.
   - Patches package ID and app label directly in binary `AndroidManifest.xml` and `resources.arsc`.
   - Builds `PackListModMenu.csb` (6th **Mod** sidebar button) and `ModDividerNativeFrame.csb` from stock `PackListSidebar.csb`.
4. **Phase D — Repackaging, 16 KB Alignment & v2+v3 Signing (`akaine_build/builder73.py`):**
   - Strips upstream v1 and source-stamp signature metadata, swaps only declared outputs, runs `zipalign -P 16 -f 4`, signs v2+v3 (when `--keystore` is set), verifies `zipalign -c -P 16 4`, `apksigner verify`, and stock member integrity, and writes `<output>.receipt.json`.

## Feature & Module Matrix

| Spec ID | Output / Hook | What it does |
| --- | --- | --- |
| `android_identity` | `AndroidManifest.xml`, `resources.arsc`, `classes.dex` | Renames `moe.low.arc` / `Arcaea` to `--package` / `--label` (default `akai.arc.lmao` / `Akaine`) |
| `catalogue_auth` | `catalogue_auth.initializer` (`112B` stub) | Swaps the 64-byte HMAC-SHA256 key verifying `songs/songlist` and `songs/packlist` inside bundles (`--keep-stock-catalogue-key` skips this) |
| `routes` | `gates/routes_gates.S` + `routes.shared_api` | Points login, aggregate, content bundle, and shared API calls to `--api-url` / `--login-url` |
| `akfc` | `libakfcloader.so` + `low/moe/AkfcLoader.smali` | Pinned RELRO GOT I/O hooks (`fopen`/`open`/`__open_2`/`stat`) decrypting AKFC fan `.aff` files in memory via static BoringSSL (`--without-akfc` skips this) |
| `packs` | `libakaine_packs73.so` + `gates/owned_gates.S` | Replaces fixed-size owned-pack storage with `DynamicOwnedStore`, removing the 100-pack limit |
| `downloads` | `gates/download_gates.S` + `AkaineBundlePartialCache` | Stabilizes partial content-bundle caching and prevents size/digest download loops |
| `classic_fixes` | `gates/classic_gates.S` + inline ops | Fixes Aether/Diein/Class4 gates, registers 4th-slot BYD/ETR via `byd_registry_gate`, and guards missing Pack Append overlays with `sprite_create_overlay_safe` (`img/songselect/append_overlay_backshape.png`) |
| `menu_fixes` | `gates/news_gates.S`, `gates/menu_perf_gates.S` | News cap/sorting for dynamic packs, child-order sort stability, and Lagrange (`partner 45`) skill bypass (`0x14e1bc8`, `0x1a049f0`) |
| `mod` | `libakaine_mod73.so` + `gates/mod_gates.S` + CSBs | Adds the 6th **Mod** category button, swipe/scroll dispatch, and custom divider frame in Pack Select |
| `replay_skill` | `libakaine_replay73.so` + `gates/replay_gates.S` | Adds the **Anomaly Replay** Settings toggle and checks target-chart readiness (`official_code73.h`) before Anomaly transitions |
| `wav_fmod` | `libakaine_wav73.so` + `libfmodProvider.so` patch | Routes custom `dl_<song>/*.wav` SFX from app cache and falls back to a 172-byte silent WAV (`_akaine_silent.wav`) so missing fan-chart WAVs never abort FMOD |
| `video_af` | `gates/video_bga_gates.S` + `0x1816c00` | Unlocks April Fools AFF commands (`mov w0, #1`) and enables native Video BGA (`video_1080.mp4` -> `video_720.mp4` -> `video.mp4`) on any song |
| `linkplay_unlock` | `0xb87f0c`, `0xef4100`, `0x105a158`, `0x1920008` (16 B inline) | Lifts Link Play `isSongAllowedInRoom` (`cmp w8, #0x400 -> #0x664`), UDP `command_07` `buildSongUnlockBitmap` (`cmp w21, #0x400 -> #0x665`), UDP `command_02` `selectSong` (`cmp w22, #0x3ff -> #0x664`), and UDP `command_0b` `recommendSong` (`cmp w21, #0x3ff -> #0x664`) caps to `1636` (`0..1636` inclusive) to match the 1024-byte 5-bit/song unlock buffer |
| `perf_120fps` | `libakaine_perf73.so` + `AkainePerf73.smali` | API 30+ high-refresh frame rate + `clock_nanosleep` 60 Hz pacer, Pack/Song viewport culling with Scroll-Idle Gate, Adreno VBO/IBO ring pool, 4-tier adaptive `MemTotal`/`MemAvailable` TextureCache LRU v5 (`<750 MB` pressure valve + Priority 0/1 predictive headroom rotation), universal all-themes async prewarmer, live `CharacterManager` Partner & on-highlight song BG/jacket predictive preloader, universal `GL_MAX_TEXTURE_SIZE` auto-downscale (`hook_glTexImage2D`), Tier S/A `88 MB` Spine partner & startup backdrop pinning, BYD-safe unplayable-difficulty guard, and Hard/Nullified 0-HP `TRACK LOST` fix |
| `cli` | `libakaine_cli73.so` + `AkaineCli73.smali` | Optional (`--with-cli --debuggable`) scene-aware ADB bridge for `python -m akaine_cli` |

## Stock input

- Package: `moe.low.arc`, version `7.3.1`, `versionCode 1210500` (`arm64-v8a`)
- [Download stock ARM64 XAPK on APKPure](https://d.apkpure.net/b/XAPK/moe.low.arc?versionCode=1210500&nc=arm64-v8a&sv=24)
- Verified by [`akaine_build/android.py`](../../akaine_build/android.py) before Phase A starts.
