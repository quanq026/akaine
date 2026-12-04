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

Akaine là private server, bộ patch client Android `arm64-v8a` và tài liệu dựng từ con số 0 dành riêng cho **Arcaea `7.3.1` (`versionCode 1210500`)**. Bộ guide đi từ máy Windows trắng và tài khoản cloud mới, không yêu cầu bạn rành Linux, Cloudflare hay Android NDK từ trước.

Toàn bộ repo này khóa chặt vào **Arcaea `7.3.1` (`1210500`, Android `arm64-v8a`)**. Các bản game cũ hoặc mới hơn có layout binary và offset native khác nên không nằm trong phạm vi hỗ trợ. File game thương mại, nhạc, chart và private key tuyệt đối không lưu trong Git; bạn tự cung cấp ở máy cục bộ khi build và deploy.

| Mục tiêu | Bắt đầu ở đâu |
| --- | --- |
| Build trọn gói APK Android 7.3.1 trong 1 lệnh | [Chương 6: Build, ký và kiểm thử client Android](docs/guide/vi/06-build-android-client.md) |
| Dựng toàn bộ server từ máy trắng | [Hướng dẫn từ đầu](docs/guide/vi/README.md) |
| Xem kiến trúc patch native 7.3.1 | [Cây mã patch Arcaea 7.3.1 ARM64](patches/arcaea-7.3.1-arm64/README.md) |

**Ba thứ cần chuẩn bị sẵn trước khi thuê VPS:**

1. **Gói client gốc:** file XAPK ARM64 gốc của Arcaea `7.3.1` (`1210500`). `python -m akaine_build` tự kiểm tra SHA-256 và gộp các split APK.
2. **Bộ nội dung 7.3.1 để self-host:** [bộ tài nguyên riêng 7.3.1](docs/guide/vi/04-private-resources.md) gồm manifest, các file bundle part, `songlist`/`packlist` và thư mục nhạc tải từng bài.
3. **Key của riêng bạn (tạo cục bộ, luôn để ngoài Git):** keystore ký APK Android, catalogue HMAC key 64 byte (`--generate-catalogue-key`), cùng cặp key RSA-3072 AKFC + thư viện BoringSSL tùy chọn nếu muốn phát fan chart mã hóa.

## Tính năng

### Server

| Hạng mục | Hỗ trợ sẵn |
| --- | --- |
| Tài khoản & bảo mật | Đăng ký, đăng nhập, hash mật khẩu `scrypt` (tự nâng cấp hash SHA-256 cũ), rate limit theo IP, `ProxyFix` sau nginx, chống CSRF và phiên web admin 8 giờ. |
| Điểm số & Potential | Gửi/kiểm tra score, lịch sử chơi, Potential Best 50 của 7.3.1 (`ptt_v7`) và bảng xếp hạng chart. |
| Bạn bè & Cloud Sync | Danh sách bạn bè, so sánh điểm, đồng bộ save lên/xuống và chính sách mở khóa nội dung chung. |
| World & Course Mode | Map, stamina, tiến trình, partner, level, awakening, skill partner hỗ trợ sẵn và Course Mode. |
| Bài hát, pack & nội dung | Catalogue động, sở hữu bài/pack, cập nhật content bundle full-root hoặc delta Bundle Matrix (hot-reload `bundle_registry.json`), tải từng bài, mở rộng bài đích Anomaly và chart mã hóa AKFC. |
| Quản trị, API & Discord bot | Web admin tùy chọn (tắt mặc định), CLI tạo tài khoản, External API v1 bảo vệ bằng Bearer token và Lygus Discord bot cho liên kết tài khoản, profile, lượt chơi gần nhất, tính lộ trình B50 `/whatif` và ảnh B30/B39. |

Cài đặt: [game server](docs/guide/vi/05a-install-game-server.md) ·
[Discord bot](docs/guide/vi/05b-discord-bot.md) ·
[content bundle](docs/guide/vi/07-build-release-content-bundle.md) ·
[External API](docs/EXTERNAL_API.md).

### Client Android `arm64-v8a` 7.3.1 (`python -m akaine_build build`)

| Hạng mục | Hỗ trợ sẵn |
| --- | --- |
| Bộ build 4 pha trong 1 lệnh | Kiểm tra SHA-256 gói gốc `7.3.1` (`1210500`), vá ELF một lượt kèm tự kiểm tra hoàn nguyên từng bit, compile song song các `.so` native, vá DEX/AXML/ARSC/CSB, căn lề 16 KB và ký v2+v3. |
| Domain & catalogue key riêng | Trỏ toàn bộ API/login/bundle về domain HTTPS của bạn (URL gốc tối đa 31 byte ASCII) và nhúng catalogue HMAC key 64 byte riêng. |
| Không giới hạn pack & mục Mod | Kho pack sở hữu động (`libakaine_packs73.so`) bỏ trần 100 pack gốc, thêm tab thứ 6 **Mod** trên sidebar (`libakaine_mod73.so`). |
| Fan chart native, AKFC & BGA | Engine chart native giải mã `.aff` AKFC (`libakfcloader.so`), định tuyến WAV tùy chỉnh + silent fallback (`libakaine_wav73.so`), mở cú pháp April Fools AFF và phát Video BGA (`video_1080.mp4`/`video_720.mp4`/`video.mp4`). |
| 120 FPS & bản vá gameplay | Điều nhịp 60/120 Hz API 30+, viewport culling, VBO orphaning, sửa lỗi 0-HP trên gauge Hard/Nullified, chặn crash thiếu overlay Pack Append, bỏ khóa skill Lagrange, nút chuyển BYD/ETR ô thứ 4 và công tắc Anomaly Replay. |
| Semantic CLI qua ADB (tùy chọn) | Cờ `--with-cli --debuggable` (`libakaine_cli73.so`) đi kèm `python -m akaine_cli` để test QA tự động, không cần tap tọa độ mù. |

Sử dụng: [build client](docs/guide/vi/06-build-android-client.md) ·
[lệnh CLI](docs/guide/vi/06a-semantic-cli.md) ·
[thêm fan chart native](docs/guide/vi/09-add-fan-chart.md).

## Bạn sẽ có gì sau khi làm xong

Hoàn thành bộ hướng dẫn, bạn sẽ có:

- một server Ubuntu 24.04 trên Amazon Lightsail chạy sau nginx + HTTPS + Cloudflare
- một bucket Cloudflare R2 riêng cho content bundle 7.3.1 và tài nguyên nhạc có chữ ký
- một file APK **Akaine 7.3.1** đã vá, căn lề 16 KB, ký bằng keystore của bạn và trỏ về domain riêng
- quy trình build/release content bundle 7.3.1 lặp lại được (`scripts/build_content_bundle.py` cho full root và `server/tools/bundle_manager.py` cho bản delta + rollback tức thì)
- Lygus Discord bot tùy chọn cho tài khoản, ảnh B30/B39, `/whatif` B50 cùng lịch backup tự động

![Tổng quan nền tảng Akaine](docs/images/akaine-platform-overview.svg)

## Cấu trúc repo

- [akaine_build/](akaine_build/): Tool 1 lệnh chuẩn bị gói gốc (`prepare`) và build trọn gói APK 7.3.1 (`build`), xử lý ELF/DEX/AXML/CSB, căn lề 16 KB và ký v2/v3.
- [patches/arcaea-7.3.1-arm64/](patches/arcaea-7.3.1-arm64/): Cây patch 7.3.1 `arm64-v8a` tự chủ gồm `lock73.json`, 14 spec tính năng, assembly gate ARM64, module C++ native, Smali và ảnh divider Mod.
- [akaine_cli/](akaine_cli/): Bộ điều khiển ADB ngữ nghĩa trên PC cho các bản build QA bật `--with-cli --debuggable`.
- [server/](server/): Game server Arcaea 7.3.1 đã gia cố bảo mật (`waitress` + SQLite + content policy + router/CLI Bundle Matrix + tool AKFC).
- [scripts/](scripts/): Tool build content bundle 7.3.1, tạo key/mã hóa AKFC, script build BoringSSL Android, kiểm tra máy trạm và CI guard.
- [cloudflare/protected-assets/](cloudflare/protected-assets/): Cloudflare Worker phát file R2 theo chữ ký HMAC.
- [server/tools/discord_bot.py](server/tools/discord_bot.py): Lygus Discord bot tùy chọn cho liên kết tài khoản, lượt chơi gần nhất, `/whatif` B50 và ảnh B30/B39.

## Bắt đầu hướng dẫn

- [Build ngay APK Android 7.3.1](docs/guide/vi/06-build-android-client.md) nếu bạn đã có sẵn server và bộ công cụ Android.
- [Đi theo toàn bộ hướng dẫn từ đầu](docs/guide/vi/README.md) nếu bạn dựng mới hoàn toàn.

1. [Akaine hoạt động như thế nào](docs/guide/vi/01-architecture.md)
2. [Tạo cloud server và nối tên miền](docs/guide/vi/02-cloud-domain.md)
3. [Chuẩn bị máy Windows](docs/guide/vi/03-workstation.md)
4. [Nhận và kiểm tra bộ tài nguyên riêng](docs/guide/vi/04-private-resources.md)
5. [Cấu hình R2](docs/guide/vi/05-cloudflare-content.md), [cài game server](docs/guide/vi/05a-install-game-server.md), [chạy Discord bot tùy chọn](docs/guide/vi/05b-discord-bot.md) và [thiết lập backup](docs/guide/vi/05c-backup-recovery.md)
6. [Build, ký và kiểm thử client Android 7.3.1](docs/guide/vi/06-build-android-client.md) và [điều khiển bản QA bằng Semantic CLI](docs/guide/vi/06a-semantic-cli.md)
7. [Build và phát hành content bundle 7.3.1](docs/guide/vi/07-build-release-content-bundle.md)
8. [Kinh nghiệm và lỗi đã gặp khi làm Akaine](docs/guide/vi/08-lessons-and-failures.md)
9. [Thêm fan chart và đặt nó vào một pack](docs/guide/vi/09-add-fan-chart.md)

## Ghi công

Akaine tham khảo upstream từ [Lost-MSth/Arcaea-server](https://github.com/Lost-MSth/Arcaea-server) cho phần nền server.

## Giấy phép và quyền sở hữu

Code thuộc Akaine phát hành theo giấy phép MIT. Code bên thứ ba giữ nguyên giấy phép gốc. Giấy phép MIT không cấp quyền phân phối lại game client thương mại, nhạc, chart, artwork hay tài sản thuộc sở hữu của bên thứ ba.
