# Chương 6: Build, ký và kiểm thử client Android 7.3.1

[English](../06-build-android-client.md) | Tiếng Việt

![Quy trình lắp ráp client Android 7.3.1](../../images/guides/06-android-client-assembly.svg)

Chương này build trọn gói một file APK **Akaine 7.3.1** (`arm64-v8a`) đã căn lề 16 KB và ký v2+v3 chỉ bằng một lệnh duy nhất, đi từ gói gốc **Arcaea `7.3.1` (`versionCode 1210500`)** đã xác minh và cây patch công khai [`patches/arcaea-7.3.1-arm64/`](../../../patches/arcaea-7.3.1-arm64/README.md).

## Chuẩn bị trước khi chạy

Giữ toàn bộ file đầu vào, khóa ký và thư mục đầu ra **bên ngoài** repository Git (ví dụ `C:\AkaineWork\`).

| Thành phần | Yêu cầu |
| --- | --- |
| Gói gốc | XAPK ARM64 chưa chỉnh sửa của Arcaea `7.3.1` (`1210500`) từ [APKPure](https://d.apkpure.net/b/XAPK/moe.low.arc?versionCode=1210500&nc=arm64-v8a&sv=24) |
| JDK 17+ | Bản JDK đầy đủ (có cả `java.exe` và `javac.exe` cùng thư mục) |
| Android NDK r27+ | Cài qua Android Studio SDK Manager (ví dụ NDK `28.2.13676358`) |
| Android SDK Build-Tools 34+ | Có sẵn `zipalign`, `lib/apksigner.jar` và `lib/d8.jar` |
| APKEditor `1.4.9` | Chỉ cần khi `--source` là file `.xapk` (được kiểm tra đúng SHA-256) |
| JADX `1.5.x` (`jadx-*-all.jar`) | Cung cấp `dexlib2` / `smali` / `baksmali` để vá DEX chính xác |
| Domain HTTPS của bạn | URL gốc API dạng `https://<host>/` (tối đa **31 ký tự ASCII**, kết thúc bằng `/`) |

## Bước 1: Khai báo biến đường dẫn công cụ

Mở PowerShell tại thư mục repo và khai báo các đường dẫn ngoài repo:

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

## Bước 2: Tạo keystore ký APK (chỉ làm một lần)

Tạo keystore PKCS12 riêng bên ngoài repository. Tuyệt đối không commit file `.p12` hay mật khẩu lên Git.

```powershell
New-Item -ItemType Directory -Force "$workRoot\keys" | Out-Null
& (Join-Path (Split-Path $javaExe) "keytool.exe") -genkeypair `
    -keystore "$workRoot\keys\akaine-release.p12" `
    -storetype PKCS12 `
    -alias akaine-release `
    -keyalg RSA -keysize 3072 -validity 3650 `
    -dname "CN=Akaine Operator, O=SelfHosted, C=US"
```

## Bước 3: Đầu vào AKFC cho fan chart mã hóa (tùy chọn)

Bỏ qua bước này nếu bạn build với `--without-akfc`. Để bật giải mã fan chart `.aff` (`libakfcloader.so`), hãy tạo khóa RSA-3072, sinh header nhúng C++ và build thư viện BoringSSL tĩnh một lần:

```powershell
.\.venv\Scripts\python -c "from pathlib import Path; from cryptography.hazmat.primitives import serialization; from cryptography.hazmat.primitives.asymmetric import rsa; k = rsa.generate_private_key(65537, 3072); Path(r'$workRoot\keys\akfc_private.pem').write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))"
.\.venv\Scripts\python scripts\generate_akfc_key_header.py `
    --private-key "$workRoot\keys\akfc_private.pem" `
    --output "$workRoot\keys\embedded_key.h"
.\.venv\Scripts\python scripts\build_boringssl_android.py `
    --ndk "$ndkDir" `
    --output "$workRoot\tools\libakfc-crypto.a"
```

## Bước 4: Build và ký APK Akaine 7.3.1 trong một lệnh

Chạy `python -m akaine_build build`. Ở lần build đầu tiên, cờ `--generate-catalogue-key` sẽ tự tạo khóa HMAC danh mục 64 byte tại `$workRoot\keys\catalogue.key` (dùng lại chính file này ở [Chương 7](07-build-release-content-bundle.md) khi ký content bundle).

Thay `https://api.example.com/` bằng domain HTTPS thật của bạn (phải kết thúc bằng `/` và tối đa 31 byte ASCII). Nếu endpoint đăng nhập nằm ở subdomain riêng, thêm `--login-url https://auth.example.com/auth/login`.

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

Khi được hỏi, nhập mật khẩu keystore trực tiếp (hoặc đặt biến môi trường `AKAINE_KEYSTORE_PASS` / `AKAINE_KEY_PASS`; mật khẩu chỉ truyền qua `stdin`, không bao giờ xuất hiện trong tham số dòng lệnh).

Các cờ tùy chọn hữu ích:

- `--without-akfc`: bỏ qua `--key-header` và `--crypto` nếu chưa cần fan chart mã hóa.
- `--keep-stock-catalogue-key`: giữ nguyên khóa xác thực danh mục gốc nếu không dùng khóa riêng.
- `--with-cli`: thêm `libakaine_cli73.so` để dùng tự động hóa qua ADB ở [Chương 6a: Semantic CLI (tiếng Anh)](../06a-semantic-cli.md).
- `--source "$workRoot\prepared\merged.apk"`: sau khi đã gộp một lần bằng `python -m akaine_build prepare`, truyền thẳng `merged.apk` để tiết kiệm thời gian gộp XAPK.

## Bước 5: Kiểm tra căn lề, chữ ký và badging

Công cụ build đã tự động kiểm tra căn lề 16 KB, `apksigner verify`, hoàn nguyên ELF từng bit và tính toàn vẹn file gốc, đồng thời xuất biên nhận `$workRoot\out\Akaine-7.3.1.apk.receipt.json`. Bạn có thể xác minh độc lập bằng SDK:

```powershell
& "$buildTools\zipalign.exe" -c -P 16 4 "$workRoot\out\Akaine-7.3.1.apk"
& "$javaExe" -jar "$buildTools\lib\apksigner.jar" verify --verbose --print-certs "$workRoot\out\Akaine-7.3.1.apk"
& "$buildTools\aapt2.exe" dump badging "$workRoot\out\Akaine-7.3.1.apk" | Select-String "^(package:|application-label:)"
```

Kết quả kỳ vọng:

- `zipalign` trả mã thoát `0` (`Verification succesful`).
- `apksigner` xác nhận `v2=true` và `v3=true` (`v1=false`).
- `aapt2` in `package: name='akai.arc.lmao' versionCode='1210500' versionName='7.3.1'` và `application-label:'Akaine'`.

## Bước 6: Cài đặt lên máy Android `arm64-v8a` hoặc trình giả lập

```powershell
adb install -r "$workRoot\out\Akaine-7.3.1.apk"
```

Mở ứng dụng, kiểm tra màn hình đăng nhập kết nối được HTTPS về server của bạn rồi sang [Chương 7: Build và phát hành content bundle 7.3.1](07-build-release-content-bundle.md).
