# Cài game server 7.3.1

[English](../05a-install-game-server.md) | Tiếng Việt

Chương này dựng API Akaine 7.3.1 trên Ubuntu 24.04 chạy sau nginx và HTTPS. Nhớ làm xong [cấu hình R2 và Cloudflare](05-cloudflare-content.md) trước để có sẵn bundle và signing secret. Bản cài mới bắt đầu với database SQLite trống; người chơi kết nối bằng APK 7.3.1 trỏ đúng domain của bạn ở Chương 6.

## 1. Chuẩn bị server Linux

SSH vào Lightsail bằng user `ubuntu`, file `.pem` và static IP từ Chương 2, rồi tạo tài khoản hệ thống `akaine` không có shell đăng nhập:

```bash
set -e
sudo apt update
sudo apt install -y git nginx python3-venv nano

if ! id akaine >/dev/null 2>&1; then
  sudo useradd --system --user-group --home-dir /srv/akaine --shell /usr/sbin/nologin akaine
fi
sudo install -d -o akaine -g akaine -m 0750 /srv/akaine
```

Chạy server dưới quyền `akaine` giúp tách biệt khỏi user SSH `ubuntu`. Nếu `apt` lỗi, xử lý dứt điểm trước khi clone repo.

## 2. Clone repo và cài package Python

Chạy trên thư mục `/srv/akaine/repo` mới và rỗng:

```bash
set -e
sudo -u akaine git clone https://github.com/quanq026/akaine.git /srv/akaine/repo
sudo -u akaine python3 -m venv /srv/akaine/repo/.venv
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m pip install -r /srv/akaine/repo/server/requirements.txt
sudo install -d -o akaine -g akaine /srv/akaine/repo/server/log
sudo install -d -o akaine -g akaine /srv/akaine/repo/server/database/backup

sudo -u akaine /srv/akaine/repo/.venv/bin/python -c 'import flask, cryptography, waitress; print("Server packages ready")'
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m compileall -q /srv/akaine/repo/server
```

Một venv này dùng chung cho cả game server lẫn Discord bot ở Chương 5b. Chờ dòng `Server packages ready` và `compileall -q` thoát im lặng.

## 3. Cung cấp content file đã xác minh

Public repo không chứa songlist hay file bundle thật. Lấy đúng bộ file cùng đợt từ bộ tài nguyên 7.3.1 của bạn:

```text
server songlist              -> database/songs/songlist
server song metadata         -> database/song_metadata.json
individual song files        -> database/songs/<song-id>/<file>
matching native packlist      -> database/client_catalogs/7.3.1/packlist
7.3.1 full-root manifest      -> database/bundle/<alias>.json
bundle parts                  -> R2 bundle/<alias>_0.cb ...
```

Manifest và các file `.cb` phải cùng một version alias. R2 giữ các file `.cb` (Chương 5); game server cần file manifest JSON, catalogue và metadata.

Mở **Windows PowerShell** để đẩy bộ file này vào thư mục intake tạm trên Lightsail:

```powershell
$sshKey = Get-Item (Read-Host "Full path to the Lightsail SSH private key")
$serverIp = Read-Host "Lightsail static IPv4 address"
$songlist = Get-Item (Read-Host "Full path to the verified server songlist")
$songMetadata = Get-Item (Read-Host "Full path to the verified song_metadata.json")
$bundleManifest = Get-Item (Read-Host "Full path to the verified 7.3.1 bundle manifest")
$packlist = Get-Item (Read-Host "Full path to the matching native packlist")
$songFiles = Get-Item (Read-Host "Full path to the verified songs folder from your content kit")
if (-not $songFiles.PSIsContainer -or $songFiles.Name -ne "songs") { throw "Choose the songs folder containing the song ID folders." }

ssh -i $sshKey.FullName "ubuntu@$serverIp" "install -d -m 700 /home/ubuntu/akaine-intake"
if ($LASTEXITCODE -ne 0) { throw "Could not create the private intake folder." }

scp -i $sshKey.FullName $songlist.FullName "ubuntu@${serverIp}:/home/ubuntu/akaine-intake/songlist"
if ($LASTEXITCODE -ne 0) { throw "Songlist upload failed." }
scp -i $sshKey.FullName $songMetadata.FullName "ubuntu@${serverIp}:/home/ubuntu/akaine-intake/song_metadata.json"
if ($LASTEXITCODE -ne 0) { throw "Song metadata upload failed." }
scp -i $sshKey.FullName $bundleManifest.FullName "ubuntu@${serverIp}:/home/ubuntu/akaine-intake/$($bundleManifest.Name)"
if ($LASTEXITCODE -ne 0) { throw "Bundle manifest upload failed." }

scp -i $sshKey.FullName $packlist.FullName "ubuntu@${serverIp}:/home/ubuntu/akaine-intake/packlist"
if ($LASTEXITCODE -ne 0) { throw "Packlist upload failed." }
scp -r -i $sshKey.FullName $songFiles.FullName "ubuntu@${serverIp}:/home/ubuntu/akaine-intake/"
if ($LASTEXITCODE -ne 0) { throw "Song file upload failed." }

"Bundle manifest name: $($bundleManifest.Name)"
"Packlist SHA256: $((Get-FileHash -Algorithm SHA256 $packlist.FullName).Hash.ToLowerInvariant())"
```

Quay lại **Linux SSH**, đưa file vào đúng vị trí dưới quyền sở hữu của `akaine` và kiểm tra cấu trúc JSON:

```bash
set -e
read -r -p 'Bundle manifest filename: ' manifest_name
case "$manifest_name" in
  *[!A-Za-z0-9._-]*|'') echo 'Invalid filename' >&2; false ;;
esac
test -f "/home/ubuntu/akaine-intake/$manifest_name"

sudo install -d -o akaine -g akaine /srv/akaine/repo/server/database/client_catalogs/7.3.1
sudo install -o akaine -g akaine -m 0644 /home/ubuntu/akaine-intake/packlist /srv/akaine/repo/server/database/client_catalogs/7.3.1/packlist
sudo install -d -o akaine -g akaine /srv/akaine/repo/server/database/songs
sudo cp -R /home/ubuntu/akaine-intake/songs/. /srv/akaine/repo/server/database/songs/
sudo chown -R akaine:akaine /srv/akaine/repo/server/database/songs
sudo install -o akaine -g akaine -m 0644 /home/ubuntu/akaine-intake/songlist /srv/akaine/repo/server/database/songs/songlist
sudo install -o akaine -g akaine -m 0644 /home/ubuntu/akaine-intake/song_metadata.json /srv/akaine/repo/server/database/song_metadata.json
sudo install -o akaine -g akaine -m 0644 "/home/ubuntu/akaine-intake/$manifest_name" "/srv/akaine/repo/server/database/bundle/$manifest_name"
sudo -u akaine /srv/akaine/repo/.venv/bin/python - "$manifest_name" <<'PY'
import json, sys
from pathlib import Path
root = Path('/srv/akaine/repo/server/database')
manifest = root / 'bundle' / sys.argv[1]
data = json.loads(manifest.read_text())
assert data['applicationVersionNumber'] == '7.3.1'
assert data['previousVersionNumber'] is None
assert data['totalPartitions'] > 0
json.loads((root / 'songs/songlist').read_text(encoding='utf-8-sig'))
json.loads((root / 'song_metadata.json').read_text())
assert json.loads((root / 'client_catalogs/7.3.1/packlist').read_text())['packs']
print('7.3.1 content files ready')
PY
```

Đảm bảo thấy dòng `7.3.1 content files ready` trước khi đi tiếp.

## 4. Cấu hình `config.py` và signed asset delivery

Copy file mẫu 7.3.1 với quyền `0600` rồi chỉnh sửa:

```bash
sudo -u akaine cp /srv/akaine/repo/server/config.7.3.1.example.py /srv/akaine/repo/server/config.py
sudo chmod 0600 /srv/akaine/repo/server/config.py
sudo -u akaine nano /srv/akaine/repo/server/config.py
```

Điền đủ các mục sau:
- thông tin admin và một `SECRET_KEY` ngẫu nhiên mới
- `USE_PROXY_FIX = True` (đã bật sẵn trong mẫu để rate limit đọc đúng IP client sau nginx)
- URL R2 cho bundle (`https://assets.example.com/bundle`) và URL prefix tải từng bài
- đúng `versionNumber` từ manifest vào `FRESH_INSTALL_APP_BUNDLE_OVERRIDES['7.3.1']` và `DYNAMIC_CLIENT_7_3_CATALOG_EPOCH` (sau này có thể chuyển sang `BUNDLE_REGISTRY_PATH = './database/bundle/bundle_registry.json'` để phát hành delta không cần restart ở [Chương 7](07-build-release-content-bundle.md))
- đúng mã SHA-256 của 4 file nội dung đã ghim:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
```

Nếu bạn dùng Worker phát file có chữ ký từ R2 ở [Chương 5](05-cloudflare-content.md) (khuyến nghị cho nhạc và fan chart AKFC), bật `ASSET_SIGNING_ENABLED = True` và `ASSET_SIGNED_PREFIX = '/protected/songs'` trong `config.py`, rồi ghi đúng chuỗi bí mật từ Chương 5 Bước 7 vào `/srv/akaine/repo/server/.asset-signing.env` (`arcaea-server.service` sẽ tự nạp file này):

```bash
sudo install -o akaine -g akaine -m 0600 /dev/null /srv/akaine/repo/server/.asset-signing.env
sudo -u akaine nano /srv/akaine/repo/server/.asset-signing.env
# Add:
# ASSET_SIGNING_SECRET=<same-secret-configured-on-your-worker>
```

Kiểm tra config và file nội dung trước khi khởi chạy `systemd`:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
```

Kết quả phải báo `7.3.1 content ready` kèm số pack và số file cục bộ. Thiếu file nào thì bổ sung vào `database/songs/<song-id>/` rồi chạy lại cho xanh.

## 5. Khởi động systemd service và kiểm tra localhost

```bash
set -e
sudo install -o root -g root -m 0644 /srv/akaine/repo/server/arcaea-server.service /etc/systemd/system/arcaea-server.service
sudo systemctl daemon-reload
sudo systemctl enable --now arcaea-server.service
sudo systemctl is-active arcaea-server.service
curl --fail --silent --show-error http://127.0.0.1:18080/
```

Phải thấy `active` và `Hello World!`. Nếu không, chạy `sudo journalctl -u arcaea-server.service -n 80 --no-pager` để xem lỗi thật trước khi cấu hình nginx.

## 6. Đặt nginx và HTTPS phía trước

Giữ bản ghi `api` trên Cloudflare ở **DNS only** cho tới khi Certbot cấp xong chứng chỉ. Nhập domain gốc không kèm `api.` hay `https://`:

```bash
set -e
read -r -p 'Registered domain: ' domain
case "$domain" in
  *[!A-Za-z0-9.-]*|'') echo 'Invalid domain' >&2; false ;;
esac

sudo install -o root -g root -m 0644 /srv/akaine/repo/server/nginx/akaine.conf.example /etc/nginx/sites-available/akaine
sudo sed -i "s/api.example.com/api.$domain/" /etc/nginx/sites-available/akaine
if [ ! -e /etc/nginx/sites-enabled/akaine ]; then
  sudo ln -s /etc/nginx/sites-available/akaine /etc/nginx/sites-enabled/akaine
fi
sudo nginx -t
sudo systemctl reload nginx
curl --fail --silent --show-error -H "Host: api.$domain" http://127.0.0.1/
```

Khi nginx đã trả `Hello World!`, chạy Certbot cấp chứng chỉ TLS:

```bash
set -e
sudo apt install -y snapd
sudo snap install --classic certbot
sudo /snap/bin/certbot --nginx -d "api.$domain"
sudo /snap/bin/certbot renew --dry-run
curl --fail --silent --show-error "https://api.$domain/"
```

Thấy `https://api.$domain/` trả `Hello World!` rồi mới vào Cloudflare chuyển `api` sang **Proxied** (đám mây cam) và bật **SSL/TLS → Overview → Full (strict)**. Nếu có tạo bản ghi `link`, giữ nguyên **DNS only**. Tham khảo thêm [tài liệu Full (strict) của Cloudflare](https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/full-strict/) và [hướng dẫn nginx của Certbot](https://certbot.eff.org/instructions?os=snap&ws=nginx) nếu gặp lỗi TLS.

## 7. Xác minh `/game/content_bundle` qua public HTTPS

Từ **Windows PowerShell**, kiểm tra cả hai kịch bản: client mới cài (`0.0.0`) và client đã có sẵn bundle đích:

```powershell
$apiHost = Read-Host "Game API hostname without https://"
$bundleUrl = "https://$apiHost/game/content_bundle"
$response = Invoke-WebRequest -Uri $bundleUrl -Headers @{
  AppVersion = '7.3.1'
  ContentBundle = '0.0.0'
  DeviceId = 'guide-server-check'
}
$body = $response.Content | ConvertFrom-Json

if ($response.StatusCode -ne 200 -or -not $body.success) {
  throw "The content-bundle API did not respond successfully."
}
if ($response.Headers['Cache-Control'] -notmatch 'no-store') {
  throw "The content-bundle decision is missing no-store."
}
if (@($body.value.orderedResults).Count -ne 1) {
  throw "A fresh 7.3.1 client did not receive one bundle."
}

$body.value.orderedResults | Select-Object contentBundleVersion, appVersion, bundleSize

$targetVersion = $body.value.orderedResults[0].contentBundleVersion
$currentResponse = Invoke-RestMethod -Uri $bundleUrl -Headers @{
  AppVersion = '7.3.1'
  ContentBundle = $targetVersion
  DeviceId = 'guide-server-check'
}
if (@($currentResponse.value.orderedResults).Count -ne 0) {
  throw "A client already on the target bundle received another update."
}
"Current-version bundle check passed: $targetVersion"
```

Request thứ hai đảm bảo client đã ở đúng version sẽ nhận `orderedResults` rỗng thay vì tải lặp mãi.

## Tạo tài khoản và kiểm quyền

Nếu chạy Discord bot, dùng `/create` ở [Chương 5b](05b-discord-bot.md). Nếu không chạy bot, tạo tài khoản test ngay trên SSH (tool hỏi mật khẩu ẩn, không truyền qua argv):

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python tools/create_user_cli.py TestPlayer
```

Tài khoản mới tự nhận toàn bộ pack, bài lẻ, nhân vật và unlock có trong catalogue của server. Đăng nhập trong game rồi bấm **Cloud Sync → Download**. Sau này mỗi lần thêm bài hoặc pack mới, xem trước các mục còn thiếu trên acc cũ bằng `--dry-run`:

```bash
sudo -u akaine /srv/akaine/repo/.venv/bin/python tools/create_user_cli.py --repair-existing all --dry-run
```

Kiểm tra `expected_content`, `inserted`, `raised_null_or_zero_to_one` và `full_characters_added`. Nhớ backup SQLite ([Chương 5c](05c-backup-recovery.md)) trước khi bỏ `--dry-run` để ghi thật (có thể thay `all` bằng một `user_id` cụ thể).

## Cập nhật PTT trên server đã có người chơi

Bỏ qua bước này nếu bạn vừa cài database trắng. Akaine 7.3.1 tính Potential theo chuẩn Best 50 (`ptt_v7`), nhân đôi 10 bài cao nhất (`(2 * sum(top10) + sum(next40)) / 60`). Xem trước rồi mới chạy kèm backup tự động:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.recompute_ptt database/arcaea_database.db
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.recompute_ptt database/arcaea_database.db --backup /srv/akaine/pre-b50.db
```

Nếu sau này chạy lại khi có điểm mới, nhớ đổi sang tên file backup mới.

## Kết nối client

Server đã qua hết các bước kiểm tra trên thì bạn có thể cài thêm Discord bot, thiết lập backup rồi sang Chương 6 build APK 7.3.1.

Tiếp theo: [Chạy Discord bot tùy chọn](05b-discord-bot.md), rồi [sao lưu server](05c-backup-recovery.md).
