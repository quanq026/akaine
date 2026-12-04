# Back up and restore the game server

English | [Tiếng Việt](vi/05c-backup-recovery.md)

Set this up as soon as the server is live. A clean snapshot protects player SQLite data and private configs before any upgrade, content push, or schema change. Commands assume the `/srv/akaine/repo/server` layout from Chapter 5a.

## What goes into a backup

Each tarball includes `database/`, private `config.py`, `.asset-signing.env`, and `.lygus.env` (if present). It skips Git source, APKs, and R2 objects—record the Git commit and active bundle version alongside the archive, and keep your verified R2/content kit backed up separately. Watch disk usage in `/srv/akaine/backups` since every archive holds a full copy of `database/`.

## Create a consistent snapshot

Stop both services briefly before archiving so SQLite never gets copied mid-write:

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

Confirm the final curl returns `Hello World!` and note the archive path, SHA-256, and Git commit. If `tar` ever fails, leave the services stopped until you check database integrity—never trust a partial archive.

Stage a private copy readable by `ubuntu` so you can pull it off Lightsail:

```bash
sudo install -d -o ubuntu -g ubuntu -m 0700 /home/ubuntu/akaine-intake
sudo install -o ubuntu -g ubuntu -m 0600 "$backup" "/home/ubuntu/akaine-intake/$(basename "$backup")"
```

Pull it down to your Windows private folder and compare SHA-256 against the Linux output:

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

Keep the tarball on encrypted/private storage—it contains player databases and server secrets.

## Restore from a verified archive

Restoring overwrites your current database and private configs, so keep a copy of the current state first and inspect every tar entry before extracting:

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

Only proceed after `Backup entries verified`. Then stop services, extract, fix ownership/permissions, run SQLite `PRAGMA quick_check`, and bring the server back up:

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

Every `.db` file must report `ok` and localhost must answer `Hello World!`. If R2 objects were also lost, re-upload them from your verified content kit and rerun the Chapter 5 checks.

Next: [Build the Android client](06-build-android-client.md).
