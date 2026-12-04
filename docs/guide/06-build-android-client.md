# Chapter 6: Build, sign and verify the Android 7.3.1 client

English | [Tiếng Việt](vi/06-build-android-client.md)

![Android 7.3.1 client assembly](../images/guides/06-android-client-assembly.svg)

This chapter builds a complete, 16 KB-aligned, v2+v3 signed **Akaine 7.3.1** Android `arm64-v8a` APK in one command from the verified stock **Arcaea `7.3.1` (`versionCode 1210500`)** package and this repository's public patch tree in [`patches/arcaea-7.3.1-arm64/`](../../patches/arcaea-7.3.1-arm64/README.md).

## Prerequisites

Keep all inputs, keys, and build outputs **outside** the Git repository (for example under `C:\AkaineWork\`).

| Item | Requirement |
| --- | --- |
| Stock client | Unmodified Arcaea `7.3.1` (`1210500`) ARM64 XAPK from [APKPure](https://d.apkpure.net/b/XAPK/moe.low.arc?versionCode=1210500&nc=arm64-v8a&sv=24) |
| JDK 17+ | Full JDK (`java.exe` with `javac.exe` alongside it) |
| Android NDK r27+ | Installed via Android Studio SDK Manager (e.g. NDK `28.2.13676358`) |
| Android SDK Build-Tools 34+ | Provides `zipalign`, `lib/apksigner.jar`, and `lib/d8.jar` |
| APKEditor `1.4.9` | Required only when `--source` is the `.xapk` (verified by SHA-256) |
| JADX `1.5.x` (`jadx-*-all.jar`) | Provides `dexlib2` / `smali` / `baksmali` for surgical DEX patching |
| Operator HTTPS domain | API base URL `https://<host>/` (max **31 ASCII characters**, trailing `/`) |

## Step 1: Set workstation tool variables

Open PowerShell in your repository folder and set paths outside the repo:

```powershell
$repoRoot   = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot   = "C:\AkaineWork"
$stockXapk  = "$workRoot\inputs\Arcaea_7.3.1_APKPure.xapk"
$ndkDir     = "$env:LOCALAPPDATA\Android\Sdk\ndk\28.2.13676358"
$buildTools = "$env:LOCALAPPDATA\Android\Sdk\build-tools\35.0.0"
$javaExe    = (Get-Command java.exe).Source
$apkEditor  = "$workRoot\tools\APKEditor-1.4.9.jar"
$jadxJar    = "$workRoot\tools\jadx-1.5.3-all.jar"
Set-Location $repoRoot
```

## Step 2: Prepare your signing keystore (one-time)

Generate a private PKCS12 keystore outside the repository. Never commit `.p12` files or passwords to Git.

```powershell
New-Item -ItemType Directory -Force "$workRoot\keys" | Out-Null
& (Join-Path (Split-Path $javaExe) "keytool.exe") -genkeypair `
    -keystore "$workRoot\keys\akaine-release.p12" `
    -storetype PKCS12 `
    -alias akaine-release `
    -keyalg RSA -keysize 3072 -validity 3650 `
    -dname "CN=Akaine Operator, O=SelfHosted, C=US"
```

## Step 3: Optional AKFC encrypted fan-chart inputs

Skip this step if you build with `--without-akfc`. To enable encrypted `.aff` fan charts (`libakfcloader.so`), generate an RSA-3072 private key, embed its obfuscated C++ header, and build the static prefixed BoringSSL archive once:

```powershell
.\.venv\Scripts\python -c "from pathlib import Path; from cryptography.hazmat.primitives import serialization; from cryptography.hazmat.primitives.asymmetric import rsa; k = rsa.generate_private_key(65537, 3072); Path(r'$workRoot\keys\akfc_private.pem').write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))"
.\.venv\Scripts\python scripts\generate_akfc_key_header.py `
    --private-key "$workRoot\keys\akfc_private.pem" `
    --output "$workRoot\keys\embedded_key.h"
.\.venv\Scripts\python scripts\build_boringssl_android.py `
    --ndk "$ndkDir" `
    --output "$workRoot\tools\libakfc-crypto.a"
```

## Step 4: Build and sign the Akaine 7.3.1 APK in one command

Run `python -m akaine_build build`. On the first build, `--generate-catalogue-key` creates a 64-byte random catalogue HMAC key at `$workRoot\keys\catalogue.key` (reuse this exact file in [Chapter 7](07-build-release-content-bundle.md) when signing your content bundle).

Replace `https://api.example.com/` with your real HTTPS API URL (must end with `/` and be at most 31 ASCII bytes). If your auth endpoint sits on a different subdomain, add `--login-url https://auth.example.com/auth/login`.

```powershell
.\.venv\Scripts\python -m akaine_build build `
    --source "$stockXapk" `
    --apkeditor "$apkEditor" `
    --output "$workRoot\out\Akaine-7.3.1.apk" `
    --api-url "https://api.example.com/" `
    --package "akai.arc.lmao" `
    --label "Akaine" `
    --catalogue-key "$workRoot\keys\catalogue.key" --generate-catalogue-key `
    --key-header "$workRoot\keys\embedded_key.h" `
    --crypto "$workRoot\tools\libakfc-crypto.a" `
    --ndk "$ndkDir" `
    --build-tools "$buildTools" `
    --java "$javaExe" `
    --jadx "$jadxJar" `
    --keystore "$workRoot\keys\akaine-release.p12" `
    --key-alias "akaine-release"
```

When prompted, enter your keystore password interactively (or export `AKAINE_KEYSTORE_PASS` / `AKAINE_KEY_PASS` in your shell; passwords are sent over `stdin` only and never appear on command lines).

Useful optional flags:

- `--without-akfc`: omit `--key-header` and `--crypto` if you do not use encrypted fan charts.
- `--keep-stock-catalogue-key`: skip the catalogue HMAC patch when using an unmodified stock bundle catalogue.
- `--with-cli`: include `libakaine_cli73.so` for ADB automation via [Chapter 6a: Semantic CLI](06a-semantic-cli.md).
- `--source "$workRoot\prepared\merged.apk"`: after preparing once with `python -m akaine_build prepare`, pass the verified `merged.apk` directly to skip re-merging the XAPK.

## Step 5: Verify alignment, signature, and badging

The builder already checks 16 KB alignment, `apksigner verify`, bit-exact ELF revertability, and stock member integrity, and writes `$workRoot\out\Akaine-7.3.1.apk.receipt.json`. You can independently confirm with SDK tools:

```powershell
& "$buildTools\zipalign.exe" -c -P 16 4 "$workRoot\out\Akaine-7.3.1.apk"
& "$javaExe" -jar "$buildTools\lib\apksigner.jar" verify --verbose --print-certs "$workRoot\out\Akaine-7.3.1.apk"
& "$buildTools\aapt2.exe" dump badging "$workRoot\out\Akaine-7.3.1.apk" | Select-String "^(package:|application-label:)"
```

Expected output:

- `zipalign` exits `0` (`Verification succesful`).
- `apksigner` confirms `v2=true` and `v3=true` (`v1=false`).
- `aapt2` prints `package: name='akai.arc.lmao' versionCode='1210500' versionName='7.3.1'` and `application-label:'Akaine'`.

## Step 6: Install on an Android `arm64-v8a` device or emulator

```powershell
adb install -r "$workRoot\out\Akaine-7.3.1.apk"
```

Launch the app, confirm it reaches your server's login screen over HTTPS, and proceed to [Chapter 7: Build and release a 7.3.1 content bundle](07-build-release-content-bundle.md).
