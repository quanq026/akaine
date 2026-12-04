# Chương 8: Kinh nghiệm và lỗi đã gặp khi xây dựng Akaine 7.3.1

[English](../08-lessons-and-failures.md) | Tiếng Việt

![Bản đồ chẩn đoán lỗi Akaine](../../images/guides/08-diagnostic-map.svg)

Mọi chốt kiểm tra trong `akaine_build`, `build_content_bundle.py` và `server/` đều xuất phát từ các sự cố thực tế khi vận hành Arcaea `7.3.1` (`1210500`). Hãy dùng bản đồ này để khoanh vùng lỗi nhanh thay vì đoán mò.

## 1. Lỗi content bundle `-1013` và vòng lặp tải lại vô hạn

- **Biểu hiện:** Client tải đi tải lại content bundle hoặc dừng ngay ở mã lỗi `-1013`.
- **Nguyên nhân:**
  1. `pathToDetails` trong manifest bundle được ký bằng khóa HMAC 64 byte khác với khóa đã nhúng trong APK (`catalogue_auth`).
  2. File `songs/songlist` hoặc `songs/packlist` trên server lệch so với file nằm trong bundle (`tools.check_content` sẽ chặn lỗi lệch SHA-256 này trước khi restart).
  3. Ghi đè trực tiếp lên file bundle đang chạy trên R2 thay vì phát hành alias mới bất biến.
- **Cách xử lý:** Luôn dùng cùng một file `--catalogue-key` cho cả `python -m akaine_build build` và `scripts/build_content_bundle.py`, luôn tăng phiên bản (`7.3.1.x`) + alias mới, và luôn chạy `python -m tools.check_content` trước khi khởi động lại `arcaea-server.service`.

## 2. Giới hạn 31 ký tự ASCII của URL gốc API

- **Biểu hiện:** `akaine_build build` từ chối tham số `--api-url`.
- **Nguyên nhân:** `libcocos2dcpp.so` lưu URL API gốc trong vùng dữ liệu XOR tĩnh (`routes.shared_api`) với keystream 32 byte (`31` ký tự ASCII + byte kết thúc chuỗi `\0`).
- **Cách xử lý:** Giữ tên miền API gọn (ví dụ `https://api.example.com/` dài 24 byte). URL đăng nhập (`--login-url`) đi qua gate riêng (`routes_gates.S`) nên không bị giới hạn 31 byte này.

## 3. Căn lề trang 16 KB trên Android 15+ và quy tắc `W^X`

- **Biểu hiện:** APK chạy bình thường trên máy Android cũ nhưng crash ngay khi mở trên thiết bị Android 15+ dùng page size 16 KB (`dlopen failed: ... is not 16 KB aligned`).
- **Nguyên nhân:** Mở rộng `PHDR[1]` không phải bội số 16 KB hoặc quên `-Wl,-z,max-page-size=16384` / `zipalign -P 16`.
- **Cách xử lý:** `akaine_build` luôn chèn đúng bội số `0x4000` vào VA gap của `PHDR[1]`, kiểm tra căn lề `0x4000` + `W^X` trên từng `.so` biên dịch ra, và tự chạy `zipalign -c -P 16 4`.

## 4. Thiếu file `.wav` SFX ở fan chart (`libfmodProvider` `SIGABRT`)

- **Biểu hiện:** Vào chơi fan chart thì game crash native trong FMOD khi thiếu hoặc lỗi đọc file `.wav` hiệu ứng arc.
- **Nguyên nhân:** `libfmodProvider.so` ném exception C++ không bắt được khi `FMOD::System::createSound` thất bại trên đường dẫn `dl_<song>/<file>.wav`.
- **Cách xử lý:** `libakaine_wav73.so` tự động định tuyến `dl_<song>/*.wav` từ bộ nhớ đệm ứng dụng và fallback sang file WAV im lặng 172 byte (`_akaine_silent.wav`) nếu file gốc thiếu hoặc hỏng.

## 5. Crash do thiếu ảnh overlay Pack Append (`Sprite::create` trả `NULL`)

- **Biểu hiện:** Vào màn hình chọn Pack ở trạng thái chưa mua pack hoặc offline thì ứng dụng crash native.
- **Nguyên nhân:** `Sprite::create` trả về `nullptr` khi thiếu ảnh overlay append và hàm gọi truy xuất thẳng con trỏ rỗng.
- **Cách xử lý:** `sprite_create_overlay_safe` trong `gates/classic_gates.S` chặn cả hai vị trí gọi (`0xc2c044`, `0xd5d658`) và tự fallback về `img/songselect/append_overlay_backshape.png`.

## 6. Lỗi race 0-HP vẫn báo `TRACK COMPLETE` trên gauge Hard / Nullified

- **Biểu hiện:** Miss nốt cuối trên thanh máu Hard (kể cả Lacrymira Nullified) đôi khi hiện `0` HP nhưng vẫn ghi `TRACK COMPLETE`.
- **Nguyên nhân:** Thứ tự kết thúc bài cho phép `hp <= 0.0f` đi vào `Result::init` mà chưa bật cờ thua, hoặc làm tròn xuống `0.0f < hp < 1.0f` thành `0`.
- **Cách xử lý:** `libakaine_perf73.so` hook `Result::init` (`0x1bb0cc0 + 0x10`) để ép `TRACK LOST` khi `hp <= 0.0f` trên các gauge Hard và nâng phần dư `0 < hp < 1` lên `1.0f`.

## 7. Crash khi kích hoạt Anomaly do thiếu bài đích

- **Biểu hiện:** Chuyển cảnh Anomaly (`axiumcrisis` -> `grievouslady`, `etherstrike` -> `fractureray`) bị văng game nếu chưa tải bài đích.
- **Nguyên nhân:** Client chỉ yêu cầu tải danh sách file của bài nguồn.
- **Cách xử lý:** `server/core/download.py` tự động mở rộng danh sách tải của bài nguồn Anomaly để kèm bài đích, và `libakaine_replay73.so` kiểm tra sẵn sàng bài đích trước khi bật Anomaly Replay.

## 8. Bộ lệnh khoanh vùng nhanh server & TLS

Khi client không kết nối được, hãy tách riêng kiểm tra service nội bộ với nginx/Cloudflare trước khi sửa cấu hình:

```bash
sudo systemctl status arcaea-server.service --no-pager
sudo journalctl -u arcaea-server.service -n 80 --no-pager
curl --fail --silent --show-error http://127.0.0.1:18080/
curl --head --fail --silent --show-error https://api.example.com/
```
