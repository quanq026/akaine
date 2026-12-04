# Akaine 7.3.1

[English](README.md) | Tiếng Việt

![Akaine](docs/images/akaine-hero.png)

<p align="center">
  <a href="https://discord.gg/9BBXhX7DkN"><img alt="Tham gia Discord" src="https://img.shields.io/badge/Discord-Join-5865F2?style=flat&amp;logo=discord&amp;logoColor=white"></a>
  <a href="patches/arcaea-7.3.1-arm64/"><img alt="Mã patch 7.3.1" src="https://img.shields.io/badge/Patch_source-7.3.1-547EA8?style=flat"></a>
  <a href="docs/guide/vi/06-build-android-client.md"><img alt="Android arm64" src="https://img.shields.io/badge/Android-arm64-3DDC84?style=flat&amp;logo=android&amp;logoColor=white"></a>
  <a href="https://github.com/quanq026/akaine/search?l=python"><img alt="Python và C++" src="https://img.shields.io/badge/Code-Python%20%2B%20C%2B%2B-3776AB?style=flat"></a>
  <br>
  <a href="README.md"><img alt="Hướng dẫn tiếng Anh và tiếng Việt" src="https://img.shields.io/badge/Docs-EN%20%2F%20VI-547EA8?style=flat"></a>
  <a href="https://github.com/quanq026/akaine/stargazers"><img alt="Số sao GitHub" src="https://img.shields.io/github/stars/quanq026/akaine.svg?style=flat&amp;label=Stars&amp;color=D5A64E"></a>
  <a href="LICENSE"><img alt="Giấy phép MIT" src="https://img.shields.io/github/license/quanq026/akaine?style=flat&amp;color=6B7280"></a>
</p>

<p align="center">
  <strong><a href="docs/guide/vi/06-build-android-client.md">Build client Android 7.3.1</a></strong> ·
  <a href="docs/guide/vi/README.md">Bắt đầu hướng dẫn server</a> ·
  <a href="https://discord.gg/9BBXhX7DkN">Discord</a>
</p>

Akaine là mã nguồn công khai và bộ hướng dẫn từ con số 0 giúp bạn tự dựng private server và **build trọn gói client Android `arm64-v8a` cho Arcaea `7.3.1` (`versionCode 1210500`)** chỉ trong một lệnh. Hướng dẫn bắt đầu từ máy Windows trắng và tài khoản cloud mới—không yêu cầu kinh nghiệm Linux, Cloudflare hay Android NDK trước đó.

Toàn bộ kho mã nguồn này chỉ nhắm đúng **Arcaea `7.3.1` (`1210500`, Android `arm64-v8a`)**. Các bản cũ hoặc mới hơn có layout binary và offset native khác nên không nằm trong phạm vi repo này. Gói game thương mại, nhạc, chart và khóa riêng không bao giờ được lưu trong Git; bạn cung cấp chúng ở máy cục bộ khi build và triển khai.

| Bạn muốn làm gì | Bắt đầu ở đâu |
| --- | --- |
| Build APK Android 7.3.1 hoàn chỉnh trong 1 lệnh | [Chương 6: Build, ký và kiểm thử client Android](docs/guide/vi/06-build-android-client.md) |
| Tự dựng server từ máy trắng | [Bắt đầu hướng dẫn từ đầu](docs/guide/vi/README.md) |
| Đọc kiến trúc patch native 7.3.1 | [Cây mã patch & kiến trúc Arcaea 7.3.1 ARM64](patches/arcaea-7.3.1-arm64/README.md) |

**Ba đầu vào cần chuẩn bị trước khi thuê VPS:**

1. **Gói client gốc:** file XAPK ARM64 gốc của Arcaea `7.3.1` (`1210500`) (được `python -m akaine_build` tự kiểm tra SHA-256 và gộp).
2. **Bộ nội dung 7.3.1 để self-host:** [bộ tài nguyên nền 7.3.1](docs/guide/vi/04-private-resources.md) gồm manifest, các phần bundle, songlist/packlist và thư mục nhạc tải từng bài.
3. **Khóa của riêng bạn (tạo cục bộ, luôn để ngoài Git):** keystore ký APK Android, khóa HMAC danh mục 64 byte (`--generate-catalogue-key`), và tùy chọn cặp khóa RSA-3072 AKFC + thư viện BoringSSL cho fan chart mã hóa.

## Tính năng

### Server

| Tính năng | Khả năng hỗ trợ |
| --- | --- |
| Tài khoản và bảo mật | Đăng ký, đăng nhập, băm mật khẩu `scrypt` (tự nâng cấp SHA-256 cũ), giới hạn tần suất theo IP, chống CSRF và phiên web admin 8 giờ. |
| Điểm số và Potential | Gửi/kiểm tra điểm, lịch sử chơi, Potential Best 50 (`ptt_v7`) và bảng xếp hạng bài hát. |
| Bạn bè và Cloud Sync | Danh sách bạn bè, so sánh điểm, đồng bộ dữ liệu lưu và chính sách mở khóa nội dung chung. |
| World và Course Mode | Bản đồ, thể lực, tiến trình, nhân vật, cấp độ, thức tỉnh, kỹ năng nhân vật và Course Mode. |
| Bài hát, pack và nội dung | Danh mục động, sở hữu bài/pack, cập nhật content bundle, tải từng bài, tự mở rộng bài đích Anomaly và chart mã hóa AKFC. |
| Quản trị và Discord bot | Web admin (tắt mặc định để an toàn), công cụ CLI tạo tài khoản, liên kết Discord, hồ sơ, lượt chơi gần đây và ảnh B30. |

Cài đặt: [game server](docs/guide/vi/05a-install-game-server.md) ·
[Discord bot](docs/guide/vi/05b-discord-bot.md) ·
[content bundle](docs/guide/vi/07-build-release-content-bundle.md).

### Client Android `arm64-v8a` 7.3.1 (`python -m akaine_build build`)

| Tính năng | Khả năng hỗ trợ |
| --- | --- |
| Bộ build 4 pha trong 1 lệnh | Xác minh gói gốc `7.3.1` (`1210500`), vá ELF một lượt có tự kiểm tra hoàn nguyên từng bit, biên dịch song song các `.so` native, vá DEX/AXML/ARSC/CSB, căn lề 16 KB và ký v2+v3. |
| Tự trỏ domain và khóa danh mục | Trỏ toàn bộ API/login/bundle sang domain HTTPS của bạn (URL gốc tối đa 31 ký tự ASCII) và nhúng khóa HMAC danh mục 64 byte của riêng bạn. |
| Không giới hạn pack và mục Mod | Kho pack sở hữu động (`libakaine_packs73.so`) bỏ trần 100 pack gốc, kèm tab thứ 6 **Mod** trên sidebar (`libakaine_mod73.so`). |
| Fan chart native, AKFC và Video BGA | Chơi fan chart native, giải mã `.aff` AKFC (`libakfcloader.so`), định tuyến WAV tùy chỉnh + tự fallback im lặng (`libakaine_wav73.so`), mở khóa cú pháp April Fools AFF và phát Video BGA (`video_1080.mp4`/`video_720.mp4`/`video.mp4`). |
| 120 FPS và các bản vá gameplay | Điều nhịp 60/120 Hz API 30+, cắt vẽ ngoài khung nhìn, VBO orphaning, sửa lỗi 0-HP trên gauge Hard/Nullified, bảo vệ overlay Pack Append thiếu ảnh, mở skill Lagrange, nút chuyển BYD/ETR ô thứ 4 và công tắc Anomaly Replay. |
| Semantic CLI qua ADB (tùy chọn) | Cờ `--with-cli` (`libakaine_cli73.so`) đi kèm `python -m akaine_cli` để kiểm thử tự động không cần click tọa độ. |

Sử dụng: [build client](docs/guide/vi/06-build-android-client.md) ·
[lệnh CLI (tiếng Anh)](docs/guide/06a-semantic-cli.md) ·
[thêm fan chart native](docs/guide/vi/09-add-fan-chart.md).

## Bạn sẽ dựng được gì

Sau khi hoàn thành hướng dẫn, bạn sẽ có:

- một Linux server trên Amazon Lightsail chạy sau nginx + HTTPS + Cloudflare
- kho Cloudflare R2 riêng cho content bundle 7.3.1 và tài nguyên nhạc được bảo vệ
- file APK **Akaine 7.3.1** đã vá, căn lề 16 KB, ký bằng khóa của bạn và trỏ về domain riêng
- quy trình build và phát hành content bundle 7.3.1 lặp lại được (`scripts/build_content_bundle.py`)
- Discord bot tùy chọn cho tài khoản và ảnh B30, cùng lịch backup tự động

![Tổng quan nền tảng Akaine](docs/images/akaine-platform-overview.svg)

## Cấu trúc repo

- [akaine_build/](akaine_build/): Công cụ 1 lệnh chuẩn bị gói gốc (`prepare`) và build trọn gói APK 7.3.1 (`build`), xử lý ELF/DEX/AXML/CSB, căn lề 16 KB và ký v2/v3.
- [patches/arcaea-7.3.1-arm64/](patches/arcaea-7.3.1-arm64/): Cây patch 7.3.1 `arm64-v8a` tự chủ gồm bảng symbol `lock73.json`, 14 file spec tính năng, assembly gate ARM64, module C++ native, Smali và ảnh divider Mod.
- [akaine_cli/](akaine_cli/): Bộ điều khiển ADB ngữ nghĩa cho các bản build QA bật `--with-cli`.
- [server/](server/): Game server Arcaea 7.3.1 đã gia cố bảo mật (`waitress` + SQLite + kiểm soát nội dung + công cụ AKFC).
- [scripts/](scripts/): Bộ build content bundle 7.3.1, công cụ tạo khóa/mã hóa AKFC, script build BoringSSL Android, kiểm tra máy trạm và kiểm tra CI.
- [cloudflare/protected-assets/](cloudflare/protected-assets/): Cloudflare Worker phát tài nguyên R2 có chữ ký.
- [server/tools/discord_bot.py](server/tools/discord_bot.py): Discord bot tùy chọn cho liên kết tài khoản, lịch sử chơi và ảnh B30.

## Bắt đầu hướng dẫn

- [Build ngay APK Android 7.3.1](docs/guide/vi/06-build-android-client.md) nếu bạn đã có server và công cụ build Android.
- [Đi theo toàn bộ hướng dẫn từ đầu](docs/guide/vi/README.md) nếu bạn mới bắt đầu.

1. [Tìm hiểu hệ thống hoạt động như thế nào](docs/guide/vi/01-architecture.md).
2. [Tạo cloud server và kết nối tên miền](docs/guide/vi/02-cloud-domain.md).
3. [Chuẩn bị máy Windows](docs/guide/vi/03-workstation.md).
4. [Nhận và kiểm tra bộ tài nguyên riêng](docs/guide/vi/04-private-resources.md).
5. [Cấu hình R2](docs/guide/vi/05-cloudflare-content.md), [cài game server](docs/guide/vi/05a-install-game-server.md), [chạy Discord bot tùy chọn](docs/guide/vi/05b-discord-bot.md) và [thiết lập backup](docs/guide/vi/05c-backup-recovery.md).
6. [Build, ký và kiểm thử client Android 7.3.1](docs/guide/vi/06-build-android-client.md).
7. [Build và phát hành content bundle 7.3.1](docs/guide/vi/07-build-release-content-bundle.md).
8. [Đọc kinh nghiệm và lỗi đã gặp khi xây dựng Akaine](docs/guide/vi/08-lessons-and-failures.md).
9. [Thêm fan chart và đặt nó vào một pack](docs/guide/vi/09-add-fan-chart.md).

## Ghi công

Akaine ghi công [Lost-MSth/Arcaea-server](https://github.com/Lost-MSth/Arcaea-server) như một nguồn tham khảo upstream cho phần server.

## Giấy phép và quyền sở hữu

Những phần mã nguồn thuộc Akaine được phát hành theo giấy phép MIT. Mã nguồn của bên thứ ba tiếp tục sử dụng giấy phép gốc của nó. Giấy phép MIT không cấp quyền phân phối lại game client thương mại, âm nhạc, chart, artwork hoặc tài sản khác thuộc sở hữu của bên thứ ba.
