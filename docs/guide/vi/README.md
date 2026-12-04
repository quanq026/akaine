# Dựng Akaine từ đầu

[English](../README.md) | Tiếng Việt

Bộ guide này đi từ đầu tới cuối để dựng server, thiết lập kho nội dung R2 và build APK Android Arcaea 7.3.1 đã vá. Trước khi thuê VPS, đọc qua [bộ tài nguyên riêng](04-private-resources.md) và [yêu cầu build client](06-build-android-client.md) để nắm rõ các file đầu vào cần chuẩn bị trên máy.

## Các tên ví dụ dùng xuyên suốt bộ guide

Thay các placeholder dưới đây bằng giá trị thật của bạn khi từng bước yêu cầu:

| Mục | Ví dụ |
| --- | --- |
| Domain | `example.com` |
| Game API | `api.example.com` |
| Link Play host (tùy chọn) | `link.example.com` |
| Asset host | `assets.example.com` |
| Lightsail instance | `akaine-server` |
| Lightsail region | Singapore (`ap-southeast-1`) |

Đừng đăng ký `example.com`; tên miền đó chỉ dùng làm ví dụ trong tài liệu.

## Trước khi copy lệnh

Làm gọn từng chương theo thứ tự. Mỗi thao tác thuộc đúng một trong ba nơi:

- **PowerShell**: cửa sổ Windows PowerShell trên máy bạn;
- **server shell**: terminal Linux sau khi SSH vào Lightsail;
- **Cloudflare/AWS dashboard**: bấm các nút giao diện trên trình duyệt (tên nút tiếng Anh được giữ nguyên để bạn dễ đối chiếu).

Khi lệnh hiện prompt hỏi thông tin, chỉ nhập đúng giá trị nó cần. Các chuỗi như `example.com`, `ACCOUNT_ID`, `MANIFEST-FILENAME` là placeholder cho tới khi bước đó bảo bạn thay. Giữ nguyên cửa sổ PowerShell đang mở trong suốt chương nếu các lệnh dùng biến `$`; lỡ đóng cửa sổ thì file trên ổ đĩa vẫn còn, chỉ cần chạy lại block khai báo biến.

Coi mọi bước verify là chốt chặn cứng. Nếu hash lệch, lệnh trả exit code khác 0, hoặc thiếu file đầu ra, dừng ngay tại đó và đọc lỗi đầu tiên trước khi chạy lại. File rơi rớt từ lệnh chạy lỗi không phải bằng chứng bước đó đã xong.

## Phần 1: nền tảng

1. [Akaine hoạt động như thế nào](01-architecture.md)
2. [Tạo AWS, Lightsail, Cloudflare và DNS](02-cloud-domain.md)
3. [Chuẩn bị máy Windows](03-workstation.md)
4. [Nhận và kiểm tra bộ tài nguyên riêng](04-private-resources.md)
5. [Cấu hình R2](05-cloudflare-content.md), [cài game server](05a-install-game-server.md), [chạy Discord bot tùy chọn](05b-discord-bot.md) và [thiết lập backup](05c-backup-recovery.md)

Xong Phần 1, bạn có tài khoản cloud đã bật 2FA/MFA, API trên Lightsail chạy sau HTTPS, kho R2 phân phối file, DNS Cloudflare và đủ công cụ trên máy Windows.

## Phần 2: Client Android

6. [Build, ký và kiểm thử client Android 7.3.1](06-build-android-client.md)
6a. [Điều khiển bản QA bằng Semantic CLI](06a-semantic-cli.md)

Chương 6 kiểm tra gói gốc Arcaea `7.3.1` (`1210500`) ARM64, build thư viện BoringSSL AKFC tùy chọn và chạy `python -m akaine_build build` để xuất file APK căn lề 16 KB, ký v2+v3 và trỏ về domain của bạn. Chương 6a hướng dẫn dùng `python -m akaine_cli` để test tự động qua ADB trên các bản build bật `--with-cli --debuggable`.

## Phần 3: phát hành nội dung

7. [Build và phát hành content bundle 7.3.1](07-build-release-content-bundle.md)

## Phần 4: kinh nghiệm từ những lỗi thật

8. [Kinh nghiệm và lỗi đã gặp khi làm Akaine](08-lessons-and-failures.md)

Chương 8 tổng hợp các sự cố thật đã ép phải thêm hàng loạt check trong repo: tách route API, kẹt vòng lặp bundle, selector gate, lệch contract tải bài, false positive trên emulator, bẫy cache CDN và rollback.

## Phần 5: mở rộng catalogue

9. [Thêm fan chart và đặt nó vào một pack](09-add-fan-chart.md)

Chương 9 đi hết vòng đời một fan chart custom: `songlist`/`packlist`, ảnh bìa và preview trong bundle, mã hóa AKFC, phát file qua protected R2, `song_metadata.json`, chart constant trong `arcaea_database.db`, test staging và kiểm tra lúc vào map.
