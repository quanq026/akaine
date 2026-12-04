# Chuẩn bị máy Windows

[English](../03-workstation.md) | Tiếng Việt

Chương này cài Git, Python 3.12, Java 17, bộ công cụ Android SDK trên máy Windows 10/11 và clone sẵn repo Akaine sạch về máy.

![Sơ đồ workstation Windows của chương 03](../../images/guides/03-workstation-blueprint.svg)

## Thời gian, ổ đĩa và quyền

- Thời gian: 30–60 phút (chủ yếu chờ tải installer).
- Ổ đĩa trống: tối thiểu 30 GB; trống tầm 60 GB sẽ thoải mái hơn khi giải nén APK và giữ thêm ảnh emulator.
- Quyền: tài khoản Windows có quyền administrator để chạy bộ cài.

Chạy toàn bộ các block lệnh trong chương này bằng **Windows PowerShell**, không dùng `cmd.exe` và không chạy trên SSH Linux. Mỗi khi có bước cập nhật biến môi trường người dùng, nhớ đóng rồi mở lại PowerShell trước khi chạy lệnh kiểm tra tiếp theo.

## Bước 1: chọn hai thư mục public và private tách biệt

Chọn hai thư mục riêng trên ổ đĩa còn nhiều chỗ trống: một cho Git repo công khai, một nằm hẳn bên ngoài cho tài nguyên riêng (key, XAPK gốc, bộ content nền). Tách cứng ngay từ đầu để không bao giờ bị tai nạn `git add .` đẩy nhầm file nhạy cảm.

```powershell
$repoRoot = Read-Host "Full path for the Akaine source folder"
$privateRoot = Read-Host "Full path for the private resource folder"

$repoRoot = [IO.Path]::GetFullPath($repoRoot)
$privateRoot = [IO.Path]::GetFullPath($privateRoot)

if ($repoRoot -eq $privateRoot) {
    throw "The public repository and private-resource folder must be different."
}
$repoPrefix = $repoRoot.TrimEnd('\') + '\'
$privatePrefix = $privateRoot.TrimEnd('\') + '\'
if ($repoPrefix.StartsWith($privatePrefix, [StringComparison]::OrdinalIgnoreCase) -or
    $privatePrefix.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Neither folder may be inside the other."
}

New-Item -ItemType Directory -Force (Split-Path -Parent $repoRoot) | Out-Null
New-Item -ItemType Directory -Force $privateRoot | Out-Null
[Environment]::SetEnvironmentVariable("AKAINE_REPO_ROOT", $repoRoot, "User")
[Environment]::SetEnvironmentVariable("AKAINE_PRIVATE_ROOT", $privateRoot, "User")

[pscustomobject]@{
    PublicRepository = $repoRoot
    PrivateResources = $privateRoot
}
```

Các chương sau sẽ đọc `AKAINE_REPO_ROOT` và `AKAINE_PRIVATE_ROOT` thay vì hardcode ổ đĩa. Script chỉ tạo thư mục cha của `$repoRoot` để Bước 4 chạy `git clone` tạo thẳng thư mục repo.

## Bước 2: cài Git, Python 3.12 và Java 17

```powershell
winget install --exact --id Git.Git
if ($LASTEXITCODE -ne 0) { throw "Git installation failed." }
winget install --exact --id Python.Python.3.12
if ($LASTEXITCODE -ne 0) { throw "Python installation failed." }
winget install --exact --id EclipseAdoptium.Temurin.17.JDK
if ($LASTEXITCODE -ne 0) { throw "Java installation failed." }
```

Đóng hoàn toàn PowerShell rồi mở lại để nạp `PATH` mới, sau đó kiểm tra:

```powershell
git --version
if ($LASTEXITCODE -ne 0) { throw "Git is not available in PATH." }
python --version
if ($LASTEXITCODE -ne 0) { throw "Python is not available in PATH." }
java -version
if ($LASTEXITCODE -ne 0) { throw "Java is not available in PATH." }
```

Python phải hiện `3.12.x`, còn Java báo bản `17`.

Nếu gõ `python` mà Windows bật Microsoft Store lên, vào **Settings** → **Apps** → **Advanced app settings** → **App execution aliases**, tắt hai nút alias của Store cho `python.exe` và `python3.exe`, rồi mở lại PowerShell.

## Bước 3: cài Android Studio và Android SDK

1. Tải và cài Android Studio với cấu hình chuẩn.
2. Mở Android Studio. Từ màn hình chào chọn **More Actions** → **SDK Manager** (hoặc **Tools** → **SDK Manager** nếu đang mở project).
3. Ở tab **SDK Platforms**, cài ít nhất một bản Android ổn định.
4. Ở tab **SDK Tools**, tích chọn:
   - **Android SDK Build-Tools** (bản 34+ hoặc 35.0.0)
   - **Android SDK Platform-Tools**
   - **Android SDK Command-line Tools (latest)**
   - **Android Emulator** (nếu bạn test trên máy ảo thay vì điện thoại thật)
5. Bấm **Apply**, chấp nhận license và đợi tải xong.
6. Copy đường dẫn **Android SDK Location** ở góc trên SDK Manager.

Ghi `ANDROID_HOME` / `ANDROID_SDK_ROOT` và thêm `platform-tools` + `emulator` vào `PATH`:

```powershell
$sdk = Read-Host "Android SDK Location shown by Android Studio"
$sdk = [IO.Path]::GetFullPath($sdk)
[Environment]::SetEnvironmentVariable("ANDROID_HOME", $sdk, "User")
[Environment]::SetEnvironmentVariable("ANDROID_SDK_ROOT", $sdk, "User")
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$wanted = @("$sdk\platform-tools", "$sdk\emulator")
$parts = @($userPath -split ';' | Where-Object { $_ })
foreach ($path in $wanted) {
    if ($parts -notcontains $path) { $parts += $path }
}
[Environment]::SetEnvironmentVariable("Path", ($parts -join ';'), "User")

Get-Item (Join-Path $sdk "platform-tools\adb.exe")
```

Đảm bảo `Get-Item` tìm thấy `adb.exe`, sau đó đóng mở lại PowerShell rồi kiểm tra:

```powershell
adb version
if ($LASTEXITCODE -ne 0) { throw "adb is not available after reopening PowerShell." }
```

## Bước 4: clone repo Akaine

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
git clone https://github.com/quanq026/akaine.git $repoRoot
if ($LASTEXITCODE -ne 0) { throw "Repository clone failed." }
Set-Location $repoRoot
git remote get-url origin
```

Kiểm tra cấu trúc thư mục gốc (`README.md`, `server`, `scripts`, `akaine_build`, `akaine_cli`, `docs`):

```powershell
Get-ChildItem
```

Nếu thư mục `$repoRoot` đã có dữ liệu khác từ trước, chọn một đường dẫn trống mới thay vì xóa bừa.

## Bước 5: xác nhận lại hai thư mục không lồng nhau

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$privateRoot = [Environment]::GetEnvironmentVariable("AKAINE_PRIVATE_ROOT", "User")
Get-Item $repoRoot, $privateRoot

$repoPrefix = [IO.Path]::GetFullPath($repoRoot).TrimEnd('\') + '\'
$privatePrefix = [IO.Path]::GetFullPath($privateRoot).TrimEnd('\') + '\'
if ($repoPrefix.StartsWith($privatePrefix, [StringComparison]::OrdinalIgnoreCase) -or
    $privatePrefix.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "The public and private folders overlap."
}
```

Cả hai đường dẫn phải tồn tại và hoàn toàn độc lập với nhau.

## Bước 6: chạy tool kiểm tra máy trạm

Mở lại PowerShell và chạy `doctor.py`:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
Set-Location $repoRoot
python scripts\doctor.py
if ($LASTEXITCODE -ne 0) { throw "Core workstation check failed." }
```

Máy chuẩn sẽ báo `OK` cho `git` và `python`, kèm trạng thái các công cụ Android và Node tùy chọn:

```text
git
python
node
java
adb
zipalign
apksigner
```

Nếu thiếu `zipalign` hoặc `apksigner`, mở lại **SDK Manager** trong Android Studio để cài **Android SDK Build-Tools**. Sang Chương 6 bạn sẽ truyền tường minh đường dẫn NDK, Build-Tools, Java và JADX khi build APK 7.3.1.

## Bước 7: tạo môi trường Python `.venv` và chạy kiểm tra nền

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
Set-Location $repoRoot
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed." }
.\.venv\Scripts\python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
.\.venv\Scripts\python -m pip install -r server\requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed." }
```

Chạy kiểm tra an toàn public repo và compile toàn bộ 4 package Python:

```powershell
.\.venv\Scripts\python scripts\ci_public_repo_check.py
if ($LASTEXITCODE -ne 0) { throw "Public repository check failed." }
.\.venv\Scripts\python -m compileall -q server scripts akaine_build akaine_cli
if ($LASTEXITCODE -ne 0) { throw "Python source compilation check failed." }
```

Lệnh đầu phải kết thúc bằng `Public repository check passed`; `compileall -q` không in gì nghĩa là biên dịch sạch.

## Checklist trước khi qua chương sau

- Thư mục repo public và thư mục private tồn tại, không lồng vào nhau.
- `git`, `python` (3.12), `java` (17) và `adb` đều chạy bình thường trong PowerShell.
- `scripts\doctor.py` báo đạt yêu cầu.
- `.venv` cài xong `server\requirements.txt`, `ci_public_repo_check.py` và `compileall` đều qua.

## Gỡ thiết lập trên máy cục bộ

1. Xóa thư mục `.venv` trong repo để dọn package Python.
2. Xóa thư mục repo nếu không cần giữ source nữa.
3. Giữ hoặc xóa an toàn thư mục tài nguyên riêng tùy nhu cầu.
4. Gỡ Android Studio, Git, Python hay Java trong Windows Settings nếu không dùng cho việc khác.

Tiếp theo: [Nhận và xác minh bộ tài nguyên riêng](04-private-resources.md).
