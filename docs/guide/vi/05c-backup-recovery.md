# Sao lưu và khôi phục game server

[English](../05c-backup-recovery.md) | Tiếng Việt

Nên làm bước này ngay sau khi server chạy ổn. Một bản backup sạch giúp bảo vệ database người chơi và file config riêng trước mọi đợt nâng cấp, đẩy content hay đổi schema. Các lệnh bên dưới dùng đúng cấu trúc `/srv/akaine/repo/server` từ Chương 5a.

## Bản backup chứa những gì

File nén bao gồm thư mục `database/`, `config.py`, `.asset-signing.env` và `.lygus.env` (nếu có). Nó không chứa source Git, APK hay object trên R2—hãy ghi chú lại Git commit và version bundle đang chạy kèm file backup, đồng thời giữ riêng bản sao bộ tài nguyên R2. Theo dõi dung lượng `/srv/akaine/backups` vì mỗi file chứa trọn bộ `database/`.

## Tạo bản sao lưu nhất quán

Dừng ngắn cả hai service trước khi nén để SQLite không bao giờ bị copy giữa chừng lúc đang ghi:

```bash
set -e
sudo systemctl stop lygus-bot.service 2>/dev/null || true
sudo systemctl stop arcaea-server.service

stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup="/srv/akaine/backups/server-$stamp.tar.gz"
sudo install -d -o root -g root -m 0700 /srv/akaine/backups
cd /srv/akaine/repo/server
files='database config.py .asset-signing.env'
if [ -f .lygus.env ]; then files="$files .lygus.env"; fi
sudo tar -czf "$backup" $files
sudo chmod 0600 "$backup"
sudo tar -tzf "$backup" >/dev/null
sudo sha256sum "$backup"
git -C /srv/akaine/repo rev-parse HEAD

sudo systemctl start arcaea-server.service
if [ -f .lygus.env ]; then sudo systemctl start lygus-bot.service; fi
curl --fail --silent --show-error http://127.0.0.1:18080/
printf 'Backup: %s\n' "$backup"
```

Kiểm tra `curl` cuối trả `Hello World!` rồi lưu lại đường dẫn file, SHA-256 và Git commit. Nếu `tar` báo lỗi, cứ để service dừng cho tới khi kiểm tra xong độ nguyên vẹn của DB—đừng coi file nén dở dang là backup hợp lệ.

Tạo bản copy tạm chỉ cho `ubuntu` đọc để kéo về máy cá nhân:

```bash
sudo install -d -o ubuntu -g ubuntu -m 0700 /home/ubuntu/akaine-intake
sudo install -o ubuntu -g ubuntu -m 0600 "$backup" "/home/ubuntu/akaine-intake/$(basename "$backup")"
```

Kéo về thư mục private trên Windows rồi đối chiếu SHA-256 với kết quả trên Linux:

```powershell
$sshKey = Get-Item (Read-Host "Full path to the Lightsail SSH private key")
$serverIp = Read-Host "Lightsail static IPv4 address"
$privateRoot = [Environment]::GetEnvironmentVariable("AKAINE_PRIVATE_ROOT", "User")
$backupName = Read-Host "Backup filename printed by the server"
$localBackup = Join-Path $privateRoot $backupName

scp -i $sshKey.FullName "ubuntu@${serverIp}:/home/ubuntu/akaine-intake/$backupName" $localBackup
if ($LASTEXITCODE -ne 0) { throw "Off-server backup transfer failed." }
Get-FileHash -Algorithm SHA256 $localBackup
```

Cất file backup trên ổ đĩa riêng hoặc kho lưu trữ đã mã hóa—trong đó có cả dữ liệu người chơi lẫn secret của server.

## Khôi phục từ bản backup đã xác minh

Thao tác restore sẽ ghi đè database và file config hiện tại, vì vậy hãy sao lưu trạng thái hiện hành trước và kiểm tra từng entry bên trong file tar trước khi giải nén:

```bash
read -r -p 'Full path to the verified backup archive: ' backup
test -f "$backup"
sudo /srv/akaine/repo/.venv/bin/python - "$backup" <<'PY'
import sys, tarfile
from pathlib import PurePosixPath

with tarfile.open(sys.argv[1], 'r:gz') as archive:
    required_files = {'config.py', '.asset-signing.env'}
    seen_files = set()
    database_directory = False
    for entry in archive:
        path = PurePosixPath(entry.name)
        normalized = path.as_posix()
        if (entry.name.startswith('/') or '..' in path.parts or
                not path.parts or not (entry.isfile() or entry.isdir())):
            raise SystemExit(f'Unexpected archive entry: {entry.name}')
        if path.parts[0] == 'database':
            if normalized == 'database':
                if not entry.isdir():
                    raise SystemExit('The database archive entry is not a directory')
                database_directory = True
        elif normalized in required_files | {'.lygus.env'}:
            if not entry.isfile():
                raise SystemExit(f'Expected a regular file: {entry.name}')
            seen_files.add(normalized)
        else:
            raise SystemExit(f'Unexpected archive entry: {entry.name}')
    if not database_directory or not required_files <= seen_files:
        raise SystemExit('Backup is missing a required entry')
print('Backup entries verified')
PY
```

Chỉ đi tiếp khi thấy `Backup entries verified`. Sau đó dừng service, giải nén, đặt lại owner/permission, chạy `PRAGMA quick_check` trên SQLite rồi khởi động lại:

```bash
set -e
sudo systemctl stop lygus-bot.service 2>/dev/null || true
sudo systemctl stop arcaea-server.service
sudo tar --no-same-owner --no-same-permissions -C /srv/akaine/repo/server -xzf "$backup"
sudo chown -R akaine:akaine /srv/akaine/repo/server/database
sudo chown akaine:akaine /srv/akaine/repo/server/config.py /srv/akaine/repo/server/.asset-signing.env
sudo chmod 0600 /srv/akaine/repo/server/config.py /srv/akaine/repo/server/.asset-signing.env
if [ -f /srv/akaine/repo/server/.lygus.env ]; then
  sudo chown akaine:akaine /srv/akaine/repo/server/.lygus.env
  sudo chmod 0600 /srv/akaine/repo/server/.lygus.env
fi

sudo -u akaine /srv/akaine/repo/.venv/bin/python - <<'PY'
import sqlite3
from pathlib import Path
root = Path('/srv/akaine/repo/server/database')
for path in sorted(root.glob('*.db')):
    with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as db:
        assert db.execute('PRAGMA quick_check').fetchone()[0] == 'ok', path
    print(path.name, 'ok')
PY

sudo systemctl start arcaea-server.service
if [ -f /srv/akaine/repo/server/.lygus.env ]; then sudo systemctl start lygus-bot.service; fi
curl --fail --silent --show-error http://127.0.0.1:18080/
```

Tất cả file `.db` phải báo `ok` và localhost trả `Hello World!`. Nếu mất cả object trên R2, upload lại từ bộ tài nguyên đã xác minh và chạy lại các bước kiểm tra CDN ở Chương 5.

Tiếp theo: [Build client Android](06-build-android-client.md).
