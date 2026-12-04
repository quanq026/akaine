# Chương 9: Thêm fan chart và đặt vào một pack

[English](../09-add-fan-chart.md) | Tiếng Việt

![Hai tuyến dữ liệu cho fan chart](../../images/guides/09-fan-chart-dual-pipeline.svg)

Để một fan chart native chơi được trọn vẹn trên Akaine 7.3.1, dữ liệu đi qua **hai tuyến đồng bộ**:

1. **Tuyến danh mục & màn chọn bài (Content Bundle):** `songs/songlist`, `songs/packlist`, ảnh pack và các asset chọn bài nằm trong `songs/dl_<song_id>/` (`1080_base.jpg`, `1080_base_256.jpg`, `preview.ogg`), đóng gói vào bundle `7.3.1.<N>` mới bằng `scripts/build_content_bundle.py` (full root độc lập) hoặc `server/tools/bundle_manager.py` (bản delta Bundle Matrix).
2. **Tuyến tải từng bài (Server / R2):** `base.ogg`, `0.aff`/`1.aff`/`2.aff`/`3.aff` (tùy chọn mã hóa AKFC), các file `*.wav` hiệu ứng arc và Video BGA (`video_1080.mp4`, `video_720.mp4` hoặc `video.mp4`), khai báo trong `server/database/song_metadata.json`, bảng `chart` của `server/database/arcaea_database.db` và `private/asset-manifest.json` trên R2 (nếu dùng protected-assets Worker).

## Các tính năng fan chart có sẵn trên client 7.3.1

- **Tab Mod trên sidebar:** đặt fan chart vào pack `xd_fan_album` (hoặc pack custom của bạn) với `"section": "variety"` trong `songs/packlist`. `libakaine_mod73.so` sẽ tự đẩy `xd_fan_album` sang section `8` (tab **Mod**) lúc chạy mà không làm hỏng parser `packlist` gốc.
- **Ô độ khó thứ 4 (`BYD` / `ETR`):** bài có `ratingClass == 3` và `rating > 0` tự đăng ký nút chuyển ô thứ 4 qua `byd_registry_gate`. Nhớ đặt `"world_unlock": false` cho fan chart `ratingClass == 3` để game không khóa sau World Mode.
- **Cú pháp April Fools AFF:** mở sẵn native quanh năm tại `0x1816c00`.
- **Video BGA native:** đặt `video_1080.mp4` (hoặc `video_720.mp4` / `video.mp4`) trong thư mục tải bài và khai báo trong `song["additional_files"]`; `gates/video_bga_gates.S` sẽ tự phát.
- **Hiệu ứng arc `.wav` tùy chỉnh:** khai báo mọi file `.wav` thêm trong `song["additional_files"]` để client tải về; `libakaine_wav73.so` đọc `dl_<song>/<name>.wav` từ cache và thay bằng WAV im lặng nếu thiếu file.

## Bước 1: Chuẩn bị bộ file của bài hát

Chọn một `song_id` viết thường khớp `^[a-z0-9_]+$` (ví dụ `myfanchart`) rồi chia file vào đúng hai tuyến:

- **Cho Content Bundle (`$workRoot\bundle-overlay\songs\dl_myfanchart\`):**
  - `1080_base.jpg` (`768x768`) và `1080_base_256.jpg` (`384x384`)
  - `preview.ogg` (đoạn nhạc nghe thử Ogg Vorbis 44.1 kHz stereo)
- **Cho lượt tải từng bài (R2 / server `songs/myfanchart/`):**
  - `base.ogg` (nhạc đầy đủ Ogg Vorbis 44.1 kHz stereo)
  - File chart (`0.aff`, `1.aff`, `2.aff` và/hoặc `3.aff`)
  - Tùy chọn `*.wav` SFX và `video_1080.mp4` / `video_720.mp4` / `video.mp4`

## Bước 2: Mã hóa `.aff` bằng AKFC (tùy chọn)

Nếu APK của bạn có bật `libakfcloader.so` ([Chương 6](06-build-android-client.md)), mã hóa từng file `.aff` bằng `akfc_public.pem` và lưu lại file `--receipt` để lấy chính xác MD5 bản rõ ở Bước 3:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
Set-Location $repoRoot

.\.venv\Scripts\python scripts\encrypt_akfc_aff.py `
    --source "$workRoot\staging\myfanchart\2.aff" `
    --public-key "$workRoot\keys\akfc_public.pem" `
    --song-id "myfanchart" `
    --file-name "2.aff" `
    --output "$workRoot\staging\myfanchart_akfc\2.aff" `
    --receipt "$workRoot\staging\myfanchart_akfc\2.aff.receipt.json"
```

Giữ file `.aff` bản rõ ở máy cục bộ—chỉ upload file `.aff` đã mã hóa lên server hoặc R2.

## Bước 3: Cập nhật `songlist`, `packlist`, `song_metadata.json` và `arcaea_database.db`

1. **`songs/songlist` và `songs/packlist`:**
   - Thêm bài vào `songs/songlist` với `"remote_dl": true`, `"set": "xd_fan_album"` (hoặc một ID pack hợp lệ trong `songs/packlist`), `"world_unlock": false` trên độ khó `ratingClass == 3` nếu có, và `"additional_files": [...]` liệt kê các file `*.wav` hoặc `video*.mp4` mà client cần tải thêm ngoài `base.ogg` và `.aff`.
   - Trong `songs/packlist`, khai báo `"id": "xd_fan_album"` với `"section": "variety"` (runtime Mod sẽ tự đưa nó sang tab thứ 6 **Mod**).
2. **`server/database/song_metadata.json`:**
   - `DownloadList` **chỉ** nhận hai trường `files` và `hashes` (MD5 hex thường 32 ký tự), **không** đưa ảnh bìa, `preview.ogg`, dung lượng byte hay SHA-256 vào đây:

```json
"myfanchart": {
  "files": ["base.ogg", "2.aff"],
  "hashes": {
    "base.ogg": "<32-hex-md5-of-base.ogg>",
    "2.aff": "<32-hex-md5-of-PLAINTEXT-2.aff>"
  }
}
```

   - **Lưu ý quan trọng:** Kể cả khi upload `2.aff` đã mã hóa AKFC, giá trị `hashes["2.aff"]` bắt buộc phải là MD5 của file `.aff` **bản rõ** (`report["source"]["md5"]` trong `2.aff.receipt.json`), tuyệt đối không dùng MD5 của bản mã hóa. Nhớ thêm cả các file `.wav`/`.mp4` đã khai báo ở `additional_files`.
3. **Chart constant trong `server/database/arcaea_database.db`:**
   - Thêm hoặc cập nhật dòng của bài vào bảng `chart` (`constant * 10`, điền `-1` cho độ khó không dùng) để `ptt_v7` tính Potential chính xác:

```sql
INSERT OR REPLACE INTO chart
  (song_id, name, rating_pst, rating_prs, rating_ftr, rating_byn, rating_etr)
VALUES
  ('myfanchart', 'My Fan Chart', -1, -1, 104, -1, -1);
```

## Bước 4: Upload file, cập nhật manifest Worker và phát hành bundle

1. Upload thư mục nhạc tải về (`myfanchart/`) lên R2 (`private/songs/myfanchart/` nếu dùng Worker bảo vệ, hoặc `songs/myfanchart/` nếu public; hoặc `/srv/akaine/repo/server/database/songs/myfanchart/` nếu phát trực tiếp từ Lightsail).
2. Nếu dùng Worker bảo vệ trên Cloudflare, thêm `"myfanchart": ["base.ogg", "2.aff"]` (kèm `.wav`/`.mp4` nếu có) vào `private/asset-manifest.json` rồi upload lên R2 (Worker tự nạp bản mới trong vòng 60 giây).
3. Chép `songs/songlist`, `songs/packlist` mới và thư mục `songs/dl_myfanchart/` (`1080_base.jpg`, `1080_base_256.jpg`, `preview.ogg`) vào `$workRoot\bundle-overlay\`, rồi build và phát hành bản `7.3.1.<N>` mới theo [Chương 7](07-build-release-content-bundle.md) (full root độc lập hoặc delta nhỏ qua Bundle Matrix). Đồng bộ `songlist` / `packlist` / `song_metadata.json` cùng mã SHA-256 trong `config.py` trên server, rồi kiểm tra và restart server:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
```

## Bước 5: Checklist playtest thực tế

1. Mở APK Akaine 7.3.1 đã ký và kiểm tra bundle `7.3.1.<N>` tải xong một lần duy nhất, không báo `-1013` và không lặp tải.
2. Vào Pack Select -> **Mod** (hoặc pack đích), chọn `myfanchart`, kiểm tra ảnh bìa và `preview.ogg`.
3. Tải bài (xác nhận biểu tượng tải biến mất hoàn toàn, không kẹt vòng lặp), chơi hết bài tới màn Result và kiểm tra server ghi điểm cùng Potential Best 50 đúng.
