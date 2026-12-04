# Chương 6: Build, ký và kiểm thử client Android 7.3.1

[English](../06-build-android-client.md) | Tiếng Việt

![Quy trình lắp ráp client Android 7.3.1](../../images/guides/06-android-client-assembly.svg)

Chương này build trọn gói một file APK **Akaine 7.3.1** (`arm64-v8a`) đã căn lề 16 KB và ký v2+v3 chỉ bằng một lệnh duy nhất, đi từ XAPK gốc **Arcaea `7.3.1` (`versionCode 1210500`)** và cây patch công khai [`patches/arcaea-7.3.1-arm64/`](../../../patches/arcaea-7.3.1-arm64/README.md).

## Chuẩn bị trước khi chạy

Giữ toàn bộ file đầu vào, khóa ký và thư mục đầu ra **bên ngoài** Git repo (ví dụ trong `C:\AkaineWork\`).

| Thành phần | Yêu cầu |
| --- | --- |
| Gói gốc | XAPK ARM64 chưa chỉnh sửa của Arcaea `7.3.1` (`1210500`) từ [APKPure](https://d.apkpure.net/b/XAPK/moe.low.arc?versionCode=1210500&nc=arm64-v8a&sv=24) |
| JDK 17+ | Bản JDK đầy đủ (có cả `java.exe` và `javac.exe` cùng thư mục) |
| Android NDK r27+ | Cài qua **SDK Manager** của Android Studio (ví dụ NDK `28.2.13676358`) |
| Android SDK Build-Tools 34+ | Cung cấp `zipalign`, `lib/apksigner.jar` và `lib/d8.jar` |
| APKEditor `1.4.9` | Chỉ cần khi `--source` là file `.xapk` (được kiểm tra đúng SHA-256) |
| JADX `1.5.x` (`jadx-*-all.jar`) | Cung cấp `dexlib2` / `smali` / `baksmali` để vá DEX chọn lọc |
| Domain HTTPS của bạn | URL API gốc dạng `https://<host>/` (tối đa **31 byte ASCII**, kết thúc bằng `/`) |

## Bước 1: Khai báo đường dẫn công cụ

Mở PowerShell tại thư mục repo và trỏ các biến này ra ngoài repo:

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

Tạo keystore PKCS12 riêng nằm ngoài Git. Không bao giờ commit file `.p12` hay mật khẩu lên repo.

```powershell
New-Item -ItemType Directory -Force "$workRoot\keys" | Out-Null
& (Join-Path (Split-Path $javaExe) "keytool.exe") -genkeypair `
    -keystore "$workRoot\keys\akaine-release.p12" `
    -storetype PKCS12 `
    -alias akaine-release `
    -keyalg RSA -keysize 3072 -validity 3650 `
    -dname "CN=Akaine Operator, O=SelfHosted, C=US"
```

## Bước 3: Chuẩn bị AKFC cho fan chart mã hóa (tùy chọn)

Bỏ qua bước này nếu bạn build với `--without-akfc`. Để bật giải mã `.aff` mã hóa (`libakfcloader.so`), tạo cặp khóa RSA-3072 (gồm `akfc_private.pem` để nhúng vào APK và `akfc_public.pem` để mã hóa chart ở Chương 9), xuất header C++ và compile sẵn thư viện BoringSSL tĩnh một lần:

```powershell
.\.venv\Scripts\python scripts\generate_akfc_keypair.py `
    --private-key "$workRoot\keys\akfc_private.pem" `
    --public-key "$workRoot\keys\akfc_public.pem"
.\.venv\Scripts\python scripts\generate_akfc_key_header.py `
    --private-key "$workRoot\keys\akfc_private.pem" `
    --output "$workRoot\keys\embedded_key.h"
.\.venv\Scripts\python scripts\build_boringssl_android.py `
    --ndk "$ndkDir" `
    --output "$workRoot\tools\libakfc-crypto.a"
```

Giữ `akfc_private.pem` offline và ngoài Git; khi mã hóa chart về sau bạn chỉ cần dùng `akfc_public.pem`.

## Bước 4: Build và ký APK 7.3.1 trong một lệnh

Ở lần build đầu, `--generate-catalogue-key` tạo sẵn catalogue HMAC key 64 byte tại `$workRoot\keys\catalogue.key`. Hãy dùng lại đúng file này ở [Chương 7](07-build-release-content-bundle.md) khi ký content bundle—lệch key giữa APK và bundle sẽ làm game văng `-1013`.

Thay `https://api.example.com/` bằng domain HTTPS thật của bạn (có `/` ở cuối, tối đa 31 byte ASCII). Nếu endpoint login đặt ở subdomain khác, truyền thêm `--login-url https://auth.example.com/auth/login`.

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

Nhập mật khẩu keystore khi được hỏi (hoặc xuất biến `AKAINE_KEYSTORE_PASS` / `AKAINE_KEY_PASS` trong shell; mật khẩu chỉ gửi qua `stdin`, không bao giờ xuất hiện trong dòng lệnh).

Các cờ tùy chọn hay dùng:

- `--without-akfc`: bỏ qua `--key-header` và `--crypto` nếu bạn không dùng fan chart mã hóa.
- `--keep-stock-catalogue-key`: bỏ qua bản vá catalogue HMAC nếu chạy trên catalogue bundle gốc chưa sửa.
- `--with-cli --debuggable`: nhúng `libakaine_cli73.so` và bật `android:debuggable="true"` để `adb shell run-as` hoạt động với [Chương 6a: Semantic CLI](06a-semantic-cli.md) trên máy/emulator chưa root. Không phát hành bản `--debuggable` cho người chơi công khai.
- `--source "$workRoot\prepared\merged.apk"`: sau khi chạy `python -m akaine_build prepare` một lần, truyền thẳng `merged.apk` cho các lần rebuild sau để khỏi gộp lại XAPK.

## Bước 5: Kiểm tra căn lề, chữ ký và badging

Tool build đã tự động kiểm tra căn lề 16 KB, `apksigner verify`, hoàn nguyên ELF từng bit và độ nguyên vẹn file gốc, đồng thời xuất `$workRoot\out\Akaine-7.3.1.apk.receipt.json`. Bạn vẫn có thể tự đối chiếu độc lập bằng bộ công cụ SDK:

```powershell
& "$buildTools\zipalign.exe" -c -P 16 4 "$workRoot\out\Akaine-7.3.1.apk"
& "$javaExe" -jar "$buildTools\lib\apksigner.jar" verify --verbose --print-certs "$workRoot\out\Akaine-7.3.1.apk"
& "$buildTools\aapt2.exe" dump badging "$workRoot\out\Akaine-7.3.1.apk" | Select-String "^(package:|application-label:)"
```

Kết quả đạt chuẩn:

- `zipalign` thoát `0` (`Verification succesful`).
- `apksigner` báo `v2=true` và `v3=true` (`v1=false`).
- `aapt2` in `package: name='akai.arc.lmao' versionCode='1210500' versionName='7.3.1'` và `application-label:'Akaine'`.

## Bước 6: Cài lên máy Android `arm64-v8a` hoặc emulator

```powershell
adb install -r "$workRoot\out\Akaine-7.3.1.apk"
```

Mở game kiểm tra màn hình đăng nhập kết nối được HTTPS về server của bạn, sau đó sang [Chương 7: Build và phát hành content bundle 7.3.1](07-build-release-content-bundle.md).
