# Chương 8: Kinh nghiệm và lỗi đã gặp khi làm Akaine 7.3.1

[English](../08-lessons-and-failures.md) | Tiếng Việt

![Bản đồ chẩn đoán lỗi Akaine](../../images/guides/08-diagnostic-map.svg)

Mọi chốt chặn trong `akaine_build`, `build_content_bundle.py` và `server/` đều sinh ra từ những sự cố thật khi dựng Arcaea `7.3.1` (`1210500`). Tra bảng này trước để khoanh vùng đúng lớp lỗi thay vì sửa mù.

## 1. Lỗi content bundle `-1013` và vòng lặp tải vô hạn

- **Biểu hiện:** Client tải đi tải lại content bundle hoặc dừng ngay ở mã `-1013`.
- **Nguyên nhân:**
  1. `pathToDetails` trong manifest bundle được ký bằng khóa HMAC 64 byte khác với khóa đã nhúng trong APK (`catalogue_auth`).
  2. `songs/songlist` hoặc `songs/packlist` trên server lệch so với file nằm trong bundle (`tools.check_content` sẽ chặn lỗi này trước khi restart).
  3. Ghi đè thẳng lên file bundle đang chạy trên R2 trong khi Cloudflare vẫn cache bản cũ suốt 1 năm.
  4. Manifest delta tự chế chỉ ghi một phần `pathToHash` thay vì toàn bộ cây file đích, hoặc dùng version 5 cụm (`7.3.1.2.1`) thay vì đúng 4 cụm (`7.3.1.21`).
- **Cách xử lý:** Truyền đúng cùng một file `--catalogue-key` cho cả `python -m akaine_build build` lẫn `scripts/build_content_bundle.py` / `server/tools/bundle_manager.py`, chạy `bundle_manager.py verify` + `matrix-test` trước khi upload, không bao giờ ghi đè file đang chạy trên R2, và luôn chạy `python -m tools.check_content` trước khi restart `arcaea-server.service`. Nếu đã có người chơi tải nhầm bản lỗi, dùng `bundle_manager.py rollback --evacuate` ([Chương 7](07-build-release-content-bundle.md)) thay vì hạ `versionNumber`.

## 2. Giới hạn 31 byte ASCII của URL gốc API

- **Biểu hiện:** `akaine_build build` từ chối tham số `--api-url`.
- **Nguyên nhân:** `libcocos2dcpp.so` chứa URL API chung trong vùng XOR tĩnh (`routes.shared_api`) với keystream 32 byte (`31` ký tự ASCII + byte `\0`).
- **Cách xử lý:** Giữ URL API gốc ngắn gọn (`https://api.example.com/` chỉ 24 byte). `--login-url` nằm ở assembly gate riêng (`routes_gates.S`) nên không bị giới hạn 31 byte này.

## 3. Căn lề trang 16 KB trên Android 15+ và quy tắc `W^X`

- **Biểu hiện:** APK chạy ổn trên máy Android cũ nhưng văng ngay lúc mở trên thiết bị Android 15+ dùng page size 16 KB (`dlopen failed: ... is not 16 KB aligned`).
- **Nguyên nhân:** Mở rộng `PHDR[1]` không tròn bội số 16 KB, hoặc thiếu `-Wl,-z,max-page-size=16384` / `zipalign -P 16`.
- **Cách xử lý:** `akaine_build` luôn chèn đúng bội số `0x4000` vào VA gap của `PHDR[1]`, kiểm tra căn lề `0x4000` + `W^X` trên từng `.so` xuất ra, và tự chạy `zipalign -c -P 16 4`.

## 4. Thiếu file `.wav` SFX ở fan chart (`libfmodProvider` `SIGABRT`)

- **Biểu hiện:** Vào chơi fan chart thì game crash native trong FMOD khi thiếu hoặc lỗi đọc file `.wav` hiệu ứng arc.
- **Nguyên nhân:** `libfmodProvider.so` ném exception C++ không bắt được khi `FMOD::System::createSound` thất bại trên `dl_<song>/<file>.wav`.
- **Cách xử lý:** `libakaine_wav73.so` tìm `dl_<song>/*.wav` trong cache của app và tự thay bằng file PCM WAV im lặng 172 byte (`_akaine_silent.wav`) nếu file gốc vắng mặt.

## 5. Crash do thiếu ảnh overlay Pack Append (`Sprite::create` trả `NULL`)

- **Biểu hiện:** Mở Pack Select khi offline hoặc chưa mua pack append bị crash native.
- **Nguyên nhân:** `Sprite::create` gốc trả `nullptr` khi thiếu texture overlay append rồi chỗ gọi truy cập thẳng con trỏ rỗng.
- **Cách xử lý:** `sprite_create_overlay_safe` trong `gates/classic_gates.S` chặn cả hai vị trí gọi (`0xc2c044`, `0xd5d658`) và fallback sang `img/songselect/append_overlay_backshape.png`.

## 6. Lỗi race 0-HP vẫn báo `TRACK COMPLETE` trên gauge Hard / Nullified

- **Biểu hiện:** Miss nốt cuối trên thanh máu Hard (kể cả Lacrymira Nullified) đôi khi hiện `0` HP nhưng vẫn tính `TRACK COMPLETE`.
- **Nguyên nhân:** Thứ tự kết thúc bài để `hp <= 0.0f` đi vào `Result::init` mà chưa bật cờ thua, hoặc làm tròn `0.0f < hp < 1.0f` xuống `0`.
- **Cách xử lý:** `libakaine_perf73.so` hook `Result::init` (`0x1bb0cc0 + 0x10`) để ép `TRACK LOST` khi `hp <= 0.0f` trên gauge Hard và nâng phần dư sống sót lên `1.0f`.

## 7. Crash khi kích hoạt Anomaly do thiếu bài đích

- **Biểu hiện:** Chuyển cảnh Anomaly (`axiumcrisis` -> `grievouslady`, `etherstrike` -> `fractureray`) văng game nếu chưa tải bài đích.
- **Nguyên nhân:** Client chỉ yêu cầu tải danh sách file của bài nguồn.
- **Cách xử lý:** `server/core/download.py` tự mở rộng danh sách tải của bài nguồn Anomaly để kéo kèm bài đích, còn `libakaine_replay73.so` kiểm tra bài đích trước khi bật Anomaly Replay.

## 8. Hai cái bẫy ngầm dễ dính

- **Lệch MD5 AKFC trong `song_metadata.json`:** `DownloadList` đối chiếu theo MD5 của file `.aff` **bản rõ** (`report["source"]["md5"]` từ `encrypt_akfc_aff.py`), không phải MD5 của container AKFC đã mã hóa. Điền MD5 bản mã hóa sẽ làm bài kẹt vòng lặp tải.
- **Chế độ `WAL` trên SQLite:** Không bật `WAL` cho `arcaea_database.db` hay `discord_bot.db`. `BotRepository.create_account` chạy giao dịch `ATTACH DATABASE` xuyên 2 DB và chủ động từ chối nếu phát hiện `WAL`.

## 9. Bộ lệnh khoanh vùng nhanh server & TLS

Tách riêng kiểm tra Python nội bộ với nginx/Cloudflare trước khi sửa cấu hình:

```bash
sudo systemctl status arcaea-server.service --no-pager
sudo journalctl -u arcaea-server.service -n 80 --no-pager
curl --fail --silent --show-error http://127.0.0.1:18080/
curl --head --fail --silent --show-error https://api.example.com/
```
