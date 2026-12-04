# Nhận và xác minh bộ tài nguyên riêng

[English](../04-private-resources.md) | Tiếng Việt

GitHub chỉ giữ mã nguồn và tài liệu, không chứa asset game thương mại. File XAPK gốc Arcaea `7.3.1` (`1210500`) sẽ tải riêng ở [Chương 6](06-build-android-client.md), còn ở bước này bạn chuẩn bị bộ nội dung nền 7.3.1 của riêng mình (manifest, các file bundle part, catalogue và file tải từng bài).

![Chuỗi tin cậy của tài nguyên riêng trong chương 04](../../images/guides/04-private-resources-chain-of-trust.svg)

## Lấy file nén bộ tài nguyên

Nhận file nén bộ tài nguyên riêng cùng mã SHA-256 64 ký tự qua kênh riêng—không xin hay chia sẻ tài nguyên game thương mại trên GitHub Issue, Discussion hay kênh chat công khai. Lưu file nén ở ngoài thư mục Git repo.

## Kiểm tra SHA-256 trước khi giải nén

Tuyệt đối không giải nén nếu mã SHA-256 chưa khớp từng ký tự:

```powershell
$kitArchive = Get-Item (Read-Host "Full path to the downloaded kit archive")
$expectedKitHash = (Read-Host "Expected 64-character SHA-256 from the provider").Trim().ToLowerInvariant()
$actualKitHash = (Get-FileHash -Algorithm SHA256 $kitArchive.FullName).Hash.ToLowerInvariant()

if ($expectedKitHash -notmatch '^[0-9a-f]{64}$') {
    throw "The expected SHA-256 is not 64 hexadecimal characters."
}
if ($actualKitHash -ne $expectedKitHash) {
    throw "The private resource archive does not match its expected SHA-256."
}

$kitArchive | Select-Object Name, Length, FullName
$actualKitHash
```

Nếu hash lệch, xóa ngay file đó và tải lại bản chuẩn. Tên file hay dung lượng không thay được hash.

## Giải nén vào thư mục trống và kiểm tra manifest

Luôn giải nén vào thư mục trống để không lẫn file cũ từ bản trước:

```powershell
$kitRoot = Read-Host "Full path for the extracted kit"
$kitRoot = [IO.Path]::GetFullPath($kitRoot)

if (Test-Path $kitRoot) {
    if (Get-ChildItem -Force $kitRoot | Select-Object -First 1) {
        throw "The extraction folder is not empty. Choose a new folder."
    }
} else {
    New-Item -ItemType Directory -Force $kitRoot | Out-Null
}

Expand-Archive `
  -LiteralPath $kitArchive.FullName `
  -DestinationPath $kitRoot

[Environment]::SetEnvironmentVariable("AKAINE_KIT_ROOT", $kitRoot, "User")
Get-Item (Join-Path $kitRoot "README.txt")
```

Đọc kỹ `README.txt` trước khi chạy bất kỳ lệnh nào bên trong:

```powershell
Get-Content (Join-Path $kitRoot "README.txt")
```

Chạy đúng lệnh kiểm tra manifest ghi trong `README.txt` và đảm bảo mọi file khai báo đều có mặt, khớp kích thước và SHA-256. Thiếu hoặc lệch bất kỳ file nào thì dừng xử lý ngay.

## Kiểm tra bộ file nền 7.3.1

Xác nhận bộ tài nguyên có đủ các thành phần khớp cùng một đợt phát hành 7.3.1:

- bundle manifest (`<version>.json`) và các file part `.cb`
- `songs/songlist` và `songs/packlist`
- `song_metadata.json` cùng các file nhạc/chart tải từng bài

[Chương 6](06-build-android-client.md) sẽ tải XAPK gốc và gộp APK riêng.

## Giữ bộ tài nguyên riêng tư

- Không commit lên Git hay upload lên host công khai.
- Không phân phối lại asset thương mại nếu không có quyền từ chủ sở hữu.
- Tách thư mục chứa credential production và database SQLite người chơi ra khỏi thư mục bộ tài nguyên.

## Checklist trước khi qua chương sau

- SHA-256 của file nén khớp hoàn toàn trước khi giải nén.
- Kiểm tra manifest sau giải nén pass không thiếu/lệch file.
- `AKAINE_KIT_ROOT` trỏ đúng thư mục đã xác minh nằm ngoài Git repo.

Tiếp theo: [Lưu và phân phối bundle, bài hát và protected chart](05-cloudflare-content.md).
