# Chương 9: Thêm fan chart và đặt vào một pack

[English](../09-add-fan-chart.md) | Tiếng Việt

![Hai tuyến dữ liệu cho fan chart](../../images/guides/09-fan-chart-dual-pipeline.svg)

Một fan chart native chơi được trên Akaine 7.3.1 đi qua **hai tuyến đồng bộ**:

1. **Tuyến danh mục & ảnh bìa (Content Bundle):** `songs/songlist`, `songs/packlist` và ảnh pack/bìa đóng gói trong bản bundle `7.3.1.x` mới tạo bằng `scripts/build_content_bundle.py`.
2. **Tuyến tải từng bài (Server / R2):** `base.ogg`, `preview.ogg`, `0.aff`/`1.aff`/`2.aff`/`3.aff` (có thể mã hóa AKFC), `1080_base.jpg`, `1080_base_256.jpg`, file `*.wav` hiệu ứng arc tùy chọn và Video BGA tùy chọn (`video_1080.mp4`, `video_720.mp4` hoặc `video.mp4`), được khai báo trong `server/database/song_metadata.json` và `server/database/arcsong.db`.

## Tính năng fan chart được hỗ trợ trên 7.3.1

- **Danh mục Mod:** đặt pack tùy chỉnh vào danh mục `Mod` để hiển thị gọn dưới nút thứ 6 trên sidebar (`libakaine_mod73.so`).
- **Ô độ khó thứ 4 (`BYD` / `ETR`):** bài có mục `ratingClass == 3` và `rating > 0` sẽ tự đăng ký nút chuyển ô thứ 4 qua `byd_registry_gate`.
- **Cú pháp April Fools AFF:** mở khóa native tại `0x1816c00` không phụ thuộc ngày giờ.
- **Video BGA native:** đặt `video_1080.mp4` (và/hoặc `video_720.mp4`, `video.mp4`) trong thư mục tải bài; `gates/video_bga_gates.S` tự nhận diện và phát video nền.
- **Hiệu ứng arc `.wav` tùy chỉnh:** `libakaine_wav73.so` nạp `dl_<song>/<name>.wav` từ bộ nhớ đệm và tự fallback im lặng nếu thiếu file `.wav`.

## Bước 1: Chuẩn bị và kiểm tra thư mục bài hát

Tạo thư mục mang tên `song_id` viết thường không dấu (ví dụ `myfanchart`) chứa:

- `base.ogg` (Ogg Vorbis 44.1 kHz stereo) và `preview.ogg`
- `1080_base.jpg` (`512x512`) và `1080_base_256.jpg` (`256x256`)
- Các file chart (`0.aff`, `1.aff`, `2.aff` và/hoặc `3.aff`)
- Tùy chọn `*.wav` SFX và `video_1080.mp4` / `video_720.mp4` / `video.mp4`

## Bước 2: Mã hóa file `.aff` bằng AKFC (tùy chọn)

Nếu APK được build kèm `libakfcloader.so` ([Chương 6](06-build-android-client.md)), hãy mã hóa từng file `.aff` bằng khóa công khai suy ra từ khóa RSA-3072 của bạn (`akfc_private.pem`):

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
Set-Location $repoRoot

.\.venv\Scripts\python scripts\encrypt_akfc_aff.py `
    --private-key "$workRoot\keys\akfc_private.pem" `
    --song-id "myfanchart" `
    --difficulty 2 `
    --input "$workRoot\staging\myfanchart\2.aff" `
    --output "$workRoot\staging\myfanchart_akfc\2.aff"
```

Giữ các file `.aff` bản rõ ở máy cục bộ; chỉ upload các file `.aff` đã mã hóa AKFC lên server hoặc R2.

## Bước 3: Cập nhật `songlist`, `packlist` và `song_metadata.json`

1. Thêm bài mới vào `songs/songlist` (đặt `remote_dl: true`, trường `set` trỏ đúng một ID pack hợp lệ trong `songs/packlist`, và khai báo đúng `difficulties` / `rating`).
2. Thêm chart constant vào bảng `charts` trong `arcsong.db` trên server để Potential (`ptt_v7`) tính điểm chính xác.
3. Khai báo đầy đủ mọi file tải về (`base.ogg`, `2.aff`, ảnh bìa, `.wav` và `.mp4` nếu có) kèm dung lượng và mã băm vào `server/database/song_metadata.json`.

## Bước 4: Upload file nhạc và phát hành bundle 7.3.1 mới

1. Upload thư mục bài hát (`myfanchart/`) lên bucket nhạc trên R2 (hoặc `/srv/akaine/repo/server/database/songs/myfanchart/` nếu phát trực tiếp từ Lightsail).
2. Đặt `songs/songlist` và `songs/packlist` mới vào `$workRoot\bundle-overlay\songs\`.
3. Build, upload và kích hoạt bundle `7.3.1.x` mới theo [Chương 7](07-build-release-content-bundle.md):

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
```

## Bước 5: Danh sách kiểm thử thực tế trên thiết bị

1. Mở APK Akaine 7.3.1 đã ký và để game cập nhật bundle `7.3.1.x` hoàn tất (không báo `-1013`, không lặp tải).
2. Vào Pack Select -> **Mod** (hoặc pack đích), chọn `myfanchart`, kiểm tra ảnh bìa và phát `preview.ogg`.
3. Tải bài về máy, chơi hết bài tới màn hình Result và xác nhận server ghi nhận điểm số cùng Potential thành công.
