# Chương 7: Build và phát hành content bundle 7.3.1

[English](../07-build-release-content-bundle.md) | Tiếng Việt

![Các làn phát hành content bundle](../../images/guides/07-content-bundle-release-lanes.svg)

Mọi thay đổi danh mục trong game (cập nhật `songs/songlist`, `songs/packlist`, ảnh bìa pack hoặc tài nguyên đóng gói) đều được phát hành dưới dạng **content bundle full-root Arcaea `7.3.1`** bất biến bằng công cụ [`scripts/build_content_bundle.py`](../../../scripts/build_content_bundle.py).

## Các nguyên tắc phát hành cốt lõi

1. **Tên phát hành bất biến:** không bao giờ ghi đè file `<alias>_N.cb` hay `<alias>.json` đang chạy trên Cloudflare R2. Mỗi đợt phát hành phải dùng phiên bản tăng dần (`7.3.1.2`, `7.3.1.3`, ...) và một alias mới.
2. **Đúng khóa HMAC danh mục:** truyền đúng file `--catalogue-key` 64 byte đã nhúng vào APK ở [Chương 6](06-build-android-client.md). Nếu HMAC trong `pathToDetails` lệch khóa trên client, game sẽ báo lỗi `-1013`.
3. **Giới hạn mỗi phần 256 MiB:** giá trị `--max-part-bytes` mặc định là 256 MiB để tải trên di động và bộ đệm Cloudflare R2 ổn định.
4. **Không giới hạn số pack:** `libakaine_packs73.so` đã gỡ trần 100 pack gốc, nên `build_content_bundle.py` kiểm tra hợp lệ ID pack, tham chiếu `pack_parent` và chống vòng lặp mà không giới hạn số lượng pack.

## Bước 1: Chuẩn bị thư mục nền và thư mục overlay

Đặt bản bundle nền `7.3.1` đã xác minh (chứa `manifest.json` và `<prefix>_0.cb`, `<prefix>_1.cb`, ...) vào `$workRoot\bundle-source\`, và chỉ đặt các file thêm mới hoặc thay đổi (theo đường dẫn tương đối trong bundle như `songs/songlist`, `songs/packlist`, `img/...`) vào `$workRoot\bundle-overlay\`.

## Bước 2: Build và tự kiểm tra bundle mới

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
$alias    = "7.3.1.2-r1"
$version  = "7.3.1.2"
Set-Location $repoRoot

.\.venv\Scripts\python scripts\build_content_bundle.py `
    --source "$workRoot\bundle-source" `
    --overlay "$workRoot\bundle-overlay" `
    --output "$workRoot\bundles\$alias" `
    --alias "$alias" `
    --version "$version" `
    --catalogue-key "$workRoot\keys\catalogue.key"
```

Script sẽ xác minh hash từng đoạn trong bản nền, đối chiếu `songs/songlist` với `songs/packlist`, ký lại toàn bộ mục `pathToDetails` bằng HMAC-SHA256, ghi `<alias>_0.cb ...` + `<alias>.json`, đọc kiểm lại từng byte SHA-256 và xuất `build-report.json` cùng `ready-manifest.json`. Tuyệt đối không upload nếu lệnh thoát khác `0`.

## Bước 3: Upload các phần bundle bất biến lên Cloudflare R2

Upload các file `<alias>_*.cb` mới tạo lên bucket R2 theo tiền tố phiên bản (ví dụ `bundles/7.3.1.2-r1/`) bằng `rclone` hoặc bảng điều khiển Cloudflare, rồi kiểm tra từng URL trả về `HTTP 200` và đúng dung lượng trong `build-report.json`.

```bash
curl --head --fail --silent --show-error "https://assets.example.com/bundles/7.3.1.2-r1/7.3.1.2-r1_0.cb"
```

## Bước 4: Kích hoạt trên game server

Trên máy chủ Linux, chép manifest, `songlist` và `packlist` mới vào đúng vị trí, cập nhật `CONTENT_BUNDLE_TARGET_VERSION`, `CONTENT_BUNDLE_EPOCH` và bốn mã SHA-256 trong `server/config.py`, sau đó chạy `tools.check_content` trước khi khởi động lại:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

Lệnh `tools.check_content` bắt buộc phải in `7.3.1 content ready` trước khi restart service.

## Bước 5: Rollback nhanh

Vì các alias bundle cũ vẫn còn nguyên trên R2, việc quay về bản cũ chỉ mất chưa tới 30 giây:

1. Khôi phục manifest, `songlist`, `packlist` và các mã hash trước đó trong `config.py`.
2. Chạy lại `sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content`.
3. Khởi động lại `arcaea-server.service`.
