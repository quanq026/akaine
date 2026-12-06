# Chạy Discord bot

[English](../05b-discord-bot.md) | Tiếng Việt

Lygus Bot là thành phần tùy chọn, chạy song song cùng game server trên cùng database SQLite. Bot hỗ trợ tạo/liên kết tài khoản, xem lượt chơi gần nhất, tính lộ trình 7.3.1 Best 50 với `/whatif`, vẽ ảnh B30/B39 và xem bảng xếp hạng server. Hoàn thành [Chương 5a](05a-install-game-server.md) trước để có sẵn `arcaea_database.db`.

## Tạo Discord application

1. Vào [Discord Developer Portal](https://discord.com/developers/applications) và tạo một application mới.
2. Ở mục **Bot**, tạo/reset bot token và cất vào password manager (Discord chỉ hiện một lần).
3. Ở mục **Installation** / OAuth2, mời bot vào server Discord với scope `bot` và `applications.commands`, chỉ cấp quyền tối thiểu (xem kênh, gửi tin nhắn, nhúng embed, gửi file ảnh).

Xem thêm [tài liệu slash command của Discord](https://docs.discord.com/developers/docs/interactions/slash-commands) nếu chưa thấy lệnh hiện ra. Token là mật khẩu của bot, không phải Application ID công khai.

## Cấu hình `.lygus.env` trên Lightsail

```bash
sudo install -o akaine -g akaine -m 0600 /srv/akaine/repo/server/.env.example /srv/akaine/repo/server/.lygus.env
sudo -u akaine nano /srv/akaine/repo/server/.lygus.env
```

Dán bot token sau `LYGUS_BOT_TOKEN=`, kiểm tra mọi đường dẫn đều bắt đầu bằng `/srv/akaine/repo/server`, rồi thay `api.example.com` bằng API hostname thật của bạn.

Kiểm tra nhanh token và đường dẫn DB mà không in secret ra màn hình:

```bash
sudo -u akaine /srv/akaine/repo/.venv/bin/python - <<'PY'
from pathlib import Path
path = Path('/srv/akaine/repo/server/.lygus.env')
rows = dict(line.split('=', 1) for line in path.read_text().splitlines()
            if line and not line.startswith('#') and '=' in line)
assert rows.get('LYGUS_BOT_TOKEN'), 'Bot token is empty'
assert Path(rows['LYGUS_GAME_DB']).is_file(), 'Game database is missing'
print('Discord bot environment ready')
PY
```

Các biến đường dẫn hỗ trợ: `LYGUS_SERVER_ROOT`, `LYGUS_GAME_DB`, `LYGUS_MAPPING_DB`, `LYGUS_LOG_PATH` và tùy chọn `LYGUS_B30_GENERATOR` (mặc định `tools/b30_generator.py`). Nếu bạn nâng cấp từ file env cũ, xóa bỏ `LYGUS_CREATE_CLI` vì bot giờ tạo tài khoản trực tiếp bằng giao dịch Python nguyên tử, không gọi subprocess truyền mật khẩu qua argv.

**Chế độ journal của SQLite:** `BotRepository.create_account` dùng `ATTACH DATABASE` nối `arcaea_database.db` và `discord_bot.db` trong một giao dịch nguyên tử và sẽ từ chối chạy nếu một trong hai file bật `WAL`. Bản cài mới ở Chương 5a đã ở rollback-journal mặc định—đừng bật `WAL` cho cả hai file DB.

## Khởi động và kiểm tra

```bash
set -e
sudo install -o root -g root -m 0644 /srv/akaine/repo/server/lygus-bot.service /etc/systemd/system/lygus-bot.service
sudo systemctl daemon-reload
sudo systemctl enable --now lygus-bot.service
sudo systemctl is-active lygus-bot.service
```

Thấy `active` thì mở Discord kiểm tra bot online và gõ thử `/help`.

## Tạo tài khoản đầu tiên và các nhóm lệnh chính

1. Đảm bảo đã xong [bước nạp nội dung ở Chương 5a](05a-install-game-server.md#3-cung-cấp-content-file-đã-xác-minh)—`/create` cấp quyền sở hữu dựa trên catalogue đang cài trên server.
2. Gõ `/create` trong Discord rồi nhập username và password trong hộp thoại riêng, sau đó thử `/profile`.
3. Đăng nhập trên client 7.3.1, bấm **Cloud Sync → Download** để kiểm tra pack và partner. Khi thêm bài mới về sau, xem mục [tạo tài khoản và kiểm quyền](05a-install-game-server.md#tạo-tài-khoản-và-kiểm-quyền) để bù quyền cho acc cũ.

Các nhóm lệnh chính của bot:

- **Tài khoản & API key:** `/link` (tối đa 3 Discord liên kết 1 acc Akaine có phân quyền chủ chính, khóa sau 5 lần nhập sai và báo DM khi có liên kết mới), `/account` (quản lý liên kết, `⭐ Set Default`, `💎 Memories`, `🏅 Hide/Show #Rank`), `/default` (đổi nhanh acc mặc định), `/memories` (chủ chính chỉnh `0–9999`, 30 phút/lần), `/hiderank` (chủ chính bật/tắt ẩn huy hiệu `#rank` trên giao diện client Arcaea mà vẫn giữ nguyên PTT và BXH) và `/dev_key` (cấp Bearer key cá nhân read-only cho [External API v1](../../EXTERNAL_API.md), giới hạn `60 req / 60s`, chỉ đọc profile công khai).
- **Profile, điểm số & thẻ B30/B39:** `/profile`, `/recent` (`/rs`), `/score`, `/compare`, `/top`, `/progress`, `/b30`, `/b30n` (thẻ dọc Chieri tính `MAX` theo chuẩn 7.3.1 B50) và `/b30n2` (khổ ngang 16:10) nhận `username` Akaine hoặc `discord_profile`, đồng thời chặn người ngoài xem profile đang để riêng tư. Ảnh vẽ bằng Pillow từ thư mục cục bộ `assets/jackets/`, `assets/char/` và theme Apache-2.0 tùy chọn (`assets/card_theme/` từ `SkyDynamic/nonebot-plugin-arcaeabot`).
- **Bộ tính lộ trình 7.3.1 Best 50 `/whatif`:** chạy trực tiếp trên tài khoản đang liên kết của bạn (`target_ptt`, `chart_query`, `target_score`, `max_cc`, `include_custom`). Bot tự ước lượng trần độ khó hợp tay từ B50 hiện tại để mốc tăng PTT nhỏ không bị gợi ý map quá sức, hỗ trợ lên lộ trình 1 bài hoặc nhiều bài, có nút bật/tắt fan chart `xd_fan_album` và nút chuyển thẳng từ `/rs`.
- **Catalogue & bảng xếp hạng:** `/song`, `/random` (tự lọc theo dải độ khó vừa tay cho người đã liên kết trừ khi bạn chỉ định rõ mức level), `/lb` và `/ranking` (5 người mỗi trang).

Nếu service không lên, xem log gần nhất (nhớ không dán token hay log nhạy cảm ra ngoài):

```bash
sudo systemctl status lygus-bot.service --no-pager
sudo journalctl -u lygus-bot.service -n 60 --no-pager
```

Tiếp theo: [Sao lưu và khôi phục server](05c-backup-recovery.md).
