# Store and deliver bundles, songs and protected charts

English | [Tiếng Việt](vi/05-cloudflare-content.md)

Here we create the R2 bucket behind `assets.your-domain`, upload your verified content kit, put the protected-assets Worker in front of private charts, and configure Cloudflare cache rules so repeated downloads hit Cloudflare's edge instead of burning R2 reads.

When this chapter is done:

- public bundles and song files load from `assets.your-domain`
- repeated downloads serve straight from Cloudflare cache
- direct HTTP requests to `/private/*` return `403`
- `/protected/songs/*` rejects unsigned requests and only serves short-lived URLs signed by your game server

![Chapter 05 cloud runtime deployment topology](../images/guides/05-cloud-runtime-topology.svg)

## Time and cost

Plan 45–90 minutes plus upload time. Cloudflare Workers, Cache Rules, and Smart Tiered Cache all fit on the Free plan at small scale. Keep **Argo Smart Routing** and **Cache Reserve** off—they are paid add-ons you do not need.

R2 Standard gives you 10 GB-month of storage, 1M writes, and 10M reads free every month (extra storage is USD 0.015/GB-month, egress is free). Prune obsolete test bundles later so old copies do not bloat storage.

## What you need

- your active Cloudflare zone from Chapter 2
- the verified content kit from Chapter 4
- a short lowercase bucket name (letters, digits, hyphens)

Example names used below:

```text
MY_DOMAIN=example.com
ASSET_HOST=assets.example.com
R2_BUCKET=akaine-assets-example
```

## Access boundaries at a glance

Keep one PowerShell window open during uploads so `$bucket` and `$endpoint` stay set. Never paste secrets into shell history—only enter them into `aws configure`, Cloudflare's encrypted Worker secret box, or your private secret file.

| Path | Expected behavior |
| --- | --- |
| `/bundle/` and `/songs/` | Public and cacheable |
| `/private/` | Always blocked (`403`) from public HTTP |
| `/protected/songs/` | Worker route: `403` unsigned, allowed only with a valid server HMAC signature + allowlist match |

Stop immediately if a private-path probe ever returns `200`.

## Step 1: install AWS CLI (for R2 S3 uploads)

R2 speaks the S3 API, so `aws s3 sync` is the cleanest way to upload:

```powershell
winget install --exact --id Amazon.AWSCLI
if ($LASTEXITCODE -ne 0) { throw "AWS CLI installation failed." }
```

Close and reopen PowerShell, then check:

```powershell
aws --version
if ($LASTEXITCODE -ne 0) { throw "AWS CLI is not available after reopening PowerShell." }
```

## Step 2: create the R2 bucket

1. In Cloudflare, open **R2 Object Storage**. (If prompted to enable R2 billing, add a card—the free monthly allowance still applies.)
2. Click **Create bucket**, enter a unique name like `akaine-assets-example`, pick **Standard**, and confirm.

Leave the `r2.dev` development URL **disabled**. Using a Custom Domain avoids `r2.dev` rate limits and enables normal Cloudflare Cache Rules.

## Step 3: create a temporary upload token

1. In **R2 Object Storage**, click **Manage R2 API Tokens** → **Create API token**.
2. Name it `akaine-initial-upload`, choose **Object Read & Write**, and scope it strictly to your new bucket.
3. Save the Access Key ID, Secret Access Key, and S3 endpoint in your password manager (the secret only displays once).

Configure a dedicated AWS CLI profile so it never touches any normal AWS profile:

```powershell
aws configure --profile akaine-r2
```

Enter the R2 Access Key ID and Secret Access Key, set default region to `auto`, and output format to `json`. We revoke this token and remove `[akaine-r2]` in Step 16.

## Step 4: check the `r2/` folder layout

Your verified kit's `r2/` folder should follow this shape:

```text
r2/
  bundle/                  public, versioned bundle files
  songs/                   public song resources
  private/
    asset-manifest.json    song-to-file allowlist
    songs/                 protected chart/audio files
```

`private/asset-manifest.json` maps each song ID to the exact filenames the Worker is allowed to serve. Keep it strictly in sync with `private/songs/`—anything missing from the manifest stays unreachable.

## Step 5: upload the content kit to R2

Copy the S3 endpoint from Cloudflare's token page (`https://ACCOUNT_ID.r2.cloudflarestorage.com`):

```text
https://ACCOUNT_ID.r2.cloudflarestorage.com
```

Sync `r2/` into the bucket (no `--delete`, so existing objects are never wiped):

```powershell
$kitRoot = [Environment]::GetEnvironmentVariable("AKAINE_KIT_ROOT", "User")
$kit = Join-Path $kitRoot "r2"
$bucket = Read-Host "R2 bucket name"
$endpoint = Read-Host "R2 S3 endpoint beginning with https://"

Get-Item (Join-Path $kit "bundle"), (Join-Path $kit "songs"), (Join-Path $kit "private")
if ($endpoint -notmatch '^https://[0-9a-f]+\.r2\.cloudflarestorage\.com/?$') {
  throw "The value is not an R2 S3 endpoint. Copy it from the token page."
}

aws s3 sync $kit "s3://$bucket" `
  --endpoint-url $endpoint `
  --profile akaine-r2
if ($LASTEXITCODE -ne 0) { throw "R2 upload failed." }
```

List the bucket root to confirm `bundle/`, `songs/`, and `private/` landed cleanly:

```powershell
aws s3 ls "s3://$bucket" `
  --endpoint-url $endpoint `
  --profile akaine-r2
if ($LASTEXITCODE -ne 0) { throw "R2 listing failed after upload." }
```

## Step 6: attach the R2 Custom Domain

1. Open your bucket → **Settings** → **Public access** → **Custom Domains** → **Connect Domain**.
2. Enter `assets.your-domain`, confirm, and wait until status turns **Active**.
3. Double-check `r2.dev` is still disabled.

Cloudflare wires the DNS record automatically—do not create a manual CNAME to `r2.dev`.

## Step 7: generate the shared signing secret

The Worker and the game server must share one identical 32-byte Base64 secret. Pick a private file outside your Git repo (re-running this block validates and reuses the same file):

```powershell
$secretFile = Read-Host "Full path for the signing-secret file"
$secretFile = [IO.Path]::GetFullPath($secretFile)
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$repoPrefix = [IO.Path]::GetFullPath($repoRoot).TrimEnd('\') + '\'
if ($secretFile.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
  throw "Store the signing secret outside the Git repository."
}
$secretFolder = Split-Path -Parent $secretFile
New-Item -ItemType Directory -Force $secretFolder | Out-Null
if (Test-Path -LiteralPath $secretFile) {
  $assetSecret = Get-Content -LiteralPath $secretFile -Raw
  try { $secretBytes = [Convert]::FromBase64String($assetSecret) }
  catch { throw "The existing signing-secret file is not valid Base64." }
  if ($secretBytes.Length -ne 32) { throw "The existing signing secret is not 32 bytes." }
} else {
  $bytes = New-Object byte[] 32
  $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
  $rng.GetBytes($bytes)
  $rng.Dispose()
  $assetSecret = [Convert]::ToBase64String($bytes)
  Set-Content -LiteralPath $secretFile -Value $assetSecret -NoNewline
}

Get-Item $secretFile | Select-Object FullName, Length
```

Back up a copy in your password manager. You will load this exact same secret into the game server in Chapter 5a.

## Step 8: deploy the protected-assets Worker

1. In Cloudflare, go to **Workers & Pages** → **Create** → **Worker**.
2. Name it `akaine-protected-assets`, deploy the starter template, then click **Edit code**.
3. Copy the repo's Worker source to your clipboard:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
Get-Content `
  -LiteralPath (Join-Path $repoRoot "cloudflare\protected-assets\worker.mjs") `
  -Raw | Set-Clipboard

if (-not (Get-Clipboard -Raw)) {
  throw "Worker source was not copied to the clipboard."
}
```

4. Paste it over the starter code and click **Deploy**.

## Step 9: add Worker bindings and secret

Open the Worker → **Settings** → **Bindings** and add:

| Binding type | Variable name | Value |
| --- | --- | --- |
| R2 bucket | `AKAINE_ASSETS` | your bucket from Step 2 |
| Text variable | `ASSET_MANIFEST_KEY` | `private/asset-manifest.json` |

Then under **Variables and Secrets**, add an encrypted secret named `ASSET_SIGNING_SECRET` containing the exact Base64 string from Step 7, and save/deploy.

## Step 10: bind the protected Worker routes

Open the Worker → **Settings** → **Domains & Routes** → **Add** → **Route** and attach both patterns on your zone:

```text
assets.your-domain/private/*
assets.your-domain/protected/songs/*
```

`/private/*` always returns `403`. `/protected/songs/*` checks the HMAC signature, checks `private/asset-manifest.json`, and reads the object from R2. Complete protected files up to 32 MB can cache internally for 24 hours (signature is still verified before every cache lookup), while range requests and larger files stream straight from R2. The allowlist refreshes automatically every 60 seconds, so adding a fan chart to `private/asset-manifest.json` does not need a Worker redeploy.

## Step 11: test the private boundary

```powershell
$assetHost = Read-Host "Asset hostname without https://"
$privateStatus = curl.exe -sS -o NUL -w "%{http_code}" "https://$assetHost/private/songs/test/2.aff"
$protectedStatus = curl.exe -sS -o NUL -w "%{http_code}" "https://$assetHost/protected/songs/test/2.aff"

if ($privateStatus -ne "403" -or $protectedStatus -ne "403") {
  throw "Private boundary failed: private=$privateStatus protected=$protectedStatus"
}

"Private boundary passed: private=$privateStatus protected=$protectedStatus"
```

Both probes must return `403`. If either returns `200`, fix the Worker routes before moving on.

## Step 12: add the immutable bundle Cache Rule

Open your domain → **Rules** → **Cache Rules** → **Create rule**, name it `Akaine immutable bundles`, click **Edit expression**, and paste (swapping in your real asset host):

```text
(http.host eq "assets.example.com" and starts_with(http.request.uri.path, "/bundle/"))
```

Settings:
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Ignore cache-control header and use this TTL** → `1 year`
- Browser TTL: **Override origin** → `1 year`

Because bundles cache for a full year, always publish changed bundles under a new versioned filename—never overwrite an existing bundle filename in place.

## Step 13: add the public song Cache Rule

Create a second rule named `Akaine public songs`:

```text
(http.host eq "assets.example.com" and starts_with(http.request.uri.path, "/songs/"))
```

Settings:
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Ignore cache-control header and use this TTL** → `1 month`
- Browser TTL: **Override origin** → `1 day`

Neither Cache Rule touches `/private/` or `/protected/`.

## Step 14: enable Smart Tiered Cache

Open **Caching** → **Tiered Cache** and enable **Smart Tiered Topology** so upper-tier Cloudflare PoPs shield R2 from redundant fetches. Keep **Cache Reserve** and **Argo Smart Routing** disabled.

## Step 15: verify Range support and cache HIT

Grab the bundle manifest filename from your kit's `README.txt` and request the same byte range twice:

```powershell
$url = "https://assets.example.com/bundle/MANIFEST-FILENAME.json"

curl.exe -sS -D headers-1.txt -o NUL --range 0-31 $url
curl.exe -sS -D headers-2.txt -o NUL --range 0-31 $url

Select-String -Path headers-1.txt,headers-2.txt -Pattern `
  "HTTP/","CF-Cache-Status","Content-Range","Cache-Control"
```

Expect `206 Partial Content`, a `Content-Range` header, and `CF-Cache-Status: HIT` by the second (or third) request.

## Never cache `api.your-domain`

Login, score, and `/game/content_bundle` responses are dynamic and must never sit behind a "Cache Everything" rule. The server already sends `Cache-Control: private, no-store` on content-bundle decisions.

## Publishing updates later

- Always upload new bundles under a new versioned filename (`7.3.1.<N>.json` + `..._0.cb`), never overwriting an existing one.
- If you ever have to replace a public song file at the same URL, purge only that exact URL via **Caching** → **Configuration** → **Purge Cache** → **Custom Purge**.
- Upload updated `private/asset-manifest.json` alongside any new private objects.

## Step 16: revoke the temporary upload token

1. In **R2 Object Storage** → **Manage R2 API Tokens**, revoke `akaine-initial-upload`.
2. Open `%USERPROFILE%\.aws\credentials` and delete only the `[akaine-r2]` block (keep any unrelated AWS profiles untouched).

Spin up a fresh short-lived bucket-scoped token whenever you publish future releases.

## Check your work

- Bucket contains `bundle/`, `songs/`, and `private/`.
- `assets.your-domain` is an **Active** R2 Custom Domain and `r2.dev` is disabled.
- Both `/private/*` and unsigned `/protected/songs/*` return `403`.
- Worker has `AKAINE_ASSETS`, `ASSET_MANIFEST_KEY`, and encrypted `ASSET_SIGNING_SECRET`.
- Bundle range probe returns `206` and hits Cloudflare cache (`HIT`).
- Smart Tiered Cache is on; Cache Reserve and Argo are off.
- Temporary R2 token and local `[akaine-r2]` profile are removed.

Next: [Install the 7.3.1 game server](05a-install-game-server.md).
