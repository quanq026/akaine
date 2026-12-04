# Arcaea 7.3.1 ARM64 Patch Architecture (`versionCode 1210500`)

This directory is a self-contained, clean-room source tree for patching stock **Arcaea `7.3.1` (`1210500`, Android `arm64-v8a`)**. It is compiled and applied in one command by [`python -m akaine_build build`](../../docs/guide/06-build-android-client.md).

## Directory layout

| Path | Purpose |
| --- | --- |
| [`lock73.json`](lock73.json) | Verified stock SHA-256 hashes for `libcocos2dcpp.so` and `libfmodProvider.so` plus the 206 `arm64-v8a` symbol addresses used by the patcher |
| [`specs/`](specs/) | 14 declarative JSON feature specs (`android_identity`, `catalogue_auth`, `routes`, `akfc`, `packs`, `downloads`, `classic_fixes`, `menu_fixes`, `mod`, `replay_skill`, `wav_fmod`, `video_af`, `perf_120fps`, `cli`) |
| [`gates/`](gates/) | 9 ARM64 assembly gate files compiled into the 16 KB-aligned `PHDR[1]` VA gap of `libcocos2dcpp.so` |
| [`native/`](native/) | 7 standalone C++20 native modules compiled with Android NDK (`-Wl,-z,max-page-size=16384`, no `libc++_shared.so`) |
| [`smali/`](smali/) | Android lifecycle loader bindings + `bundle_partials/` (`AkaineBundlePartialCache`) |
| [`assets/`](assets/) | Mod category divider artwork (`mod-divider.png`) and default `sfx_files.json` |

## 4-Phase Build Pipeline (`akaine_build`)

1. **Phase A — Single-Pass Core ELF Patching (`akaine_build/phase_a.py`):**
   - Verifies stock SHA-256 of `libcocos2dcpp.so` and `libfmodProvider.so` before touching a byte.
   - Allocates contiguous `.bss` mailboxes at the end of `PHDR[RW]` and compiles all enabled `gates/*.S` into a 16 KB-congruent `PHDR[1]` VA-gap insertion.
   - Patches route gates (`login`, `aggregate`, `bundle`), encodes the operator's `<= 31`-byte HTTPS base URL into `routes.shared_api` via pure stream XOR, and optionally embeds the operator's 64-byte catalogue HMAC key into `catalogue_auth.initializer`.
   - Enforces zero byte overlaps, 16 KB RELRO page grouping, preserved `.eh_frame` unwind tables, and a **mandatory bit-exact revert check** (`apply_revert(patched) == stock`) before continuing.
2. **Phase B — ABI/Pin Generation & Parallel NDK Build (`akaine_build/phase_b.py`):**
   - Inspects the post-Phase-A ELF layout (`rx_end`, `rw_va`, `relro_end`, gate sections, and pinned code windows) to emit exact C++ headers (`packs_abi.h`, `akfc_core73_pins.h`, `mod_abi73.h`, `replay_abi73.h`, `sfx_provider_pins.h`, `perf_abi.h`, `cli73_pins.h`).
   - Compiles all enabled C++20 `.so` modules concurrently using Android NDK `clang++`, verifying `0x4000` `PT_LOAD` alignment, `W^X`, zero `libc++_shared.so` dependency, and required JNI exports via `llvm-nm`.
   - For `libakfcloader.so`, links against the operator's static prefixed BoringSSL archive built with [`scripts/build_boringssl_android.py`](../../scripts/build_boringssl_android.py) and `embedded_key.h` from [`scripts/generate_akfc_key_header.py`](../../scripts/generate_akfc_key_header.py).
3. **Phase C — Surgical DEX, Manifest, Resources & Mod UI CSBs (`akaine_build/dex_res.py`):**
   - Uses `SurgicalDexTool` (`dexlib2`/`smali`/`baksmali` from JADX + `d8.jar`) to touch only the target classes in `classes.dex` and `classes3.dex`, then verifies a normalized Smali round-trip readback.
   - Rewrites package ID and launcher label directly in binary `AndroidManifest.xml` and `resources.arsc`.
   - Generates `PackListModMenu.csb` (6th **Mod** sidebar button) and `ModDividerNativeFrame.csb` directly from stock `PackListSidebar.csb`.
4. **Phase D — Repackaging, 16 KB Alignment & v2+v3 Signing (`akaine_build/builder73.py`):**
   - Strips upstream v1/source-stamp signature metadata, replaces only declared build outputs, runs `zipalign -P 16 -f 4`, signs with APK Signature Scheme v2+v3 (when `--keystore` is supplied), verifies `zipalign -c -P 16 4`, `apksigner verify`, and stock member integrity, and emits `<output>.receipt.json`.

## Feature & Module Matrix

| Spec ID | Output / Hook | What it does |
| --- | --- | --- |
| `android_identity` | `AndroidManifest.xml`, `resources.arsc`, `classes.dex` | Renames `moe.low.arc` / `Arcaea` to operator `--package` / `--label` (default `akai.arc.lmao` / `Akaine`) |
| `catalogue_auth` | `catalogue_auth.initializer` (`112B` stub) | Replaces the 64-byte HMAC-SHA256 key that verifies `songs/songlist` and `songs/packlist` inside content bundles (skippable via `--keep-stock-catalogue-key`) |
| `routes` | `gates/routes_gates.S` + `routes.shared_api` | Redirects login, aggregate, content bundle, and shared API endpoints to operator `--api-url` / `--login-url` |
| `akfc` | `libakfcloader.so` + `low/moe/AkfcLoader.smali` | Pinned RELRO GOT I/O hooks (`fopen`/`open`/`__open_2`/`stat`) decrypting AKFC-encrypted fan `.aff` charts in memory using prefixed static BoringSSL (`scripts/build_boringssl_android.py`; skippable via `--without-akfc`) |
| `packs` | `libakaine_packs73.so` + `gates/owned_gates.S` | Replaces fixed-size owned-pack storage with a dynamic store (`DynamicOwnedStore`) removing the 100-pack ceiling |
| `downloads` | `gates/download_gates.S` + `AkaineBundlePartialCache` | Stabilizes partial content-bundle caching and prevents size/digest download loops |
| `classic_fixes` | `gates/classic_gates.S` + inline ops | Fixes Aether/Diein/Class4 condition gates, BYD/ETR 4th-slot registry (`byd_registry_gate`), and `sprite_create_overlay_safe` fallback (`img/songselect/append_overlay_backshape.png`) preventing Pack Append null-sprite crashes |
| `menu_fixes` | `gates/news_gates.S`, `gates/menu_perf_gates.S` | News cap/sorting for dynamic packs, child-order sort stability, and Lagrange (`partner 45`) skill bypass (`0x14e1bc8`, `0x1a049f0`) |
| `mod` | `libakaine_mod73.so` + `gates/mod_gates.S` + CSBs | Adds the 6th **Mod** category button, swipe/scroll dispatch, and custom divider frame in Pack Select |
| `replay_skill` | `libakaine_replay73.so` + `gates/replay_gates.S` | Adds the **Anomaly Replay** Settings toggle and guards Anomaly transitions (`official_code73.h`) when target charts are missing |
| `wav_fmod` | `libakaine_wav73.so` + `libfmodProvider.so` patch | Routes custom `dl_<song>/*.wav` SFX from app cache and falls back to a valid 172-byte silent WAV (`_akaine_silent.wav`) so missing fan-chart WAVs never cause `libfmodProvider` `SIGABRT` |
| `video_af` | `gates/video_bga_gates.S` + `0x1816c00` | Unlocks April Fools AFF commands (`mov w0, #1`) and enables native Video BGA (`video_1080.mp4` -> `video_720.mp4` -> `video.mp4`) for any song |
| `perf_120fps` | `libakaine_perf73.so` + `AkainePerf73.smali` | API 30+ 60/120 Hz surface pacing, `clock_nanosleep` 60 Hz pacer, Pack/Song cell viewport culling, VBO orphaning, unplayable-difficulty guard (preserving valid 4th-slot BYD/ETR), and Hard/Nullified 0-HP `TRACK LOST` result race fix |
| `cli` | `libakaine_cli73.so` + `AkaineCli73.smali` | Optional (`--with-cli`) scene-aware ADB automation bridge for `python -m akaine_cli` |

## Original stock input

- Package: `moe.low.arc`, version `7.3.1`, `versionCode 1210500` (`arm64-v8a`)
- [Download the stock ARM64 XAPK on APKPure](https://d.apkpure.net/b/XAPK/moe.low.arc?versionCode=1210500&nc=arm64-v8a&sv=24)
- Verified by [`akaine_build/android.py`](../../akaine_build/android.py) before any patch phase runs.
