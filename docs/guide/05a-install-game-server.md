# Install the 7.3.1 game server

English | [Tiếng Việt](vi/05a-install-game-server.md)

This chapter gets the Akaine 7.3.1 API running on Ubuntu 24.04 behind nginx and HTTPS. Finish [R2 and Cloudflare setup](05-cloudflare-content.md) first so your bundle files and signing secret are ready. A fresh install starts with an empty SQLite database; players connect using a 7.3.1 APK built for your hostname in Chapter 6.

## 1. Prepare the Linux server

SSH into Lightsail as `ubuntu` using the `.pem` key and static IP from Chapter 2, then create a dedicated non-login `akaine` service account:

```bash
set -e
sudo apt update
sudo apt install -y git nginx python3-venv nano

if ! id akaine >/dev/null 2>&1; then
  sudo useradd --system --user-group --home-dir /srv/akaine --shell /usr/sbin/nologin akaine
fi
sudo install -d -o akaine -g akaine -m 0750 /srv/akaine
```

Running the server under `akaine` keeps it isolated from your `ubuntu` SSH user. If `apt` errors out, fix that before cloning anything.

## 2. Clone the repo and install Python dependencies

Run against a fresh, empty `/srv/akaine/repo`:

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

This single venv powers both the game server and the optional Discord bot in Chapter 5b. Wait for `Server packages ready` and zero output from `compileall -q`.

## 3. Supply the verified content files

The public repo never ships playable songlists or bundle data. From your verified 7.3.1 content kit, locate these matching files:

```text
server songlist              -> database/songs/songlist
server song metadata         -> database/song_metadata.json
individual song files        -> database/songs/<song-id>/<file>
matching native packlist      -> database/client_catalogs/7.3.1/packlist
7.3.1 full-root manifest      -> database/bundle/<alias>.json
bundle parts                  -> R2 bundle/<alias>_0.cb ...
```

The manifest and its `.cb` parts must share the same version alias. R2 holds the `.cb` parts (Chapter 5); the game server reads the manifest JSON, catalogues, and metadata.

From a **Windows PowerShell** window, upload those files to a temporary intake folder on Lightsail:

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

Back in the **Linux SSH** terminal, move everything into place under `akaine` ownership and verify the JSON structure:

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

Wait for `7.3.1 content files ready` before continuing.

## 4. Configure `config.py` and signed asset delivery

Copy the 7.3.1 example config with `0600` permissions and edit it:

```bash
sudo -u akaine cp /srv/akaine/repo/server/config.7.3.1.example.py /srv/akaine/repo/server/config.py
sudo chmod 0600 /srv/akaine/repo/server/config.py
sudo -u akaine nano /srv/akaine/repo/server/config.py
```

Fill in:
- your admin credentials and a fresh random `SECRET_KEY`
- `USE_PROXY_FIX = True` (already enabled in the example so rate limits see real client IPs behind nginx)
- your R2 bundle URL (`https://assets.example.com/bundle`) and song download URL prefix
- your manifest's `versionNumber` in `FRESH_INSTALL_APP_BUNDLE_OVERRIDES['7.3.1']` and `DYNAMIC_CLIENT_7_3_CATALOG_EPOCH` (or later switch to `BUNDLE_REGISTRY_PATH = './database/bundle/bundle_registry.json'` for zero-restart delta updates in [Chapter 7](07-build-release-content-bundle.md))
- the exact SHA-256 of the four pinned content files:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
```

If you are using the Cloudflare protected-assets Worker from [Chapter 5](05-cloudflare-content.md) (recommended for serving songs and AKFC charts from R2), set `ASSET_SIGNING_ENABLED = True` and `ASSET_SIGNED_PREFIX = '/protected/songs'` in `config.py`, then put the exact same secret from Chapter 5 Step 7 into `/srv/akaine/repo/server/.asset-signing.env` (loaded automatically by `arcaea-server.service`):

```bash
sudo install -o akaine -g akaine -m 0600 /dev/null /srv/akaine/repo/server/.asset-signing.env
sudo -u akaine nano /srv/akaine/repo/server/.asset-signing.env
# Add:
# ASSET_SIGNING_SECRET=<same-secret-configured-on-your-worker>
```

Validate the config and local content before starting `systemd`:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
```

Expect `7.3.1 content ready` with pack and local file counts. Fix any missing files under `database/songs/<song-id>/` before starting the service.

## 5. Start the systemd service and verify localhost

```bash
set -e
sudo install -o root -g root -m 0644 /srv/akaine/repo/server/arcaea-server.service /etc/systemd/system/arcaea-server.service
sudo systemctl daemon-reload
sudo systemctl enable --now arcaea-server.service
sudo systemctl is-active arcaea-server.service
curl --fail --silent --show-error http://127.0.0.1:18080/
```

You should get `active` and `Hello World!`. If not, read `sudo journalctl -u arcaea-server.service -n 80 --no-pager` and fix the root cause before touching nginx.

## 6. Put nginx and HTTPS in front

Keep `api` in Cloudflare on **DNS only** until Certbot finishes. Enter your root domain without `api.` or `https://`:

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

Once nginx returns `Hello World!`, issue the TLS certificate with Certbot:

```bash
set -e
sudo apt install -y snapd
sudo snap install --classic certbot
sudo /snap/bin/certbot --nginx -d "api.$domain"
sudo /snap/bin/certbot renew --dry-run
curl --fail --silent --show-error "https://api.$domain/"
```

When `https://api.$domain/` returns `Hello World!`, go to Cloudflare, switch `api` to **Proxied** (orange cloud), and set **SSL/TLS → Overview** to **Full (strict)**. Keep `link` on **DNS only** if you configured it. See Cloudflare's [Full (strict) docs](https://developers.cloudflare.com/ssl/origin-configuration/ssl-modes/full-strict/) and Certbot's [nginx guide](https://certbot.eff.org/instructions?os=snap&ws=nginx) if TLS fails.

## 7. Verify `/game/content_bundle` over public HTTPS

From **Windows PowerShell**, check both a fresh client (`0.0.0`) and an already-updated client:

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

The second call confirms an up-to-date client gets an empty `orderedResults` array instead of looping downloads.

## Create an account and check access

If you run the Discord bot, use `/create` from [Chapter 5b](05b-discord-bot.md). Without the bot, provision a test account from SSH (the tool prompts privately for a password):

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python tools/create_user_cli.py TestPlayer
```

New accounts automatically receive the packs, singles, characters, and unlocks present in your catalogue. Sign in on the client and tap **Cloud Sync → Download**. After adding new songs or packs later, preview missing grants on existing accounts with `--dry-run`:

```bash
sudo -u akaine /srv/akaine/repo/.venv/bin/python tools/create_user_cli.py --repair-existing all --dry-run
```

Check `expected_content`, `inserted`, `raised_null_or_zero_to_one`, and `full_characters_added`. Back up SQLite ([Chapter 5c](05c-backup-recovery.md)) before dropping `--dry-run` to apply (you can swap `all` for a single `user_id`).

## Updating PTT on an existing server

Skip this on a brand-new database. Akaine 7.3.1 uses Best 50 Potential (`ptt_v7`), weighting the top 10 plays twice (`(2 * sum(top10) + sum(next40)) / 60`). Preview first, then apply with an automatic backup:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.recompute_ptt database/arcaea_database.db
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.recompute_ptt database/arcaea_database.db --backup /srv/akaine/pre-b50.db
```

Pick a fresh backup filename if you ever re-run it later.

## Connect a client

Once your server passes the checks above, you are ready for the optional bot, backups, and building your 7.3.1 APK in Chapter 6.

Next: [Run the optional Discord bot](05b-discord-bot.md), then [back up the server](05c-backup-recovery.md).
