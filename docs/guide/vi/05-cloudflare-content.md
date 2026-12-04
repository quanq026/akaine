# Lưu và phân phối bundle, bài hát và protected chart

[English](../05-cloudflare-content.md) | Tiếng Việt

Chương này tạo bucket R2 gắn sau `assets.your-domain`, upload bộ tài nguyên đã xác minh, dựng Worker chắn trước các chart bảo vệ và đặt Cache Rule để lượt tải lặp lại đi từ Cloudflare edge thay vì tốn lượt đọc R2.

Làm xong chương này:

- bundle và tài nguyên nhạc public tải từ `assets.your-domain`
- lượt tải lặp lại ăn thẳng Cloudflare cache (`HIT`)
- request HTTP trực tiếp vào `/private/*` bị chặn `403`
- `/protected/songs/*` chặn request không chữ ký và chỉ phát URL có chữ ký ngắn hạn từ game server của bạn

![Topology triển khai cloud runtime của chương 05](../../images/guides/05-cloud-runtime-topology.svg)

## Thời gian và chi phí

Dự trù 45–90 phút chưa tính thời gian upload. Cloudflare Workers, Cache Rules và Smart Tiered Cache đều nằm gọn trong gói Free ở quy mô nhỏ. Giữ **Argo Smart Routing** và **Cache Reserve** ở trạng thái tắt—đây là dịch vụ trả phí không cần dùng.

R2 Standard miễn phí mỗi tháng 10 GB lưu trữ, 1 triệu lượt ghi và 10 triệu lượt đọc (vượt mức chỉ 0,015 USD/GB-tháng, egress miễn phí). Sau này nhớ dọn bớt các bundle test cũ để không phình dung lượng.

## Cần chuẩn bị

- zone Cloudflare đã **Active** từ Chương 2
- bộ tài nguyên đã xác minh từ Chương 4
- tên bucket ngắn chỉ gồm chữ thường, số và dấu gạch nối

Tên ví dụ dùng trong các lệnh bên dưới:

```text
MY_DOMAIN=example.com
ASSET_HOST=assets.example.com
R2_BUCKET=akaine-assets-example
```

## Phân vùng truy cập

Giữ mở cùng một cửa sổ PowerShell trong lúc upload để các biến `$bucket` và `$endpoint` còn nguyên. Tuyệt đối không dán secret vào lịch sử shell—chỉ nhập secret vào `aws configure`, ô secret mã hóa của Worker hoặc file secret riêng.

| Đường dẫn | Hành vi mong đợi |
| --- | --- |
| `/bundle/` và `/songs/` | Public và cho phép cache |
| `/private/` | Luôn bị chặn (`403`) từ public HTTP |
| `/protected/songs/` | Route của Worker: chặn `403` nếu thiếu chữ ký, chỉ cho qua khi chữ ký HMAC từ server hợp lệ và khớp allowlist |

Nếu một request test vào đường dẫn private bất ngờ trả `200`, dừng ngay và kiểm tra lại Worker route.

## Bước 1: cài AWS CLI để upload lên R2

R2 hỗ trợ chuẩn S3 API nên dùng `aws s3 sync` để đồng bộ là gọn nhất:

```powershell
winget install --exact --id Amazon.AWSCLI
if ($LASTEXITCODE -ne 0) { throw "AWS CLI installation failed." }
```

Đóng mở lại PowerShell rồi kiểm tra:

```powershell
aws --version
if ($LASTEXITCODE -ne 0) { throw "AWS CLI is not available after reopening PowerShell." }
```

## Bước 2: tạo bucket R2

1. Trong Cloudflare, mở **R2 Object Storage**. (Nếu được yêu cầu kích hoạt billing cho R2, cứ thêm thẻ—hạn mức miễn phí hàng tháng vẫn tự động áp dụng.)
2. Bấm **Create bucket**, đặt tên duy nhất như `akaine-assets-example`, chọn storage class **Standard** rồi xác nhận.

Giữ `r2.dev` development URL ở trạng thái **tắt**. Dùng Custom Domain giúp tránh rate limit của `r2.dev` và chạy được Cache Rules chuẩn của Cloudflare.

## Bước 3: tạo API token upload tạm thời

1. Trong **R2 Object Storage**, bấm **Manage R2 API Tokens** → **Create API token**.
2. Đặt tên `akaine-initial-upload`, chọn quyền **Object Read & Write** và giới hạn chỉ trong bucket vừa tạo.
3. Lưu Access Key ID, Secret Access Key và S3 endpoint vào password manager (secret chỉ hiện đúng một lần).

Tạo riêng một profile AWS CLI để không đụng chạm các profile AWS khác:

```powershell
aws configure --profile akaine-r2
```

Nhập Access Key ID và Secret Access Key của R2, default region gõ `auto`, output format gõ `json`. Bước 16 sẽ thu hồi token này và xóa `[akaine-r2]`.

## Bước 4: kiểm tra cấu trúc thư mục `r2/`

Thư mục `r2/` trong bộ tài nguyên đã xác minh cần có cấu trúc:

```text
r2/
  bundle/                  public, versioned bundle files
  songs/                   public song resources
  private/
    asset-manifest.json    song-to-file allowlist
    songs/                 protected chart/audio files
```

`private/asset-manifest.json` liệt kê từng `song_id` kèm đúng danh sách tên file Worker được phép phát. Luôn giữ manifest này đồng bộ với `private/songs/`—file không khai báo trong manifest sẽ không thể tải được.

## Bước 5: upload bộ tài nguyên lên R2

Copy S3 endpoint từ trang tạo token Cloudflare (`https://ACCOUNT_ID.r2.cloudflarestorage.com`):

```text
https://ACCOUNT_ID.r2.cloudflarestorage.com
```

Chạy sync thư mục `r2/` lên bucket (không dùng `--delete` nên sẽ không xóa nhầm object đang có trên R2):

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

Kiểm tra thư mục gốc bucket đã có đủ `bundle/`, `songs/` và `private/`:

```powershell
aws s3 ls "s3://$bucket" `
  --endpoint-url $endpoint `
  --profile akaine-r2
if ($LASTEXITCODE -ne 0) { throw "R2 listing failed after upload." }
```

## Bước 6: gắn R2 Custom Domain

1. Mở bucket → **Settings** → **Public access** → **Custom Domains** → **Connect Domain**.
2. Nhập `assets.your-domain`, xác nhận và đợi trạng thái chuyển sang **Active**.
3. Kiểm tra lại `r2.dev` vẫn đang tắt.

Cloudflare tự tạo bản ghi DNS tương ứng—không tự tạo CNAME thủ công trỏ sang `r2.dev`.

## Bước 7: tạo signing secret dùng chung

Worker và game server phải dùng đúng một chuỗi bí mật 32 byte dạng Base64. Chọn đường dẫn lưu file nằm ngoài Git repo (chạy lại block này sẽ kiểm tra và tái sử dụng chính file đó):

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

Sao lưu thêm một bản vào password manager. Chương 5a sẽ nạp đúng chuỗi này vào biến môi trường của game server.

## Bước 8: deploy Worker `akaine-protected-assets`

1. Trong Cloudflare, vào **Workers & Pages** → **Create** → **Worker**.
2. Đặt tên `akaine-protected-assets`, bấm deploy mẫu mặc định rồi chọn **Edit code**.
3. Copy mã nguồn Worker trong repo vào clipboard:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
Get-Content `
  -LiteralPath (Join-Path $repoRoot "cloudflare\protected-assets\worker.mjs") `
  -Raw | Set-Clipboard

if (-not (Get-Clipboard -Raw)) {
  throw "Worker source was not copied to the clipboard."
}
```

4. Dán đè toàn bộ code mẫu bằng nội dung clipboard rồi bấm **Deploy**.

## Bước 9: cấu hình Binding và Secret cho Worker

Mở Worker → **Settings** → **Bindings** và thêm:

| Loại binding | Tên biến | Giá trị |
| --- | --- | --- |
| R2 bucket | `AKAINE_ASSETS` | bucket tạo ở Bước 2 |
| Text variable | `ASSET_MANIFEST_KEY` | `private/asset-manifest.json` |

Tiếp theo vào **Variables and Secrets**, thêm encrypted secret tên `ASSET_SIGNING_SECRET` với đúng chuỗi Base64 ở Bước 7, rồi lưu và deploy.

## Bước 10: gắn route bảo vệ cho Worker

Mở Worker → **Settings** → **Domains & Routes** → **Add** → **Route** và thêm cả hai route trên domain của bạn:

```text
assets.your-domain/private/*
assets.your-domain/protected/songs/*
```

`/private/*` luôn trả `403`. `/protected/songs/*` kiểm tra chữ ký HMAC, đối chiếu `private/asset-manifest.json` rồi mới đọc object từ R2. File protected hoàn chỉnh dưới 32 MB được Worker cache nội bộ 24 giờ (chữ ký vẫn luôn kiểm tra trước mỗi lần đọc cache), còn Range request và file lớn hơn đọc thẳng từ R2. Allowlist tự nạp lại sau tối đa 60 giây, nên khi thêm fan chart vào `private/asset-manifest.json` bạn không cần redeploy Worker.

## Bước 11: kiểm tra ranh giới bảo vệ

```powershell
$assetHost = Read-Host "Asset hostname without https://"
$privateStatus = curl.exe -sS -o NUL -w "%{http_code}" "https://$assetHost/private/songs/test/2.aff"
$protectedStatus = curl.exe -sS -o NUL -w "%{http_code}" "https://$assetHost/protected/songs/test/2.aff"

if ($privateStatus -ne "403" -or $protectedStatus -ne "403") {
  throw "Private boundary failed: private=$privateStatus protected=$protectedStatus"
}

"Private boundary passed: private=$privateStatus protected=$protectedStatus"
```

Cả hai request phải trả `403`. Nếu cái nào trả `200`, kiểm tra lại Worker route ngay trước khi đi tiếp.

## Bước 12: tạo Cache Rule cho bundle bất biến

Mở domain → **Rules** → **Cache Rules** → **Create rule**, đặt tên `Akaine immutable bundles`, chọn **Edit expression** và dán (nhớ thay đúng asset host của bạn):

```text
(http.host eq "assets.example.com" and starts_with(http.request.uri.path, "/bundle/"))
```

Thiết lập:
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Ignore cache-control header and use this TTL** → `1 year`
- Browser TTL: **Override origin** → `1 year`

Vì bundle được cache tới 1 năm, mỗi khi đổi nội dung bắt buộc phải phát hành dưới tên file có version mới—tuyệt đối không ghi đè file bundle cũ.

## Bước 13: tạo Cache Rule cho nhạc public

Tạo rule thứ hai tên `Akaine public songs`:

```text
(http.host eq "assets.example.com" and starts_with(http.request.uri.path, "/songs/"))
```

Thiết lập:
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Ignore cache-control header and use this TTL** → `1 month`
- Browser TTL: **Override origin** → `1 day`

Cả hai rule này đều không khớp `/private/` hay `/protected/`.

## Bước 14: bật Smart Tiered Cache

Mở **Caching** → **Tiered Cache** và bật **Smart Tiered Topology** để PoP tầng trên của Cloudflare gom request thay vì mỗi edge tự gọi về R2. Giữ **Cache Reserve** và **Argo Smart Routing** ở trạng thái tắt.

## Bước 15: kiểm tra hỗ trợ Range và cache HIT

Lấy tên file bundle manifest trong `README.txt` của bộ tài nguyên rồi gửi cùng một Range request hai lần:

```powershell
$url = "https://assets.example.com/bundle/MANIFEST-FILENAME.json"

curl.exe -sS -D headers-1.txt -o NUL --range 0-31 $url
curl.exe -sS -D headers-2.txt -o NUL --range 0-31 $url

Select-String -Path headers-1.txt,headers-2.txt -Pattern `
  "HTTP/","CF-Cache-Status","Content-Range","Cache-Control"
```

Kết quả phải có `206 Partial Content`, header `Content-Range` và lên `CF-Cache-Status: HIT` ở lần gọi thứ hai (hoặc thứ ba).

## Không bao giờ cache `api.your-domain`

Các response login, score và `/game/content_bundle` là dữ liệu động nên tuyệt đối không đặt rule "Cache Everything" lên API host. Server đã gắn sẵn `Cache-Control: private, no-store` cho các quyết định content bundle.

## Khi cập nhật bản phát hành về sau

- Luôn upload bundle mới dưới tên file version mới (`7.3.1.<N>.json` + `..._0.cb`), không ghi đè file cũ.
- Nếu buộc phải thay một file nhạc public ở cùng URL, chỉ xóa cache đúng URL đó qua **Caching** → **Configuration** → **Purge Cache** → **Custom Purge**.
- Luôn upload `private/asset-manifest.json` mới cùng lúc với object private mới.

## Bước 16: thu hồi token upload tạm thời

1. Vào **R2 Object Storage** → **Manage R2 API Tokens**, thu hồi `akaine-initial-upload`.
2. Mở `%USERPROFILE%\.aws\credentials` và chỉ xóa đoạn `[akaine-r2]` (giữ nguyên các profile AWS khác nếu có).

Mỗi khi cần publish đợt mới, tạo token ngắn hạn mới giới hạn đúng bucket này.

## Checklist trước khi qua chương sau

- Bucket R2 có đủ `bundle/`, `songs/` và `private/`.
- `assets.your-domain` là R2 Custom Domain ở trạng thái **Active** và `r2.dev` đã tắt.
- Request vào `/private/*` và `/protected/songs/*` không chữ ký đều trả `403`.
- Worker đã có đủ `AKAINE_ASSETS`, `ASSET_MANIFEST_KEY` và secret mã hóa `ASSET_SIGNING_SECRET`.
- Request Range tới bundle trả `206` và đạt `CF-Cache-Status: HIT`.
- Smart Tiered Cache đã bật; Cache Reserve và Argo đang tắt.
- Token upload tạm và profile `[akaine-r2]` cục bộ đã được dọn sạch.

Tiếp theo: [Cài game server 7.3.1](05a-install-game-server.md).
