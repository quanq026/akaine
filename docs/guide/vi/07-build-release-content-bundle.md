# Chương 7: Build và phát hành content bundle 7.3.1

[English](../07-build-release-content-bundle.md) | Tiếng Việt

![Các làn phát hành content bundle](../../images/guides/07-content-bundle-release-lanes.svg)

Mọi thay đổi catalogue trong game (`songs/songlist`, `songs/packlist`, ảnh bìa pack hay tài nguyên màn chọn bài) đều phát tới người chơi dưới dạng **content bundle Arcaea `7.3.1`** bất biến. Akaine đi kèm sẵn hai cách build và phát hành:

| Quy trình | Công cụ | Hợp với tình huống nào | Dung lượng người chơi phải tải | Cách áp dụng lên server |
| --- | --- | --- | --- | --- |
| **Cách A: Full root độc lập** | [`scripts/build_content_bundle.py`](../../../scripts/build_content_bundle.py) | Dựng server lần đầu hoặc ít cập nhật | Tải lại trọn bộ bundle (toàn bộ part) | Cập nhật `config.py` + restart |
| **Cách B: Bundle Matrix (khuyến nghị khi vận hành live)** | [`server/tools/bundle_manager.py`](../../../server/tools/bundle_manager.py) | Ra bài/fan chart thường xuyên, test alpha, rollback nhanh | Chỉ tải 1 gói delta nhỏ (`delta_from_*.cb`), tái sử dụng nguyên các part `.cb` đầu không đổi | Hot-reload `bundle_registry.json` nguyên tử (không cần restart) |

Cả hai công cụ dùng chung đúng một định dạng catalogue HMAC key 64 byte (`catalogue.key` từ [Chương 6](06-build-android-client.md)), và `bundle_manager.py import-existing` nạp thẳng bất kỳ bản full root nào do `build_content_bundle.py` tạo mà không cần build lại.

## Nguyên tắc phát hành bắt buộc

1. **Chỉ dùng đúng wire version 4 cụm (`7.3.1.<N>`):** tuyệt đối không tạo version 5 cụm kiểu `7.3.1.2.1` hay số 0 đầu kiểu `7.3.1.02`. Luôn tăng dần số nguyên thứ 4 (`7.3.1.1` -> `7.3.1.2` -> `7.3.1.20` -> `7.3.1.21`). `bundle_manager.py` tự cấp khe theo hệ 10 (`v2` -> `7.3.1.20`, `v2.1` -> `7.3.1.21`).
2. **Không bao giờ ghi đè bundle đang chạy trên R2:** Cloudflare cache `/bundle/*` trọn 1 năm (Chương 5). Ghi đè thẳng lên file `.json` hay `.cb` cũ sẽ làm client dính lệch hash và mất khả năng rollback. Mỗi đợt phát hành phải nằm ở đường dẫn version mới.
3. **Ký đúng bằng catalogue HMAC key của APK:** truyền đúng file `--catalogue-key` 64 byte đã nhúng vào APK ở Chương 6 (hoặc trích thẳng từ APK đã build bằng `--apk-path` trong `bundle_manager.py`). Mọi manifest — cả full root **lẫn** delta — đều phải có đủ 3 chữ ký HMAC trong `pathToDetails` (`songs/songlist`, `songs/packlist`, `songs/unlocks`) **kèm toàn bộ bảng `pathToHash` của cây đích**; lệch một chỗ là game báo `-1013`.
4. **Không nối chuỗi delta nhiều bước:** `/game/content_bundle` luôn trả tối đa 1 phần tử (`len(orderedResults) <= 1`). Bundle Matrix sinh delta nhảy thẳng 1 bước từ từng mốc anchor và tự fallback về full root nếu dung lượng delta chạm 70% full root (`--delta-cutoff 0.70`).
5. **Trần 256 MiB mỗi part & không giới hạn số pack:** cả hai builder mặc định 256 MiB mỗi part `.cb`, và `libakaine_packs73.so` đã gỡ trần 100 pack gốc nên số pack không bị giới hạn.

---

## Cách A: Phát hành full-root độc lập (`scripts/build_content_bundle.py`)

Dùng cách này khi bạn mới dựng server lần đầu hoặc chỉ muốn ghim một manifest cố định trong `config.py`.

### A1. Chuẩn bị thư mục source nền và overlay

Đặt bản bundle nền `7.3.1` đã xác minh (gồm manifest `<prefix>.json` và `<prefix>_0.cb`, `<prefix>_1.cb`, ...) vào `$workRoot\bundle-source\`, và chỉ đặt các file mới hoặc đã sửa vào `$workRoot\bundle-overlay\` theo đường dẫn tương đối trong bundle (`songs/songlist`, `songs/packlist`, `songs/dl_<id>/1080_base.jpg`, `img/...`).

### A2. Build và tự kiểm tra bản full root

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
$alias    = "7.3.1.2-r1"
$version  = "7.3.1.2"
Set-Location $repoRoot

.\.venv\Scripts\python scripts\build_content_bundle.py `
    --source "$workRoot\bundle-source" `
    --overlay "$workRoot\bundle-overlay" `
    --output "$workRoot\bundles\$alias" `
    --alias "$alias" `
    --version "$version" `
    --catalogue-key "$workRoot\keys\catalogue.key"
```

Script kiểm tra hash từng đoạn của bản nền, đối chiếu `songs/songlist` với `songs/packlist`, ký lại đủ 3 mục `pathToDetails` bằng HMAC-SHA256, ghi `<alias>.json` + `<alias>_0.cb ...`, đọc ngược lại từng byte để verify SHA-256 và xuất `build-report.json` cùng `ready-manifest.json`. Nếu lệnh thoát khác `0`, dừng lại ngay.

### A3. Upload lên thư mục phẳng `bundle/` trên R2

Upload **cả** `<alias>.json` lẫn toàn bộ `<alias>_*.cb` trực tiếp vào prefix phẳng `bundle/` của bucket R2 (khớp với `BUNDLE_DOWNLOAD_LINK_PREFIX_APP_OVERRIDES['7.3.1'] = 'https://assets.example.com/bundle/'` và Cache Rule `/bundle/` ở Chương 5), sau đó kiểm tra `HTTP 200` và kích thước khớp `build-report.json`:

```bash
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1.json"
curl --head --fail --silent --show-error "https://assets.example.com/bundle/7.3.1.2-r1_0.cb"
```

### A4. Kích hoạt trên game server

Chép `<alias>.json` vào `server/database/bundle/`, cập nhật `database/songs/songlist` và `database/client_catalogs/7.3.1/packlist`, rồi sửa `server/config.py`:

- `FRESH_INSTALL_APP_BUNDLE_OVERRIDES = {'7.3.1': '7.3.1.2'}` (đúng chuỗi `versionNumber` 4 cụm trong manifest)
- `BUNDLE_DOWNLOAD_LINK_PREFIX_APP_OVERRIDES = {'7.3.1': 'https://assets.example.com/bundle/'}`
- `DYNAMIC_CLIENT_7_3_CATALOG_EPOCH = '7.3.1.2'`
- bốn mã SHA-256 ghim (`SONGLIST_7_3_SHA256`, `SONG_METADATA_7_3_SHA256`, `DYNAMIC_CLIENT_7_3_PACKLIST_SHA256` và `BUNDLE_MANIFEST_7_3_SHA256`)

Chạy `tools.check_content` kiểm tra xanh trước khi khởi động lại `systemd`:

```bash
cd /srv/akaine/repo/server
sha256sum database/songs/songlist database/song_metadata.json database/client_catalogs/7.3.1/packlist database/bundle/*.json
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

Không restart nếu `tools.check_content` chưa in `7.3.1 content ready`. Để rollback bản Cách A, khôi phục manifest, các file catalogue và mã pin trong `config.py` về bản trước, chạy lại `tools.check_content` rồi restart `arcaea-server.service`.

---

## Cách B: Phát hành delta bằng Bundle Matrix (`server/tools/bundle_manager.py`)

Khi server đã có người chơi thật, bắt tất cả tải lại vài trăm MiB chỉ để thêm một bài hát hoặc sửa `songlist` rất tốn thời gian và băng thông. Bundle Matrix giải quyết gọn bốn vấn đề cùng lúc:

- **Tái sử dụng part đầu (Tail-Partition Reuse):** các part `.cb` nền không đổi giữ nguyên URL và SHA-256 trên R2 qua nhiều bản phát hành; các file hay sửa (`songs/songlist`, `songs/packlist`, `songs/unlocks`) tự dồn về một file `tail_*.cb` nhỏ ở cuối.
- **Delta nhảy thẳng từ mốc anchor (Direct-Jump Anchor Deltas):** mỗi bản phát hành sinh sẵn các gói `delta_from_<wire>.json` + `.cb` nhảy 1 bước từ từng mốc anchor (`v1 -> v3`, `v2 -> v3`) và tự chạy mô phỏng áp dụng từng byte trước khi ghi ra đĩa để bắt mọi lỗi `-1013` ngay trên PC của bạn.
- **Hot-reload không cần restart:** `server/core/bundle_matrix.py` theo dõi `bundle_registry.json` qua `(st_mtime_ns, st_size)` và đổi route ngay trong RAM mà không restart `systemd`. Nếu lỡ ghi hỏng file trên đĩa, server ghi log lỗi và giữ nguyên bản hợp lệ gần nhất.
- **Kênh thử nghiệm `alpha` & rollback tức thì:** test bản mới riêng trên máy của bạn (kênh `alpha` khóa theo danh sách `DeviceId`, không ai giả mạo header `Akaine-Channel: alpha` được), đẩy `alpha -> prod` trong dưới 1 giây, hoặc cứu máy đã lỡ tải bản lỗi bằng `--evacuate`.

### B1. Nạp bản nền hiện có một lần duy nhất (`import-existing`)

Đăng ký bộ bundle full-root đang chạy trên R2 vào một thư mục workspace cục bộ (`$workRoot\bundle-workspace`) mà không phải đóng gói hay upload lại:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$workRoot = "C:\AkaineWork"
$ws       = "$workRoot\bundle-workspace"
Set-Location $repoRoot

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws import-existing `
    --track android-online `
    --label v1 `
    --bundle-dir "$workRoot\bundle-source" `
    --cdn-base-url "https://assets.example.com/bundle" `
    --catalogue-key "$workRoot\keys\catalogue.key" `
    --channel prod
```

Lệnh này tạo `$ws\bundle_registry.json` và `$ws\android-online\v1\tree_index.json`, kiểm tra toàn bộ hash + chữ ký HMAC của catalogue, đồng thời đánh dấu `v1` vừa là bản `prod` hiện hành vừa là mốc anchor sinh delta.

### B2. Build bản delta mới và kiểm tra toàn bộ ma trận nâng cấp

Chỉ đặt các file mới/đã sửa vào `$workRoot\bundle-overlay\` (`songs/songlist`, `songs/packlist`, `songs/dl_<song_id>/...`), sau đó build `v2` lên kênh `alpha` trước:

```powershell
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws build `
    --track android-online `
    --label v2 `
    --base v1 `
    --overlay "$workRoot\bundle-overlay" `
    --cdn-base-url "https://assets.example.com/bundle" `
    --catalogue-key "$workRoot\keys\catalogue.key" `
    --channel alpha `
    --add-anchor

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws verify
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws matrix-test --track android-online --release v2
```

Kiểm tra kết quả in ra:
- Dòng `reused X/Y parts` xác nhận các part đầu của `v1` được tái sử dụng nguyên vẹn, không copy hay upload lại.
- `matrix-test` chạy mô phỏng cho máy cài mới (`0.0.0`), máy cũ (`7.1.0.1`), máy đang ở `v1` (nhảy `DELTA` 1 bước), máy đã cập nhật (`NOOP (0 B)`) và cả header giả mạo `Akaine-Channel: alpha`, đảm bảo mọi tình huống đều ở mức `<= 1` bước tải.

### B3. Upload các file mới phát sinh và bật `BUNDLE_REGISTRY_PATH`

Xem trước chính xác những file sẽ upload (các part đầu tái sử dụng từ `v1` tự động được bỏ qua):

```powershell
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws publish `
    --track android-online `
    --release v2 `
    --dry-run
```

Bạn có thể upload tự động bằng uploader R2 SigV4 thuần stdlib có sẵn (tự gửi `HEAD` để bỏ qua object bất biến đã tồn tại, chỉ upload manifest mới + file `.cb` tail/delta, kiểm tra byte size thực tế trên CDN công khai rồi đẩy `bundle_registry.json` nguyên tử qua SSH):

```powershell
# Set R2 and SSH details in your current shell (or pass --env-file C:\AkaineWork\keys\deploy.env)
$env:AKAINE_R2_ENDPOINT          = "https://<account-id>.r2.cloudflarestorage.com"
$env:AKAINE_R2_BUCKET            = "<your-r2-bucket>"
$env:AKAINE_R2_ACCESS_KEY_ID     = "<r2-access-key-id>"
$env:AKAINE_R2_SECRET_ACCESS_KEY = "<r2-secret-access-key>"

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws publish `
    --track android-online `
    --release v2 `
    --channel alpha `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem" `
    --remote-registry-path /srv/akaine/repo/server/database/bundle/bundle_registry.json
```

Nếu muốn upload thủ công thay vì đưa key R2/SSH cho CLI: upload đúng các file mà `--dry-run` liệt kê trong `$ws\android-online\v2\` vào prefix `bundle/android-online/v2/` trên R2, rồi `scp` file `$ws\bundle_registry.json` lên `/srv/akaine/repo/server/database/bundle/bundle_registry.json` (đảm bảo user `akaine:akaine` có quyền đọc).

**Chuyển server sang chế độ Bundle Matrix (chỉ làm một lần):** mở `/srv/akaine/repo/server/config.py` và thêm:

```python
BUNDLE_REGISTRY_PATH = './database/bundle/bundle_registry.json'
```

Kiểm tra bằng `tools.check_content` (sẽ in `7.3.1 content ready: 7.3.1.<N> (matrix), ...`) rồi restart `arcaea-server.service` **một lần duy nhất**:

```bash
cd /srv/akaine/repo/server
sudo -u akaine /srv/akaine/repo/.venv/bin/python -m tools.check_content
sudo systemctl restart arcaea-server.service
sudo systemctl is-active arcaea-server.service
```

Từ sau lần bật này, mọi lần đẩy `bundle_registry.json` mới đều có hiệu lực ngay mà **không cần restart server**. (Nếu đợt phát hành có thêm bài hát mới hoặc đổi `song_metadata.json` / `songlist` / `packlist` phía server, nhớ đồng bộ các file server đó cùng mã SHA-256 trong `config.py` trước khi promote bundle sang `prod`.)

### B4. Test canary trên kênh `alpha`, rồi promote sang `prod` (`<1s`)

Thêm `DeviceId` tài khoản test của bạn (tự tra từ SQLite qua SSH, hoặc dùng `alpha add-device --device-id <id>`), tải thử và chơi thực tế trên điện thoại của bạn rồi mới đẩy `alpha -> prod`:

```powershell
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws alpha add-user `
    --username TestPlayer `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"

# Open your Akaine 7.3.1 APK -> confirm delta downloads once with no -1013 -> playtest new chart

.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws promote `
    --track android-online `
    --from alpha `
    --to prod `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"
```

### B5. Rollback tức thì: soft pointer hay `--evacuate`

Mỗi lần sửa registry, tool tự lưu bản chụp cũ vào thư mục `history/`. Chọn chế độ rollback đúng với tình huống:

- **Soft rollback (`<1s`):** trỏ `channels.prod` về lại `v1` ngay lập tức. Chặn mọi người chơi mới tải `v2` mà không cần upload gì lên R2.
- **Evacuation rollback (`<5s`, `--evacuate`):** client Arcaea bỏ qua `contentBundleVersion` thấp hơn bản đang cài, nên những máy **đã lỡ** lên bản `v2` lỗi (`7.3.1.20`) sẽ không tự hạ cấp khi soft rollback. Cờ `--evacuate` tự cấp wire version tăng tiếp theo (`7.3.1.21`, nhãn `v1-rb1`), tái sử dụng 100% part `.cb` đầu của `v1` trên R2, ghi `7.3.1.1` vào `equivalent_versions` để người chơi đang ở `v1` khỏe mạnh tải `0 B`, và chỉ upload một gói reverse-delta nhỏ (`delta_from_7.3.1.20`) kéo thẳng các máy dính lỗi `v2` về nguyên vẹn từng byte của `v1`.

```powershell
# Soft rollback (<1s): stop new upgrades immediately
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws rollback `
    --track android-online `
    --channel prod `
    --to v1 `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"

# Evacuation rollback (<5s): rescue players already stuck on broken v2
.\.venv\Scripts\python server\tools\bundle_manager.py --workspace $ws rollback `
    --track android-online `
    --channel prod `
    --to v1 `
    --evacuate `
    --cdn-base-url "https://assets.example.com/bundle" `
    --catalogue-key "$workRoot\keys\catalogue.key" `
    --push-ssh `
    --ssh-host "<server-ip-or-host>" `
    --ssh-user ubuntu `
    --ssh-key "$workRoot\keys\lightsail.pem"
```
