# Chương 7: Build và phát hành content bundle 7.3.1

[English](../07-build-release-content-bundle.md) | Tiếng Việt

![Các làn phát hành content bundle](../../images/guides/07-content-bundle-release-lanes.svg)

Mọi thay đổi catalogue trong game (`songs/songlist`, `songs/packlist`, ảnh bìa pack hay tài nguyên màn chọn bài) đều đóng gói thành **content bundle full-root Arcaea `7.3.1`** bất biến bằng [`scripts/build_content_bundle.py`](../../../scripts/build_content_bundle.py).

## Nguyên tắc phát hành bắt buộc

1. **Không bao giờ ghi đè bundle đang chạy trên R2:** mỗi đợt phát hành dùng một phiên bản 4 cụm tăng dần (`7.3.1.2`, `7.3.1.3`, ...) cùng alias mới (`7.3.1.2-r1`). Cloudflare cache `/bundle/*` trọn 1 năm (Chương 5), nên ghi đè tại chỗ sẽ làm client dính lệch hash.
2. **Dùng đúng catalogue HMAC key của APK:** truyền chính xác file `--catalogue-key` 64 byte đã nhúng vào APK ở [Chương 6](06-build-android-client.md). Lệch HMAC trong `pathToDetails` sẽ khiến game báo lỗi `-1013`.
3. **Trần 256 MiB mỗi part:** `--max-part-bytes` mặc định 256 MiB để tải trên di động và cache trên R2 luôn ổn định.
4. **Không giới hạn số pack:** `libakaine_packs73.so` đã gỡ trần 100 pack gốc, nên `build_content_bundle.py` kiểm tra hợp lệ ID pack, tham chiếu `pack_parent` và chống vòng lặp mà không giới hạn số lượng pack.

## Bước 1: Chuẩn bị thư mục source nền và overlay

Đặt bản bundle nền `7.3.1` đã xác minh (gồm manifest `<prefix>.json` và `<prefix>_0.cb`, `<prefix>_1.cb`, ...) vào `$workRoot\bundle-source\`, và chỉ đặt các file mới hoặc đã sửa vào `$workRoot\bundle-overlay\` theo đường dẫn tương đối trong bundle (`songs/songlist`, `songs/packlist`, `songs/dl_<id>/1080_base.jpg`, `img/...`).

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

Script kiểm tra hash từng đoạn của bản nền, đối chiếu `songs/songlist` với `songs/packlist`, ký lại toàn bộ mục `pathToDetails` bằng HMAC-SHA256, ghi `<alias>.json` + `<alias>_0.cb ...`, đọc ngược lại từng byte để verify SHA-256 và xuất `build-report.json` cùng `ready-manifest.json`. Nếu lệnh thoát khác `0`, dừng lại ngay.

## Bước 3: Upload manifest và các part lên thư mục phẳng `bundle/` trên R2

Upload **cả** `<alias>.json` lẫn toàn bộ `<alias>_*.cb` trực tiếp vào prefix phẳng `bundle/` của bucket R2 (khớp với `bundle_download_url_prefix = 'https://assets.example.com/bundle'` và Cache Rule `/bundle/` ở Chương 5), sau đó kiểm tra `HTTP 200` và kích thước khớp `build-report.json`:

```bash
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1.json"
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1_0.cb"
```

## Bước 4: Kích hoạt trên game server

Chép `<alias>.json` vào `server/database/bundle/`, cập nhật `database/songs/songlist` và `database/client_catalogs/7.3.1/packlist`, rồi sửa các mục sau trong `server/config.py`:

- `FRESH_INSTALL_APP_BUNDLE_OVERRIDES = {'7.3.1': '7.3.1.2-r1'}` (khớp `versionNumber` / alias mới)
- `DYNAMIC_CLIENT_7_3_CATALOG_EPOCH` (tăng sang epoch phát hành mới)
- `bundle_download_url_prefix = 'https://assets.example.com/bundle'`
- bốn mã SHA-256 ghim (`songlist`, `song_metadata.json`, `packlist` và bundle manifest)

Chạy `tools.check_content` kiểm tra xanh trước khi khởi động lại `systemd`:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

Không restart nếu `tools.check_content` chưa in `7.3.1 content ready`.

## Bước 5: Rollback nhanh

Vì các alias bundle cũ vẫn giữ nguyên trên R2, quay lại bản trước mất chưa đầy 30 giây:

1. Khôi phục manifest, `songlist`, `packlist` và các giá trị `config.py` trước đó trên server.
2. Chạy lại `sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content`.
3. Khởi động lại `arcaea-server.service`.
