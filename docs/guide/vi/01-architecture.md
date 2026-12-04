# Akaine hoạt động như thế nào

[English](../01-architecture.md) | Tiếng Việt

Trước khi đụng vào server, nên nắm qua toàn bộ luồng dữ liệu. Akaine gồm năm phần: client Android, server Python, database SQLite, Cloudflare/R2 và Discord bot tùy chọn.

## Năm phần chính

### 1. Client Android

Đây là bản Arcaea `7.3.1` (`1210500`) `arm64-v8a` đã vá, cài trên điện thoại hoặc emulator. App vẽ menu, phát nhạc và chart, giải mã chart AKFC (nếu bật) và gửi toàn bộ request HTTPS về server của bạn thay vì server gốc.

### 2. Game server

Ứng dụng Python (`waitress` + Flask) chạy trên VPS Linux. Nó lo tài khoản, đăng nhập, quyền sở hữu bài/pack, partner, cloud save, score, World Mode, Potential Best 50 (`ptt_v7`) và cấp URL tải bundle/nhạc.

Guide dùng Amazon Lightsail vì giá cố định theo tháng và quản trị qua SSH khá gọn.

### 3. Cơ sở dữ liệu

Tài khoản, điểm số và tiến trình nằm gọn trong file SQLite ngay trên server (`arcaea_database.db` và `discord_bot.db` nếu chạy bot). Không cần dựng thêm PostgreSQL hay MySQL riêng.

Giữ cả hai file SQLite ở chế độ rollback-journal chuẩn (`DELETE` / `TRUNCATE` / `PERSIST`), **không** bật `WAL`. Flow tạo tài khoản dùng giao dịch `ATTACH DATABASE` xuyên 2 DB và chủ động từ chối chạy nếu một trong hai DB đang ở chế độ `WAL`. Tuyệt đối không commit database lên Git hay đóng gói vào bộ tài nguyên chia sẻ.

### 4. Cloudflare và R2

Cloudflare đảm nhiệm hai việc:

- **DNS & HTTPS proxy**: trỏ tên miền như `api.example.com` về IP Lightsail và bọc HTTPS phía trước server.
- **R2 object storage + Worker**: chứa file dung lượng lớn (content bundle, audio, chart mã hóa) ngoài Git và phát file bảo vệ qua URL có chữ ký HMAC ngắn hạn.

### 5. Discord bot (tùy chọn)

Lygus Bot chạy cùng máy với game server và đọc chung database SQLite. Bot hỗ trợ tạo/liên kết tài khoản, xem profile, lượt chơi gần nhất, tính lộ trình B50 với `/whatif` và vẽ ảnh B30/B39.

## Các tên miền dùng trong guide

Đừng dùng `example.com` theo nghĩa đen—hãy thay bằng domain bạn mua. Mỗi dịch vụ tách riêng một subdomain:

| Vai trò | Ví dụ | Mục đích | Chế độ Cloudflare |
| --- | --- | --- | --- |
| Game API | `api.example.com` | Login, tài khoản, score, save và API content bundle | Proxied (đám mây cam) sau khi dựng xong HTTPS |
| Link Play (tùy chọn) | `link.example.com` | Phòng multiplayer TCP/UDP legacy (không bắt buộc) | DNS only (đám mây xám) |
| Asset host | `assets.example.com` | Bundle/nhạc public và file protected tải qua chữ ký | R2 Custom Domain + Worker route |

Đừng gộp mọi thứ vào một hostname chỉ vì thấy login chạy được. Client Android gọi nhiều nhóm route khác nhau, còn Link Play không đi qua HTTP proxy của Cloudflare được.

Các thuật ngữ hay gặp:

| Thuật ngữ | Nghĩa là gì |
| --- | --- |
| App version | Phiên bản client Android. Repo này hỗ trợ `7.3.1`. |
| Content version | Phiên bản content bundle (`7.3.1.<N>`). Đổi được mà không cần build lại APK. |
| Bundle | File manifest (`<ver>.json`) kèm các file part `.cb` chứa catalogue và ảnh/preview ở màn chọn bài. |
| Remote song | Bài hát tải audio và `.aff` theo nhu cầu sau khi cài bundle. |
| Staging | Môi trường test tách biệt để kiểm thử trước khi đẩy lên production. |
| Production | Server thật cho người chơi sử dụng. |
| Artifact | File đầu ra cụ thể (APK, manifest, bundle part) định danh bằng hash SHA-256. |

## Luồng đăng nhập

1. Client Android gửi request HTTPS tới `api.example.com`.
2. Cloudflare phân giải DNS và chuyển request về static IP của Lightsail.
3. nginx giải mã TLS rồi proxy về server Python đang lắng nghe nội bộ trên `127.0.0.1`.
4. Server Python truy vấn SQLite rồi trả JSON ngược lại qua nginx và Cloudflare.

```text
Android client
      |
      | HTTPS request to api.example.com
      v
Cloudflare DNS and HTTPS proxy
      |
      v
Lightsail fixed IP
      |
      v
nginx -> Python game server -> SQLite database
```

## Luồng tải bài hát

Game server không tự bơm file nhạc lớn. Nó kiểm tra phiên đăng nhập, ký URL ngắn hạn cho file bảo vệ rồi trả link để client tải trực tiếp từ R2/Cloudflare.

```text
Client asks game server for a song
      |
Game server checks the account and creates download URLs
      |
Client downloads approved files from assets.example.com / R2
```

## Link Play (tùy chọn)

Chơi 7.3.1 solo bình thường chỉ cần `api.example.com` và `assets.example.com` qua HTTPS. Link Play là tính năng multiplayer legacy tùy chọn chạy trực tiếp qua TCP (`10901`) và UDP (`10900`). HTTP proxy miễn phí của Cloudflare không chuyển tiếp hai port này, nên nếu bật Link Play, `link.example.com` phải để **DNS only** trỏ thẳng về IP Lightsail.

## Khoanh vùng lớp lỗi trước khi sửa

Cùng một lỗi trên màn hình có thể bắt nguồn từ DNS, nginx, Python, R2 hoặc APK. Kiểm tra đúng chỗ trước khi đụng vào config:

| Hiện tượng | Kiểm tra đầu tiên |
| --- | --- |
| Domain không phân giải | Bản ghi DNS trên Cloudflare và trạng thái nameserver |
| Trình duyệt vào được nginx nhưng API báo lỗi | Log `systemd` và `server/config.py` |
| Login được nhưng gọi API khác lỗi | Route patch trong client cho đúng nhóm API đó |
| Bundle không tải được hoặc tải lặp vô hạn | Response `/game/content_bundle`, đường dẫn R2 và hash manifest/part |
| Bài hiện lên nhưng icon tải không biến mất | `song_metadata.json`, allowlist manifest của Worker và object trên R2 |
| Tải xong nhưng bấm Play bị crash | File `.aff`/`.ogg` được tải, AKFC loader/key và `logcat` |
| Lưu điểm xong nhưng Potential sai | Chart constant trong bảng `chart` của `arcaea_database.db` và công thức `ptt_v7` |

DNS chạy được không chứng minh Python đã ổn, và tải xong bundle không đảm bảo `songlist` hay hash bên trong hợp lệ.

## File nào nằm ở đâu

GitHub chứa code server, Discord bot, bộ patch Android, script và tài liệu. Bộ tài nguyên riêng chứa baseline game gốc và asset thương mại/custom không được đưa lên Git.

Credential AWS, Cloudflare, Discord, database SQLite người chơi, log và key ký APK/AKFC luôn nằm trên máy do bạn toàn quyền kiểm soát.

Tiếp theo: [Tạo cloud server và nối tên miền](02-cloud-domain.md).
