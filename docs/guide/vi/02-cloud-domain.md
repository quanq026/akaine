# Tạo cloud server và nối tên miền

[English](../02-cloud-domain.md) | Tiếng Việt

Chương này dựng tài khoản cloud, khởi tạo VPS Ubuntu 24.04 trên Lightsail và nối tên miền qua Cloudflare. Làm xong chương này, bạn sẽ SSH được vào static IP cố định và phân giải `api.your-domain` qua Cloudflare.

![Lộ trình chương 02 về cloud và tên miền](../../images/guides/02-cloud-domain-roadmap.svg)

## Thời gian và chi phí

Dự trù khoảng 45–90 phút, cộng thời gian chờ xác minh tài khoản.

Nếu tạo tài khoản AWS mới, chọn gói **Free** khi đăng ký nếu được hiện. Hiện tại AWS tặng 100 USD credit ban đầu (có thể nhận thêm tới 100 USD), dùng trong tối đa 6 tháng hoặc tới khi hết credit. Gói Lightsail 2 GB trong guide niêm yết 12 USD/tháng nên credit dư sức gánh giai đoạn dựng và test ban đầu.

Công dân Việt Nam từ 18–23 tuổi được đăng ký miễn phí một tên miền `.id.vn` trong 2 năm qua các nhà đăng ký `.vn` như iNET (xác minh eKYC). Nếu không thuộc diện miễn phí, bạn có thể mua tên miền giá rẻ từ khoảng 40.000đ—nhớ xem cả **giá gia hạn** chứ đừng nhìn mỗi giá năm đầu.

Cloudflare DNS, CDN và SSL miễn phí. R2 Standard miễn phí 10 GB-tháng lưu trữ, 1 triệu lượt ghi và 10 triệu lượt đọc mỗi tháng, không tính phí băng thông egress; phần vượt chỉ 0,015 USD/GB-tháng. Một server Akaine nhỏ thường tốn dưới 1 USD/tháng tiền R2.

Trước khi gói AWS Free hết hạn, nhớ export cấu hình server và database SQLite ra ngoài vì tài khoản free hết hạn có thể bị khóa truy cập.

## Cần chuẩn bị

- địa chỉ email bạn đang quản lý
- số điện thoại nhận mã xác minh
- thẻ thanh toán được AWS và nhà đăng ký tên miền chấp nhận
- một trình quản lý mật khẩu (password manager)

## Cách làm chương này

Bước 1–8 và Bước 10 thao tác trên trình duyệt; Bước 9 và Bước 11 chạy trong Windows PowerShell. Lưu tạm 4 dòng không nhạy cảm sau vào ghi chú trong password manager để đỡ gõ lại ở các chương sau:

```text
MY_DOMAIN=
SERVER_IP=
LIGHTSAIL_REGION=
LIGHTSAIL_INSTANCE=akaine-server
```

Không lưu mật khẩu, recovery code, SSH private key hay AWS key vào ghi chú này. Chờ mọi trạng thái `Pending`, `Creating`, `Verifying` xong hẳn rồi hãy sang bước kế tiếp.

## Bước 1: tạo và bật bảo mật Cloudflare

1. Mở `dash.cloudflare.com` rồi bấm **Sign up**.
2. Nhập email dự án + mật khẩu riêng và xác minh email.
3. Vào menu tài khoản → **My Profile** → **Authentication**.
4. Bật xác thực 2 bước (2FA, nên dùng app Authenticator thay vì SMS) và cất mã khôi phục an toàn.

Đăng xuất rồi đăng nhập lại một lần bằng 2FA để chắc chắn mọi thứ hoạt động.

## Bước 2: đăng ký tên miền

### Tên miền `.id.vn` miễn phí qua iNET (Việt Nam, 18–23 tuổi)

1. Mở iNET OnePortal và chọn mục đăng ký `.id.vn` miễn phí.
2. Đăng nhập/tạo tài khoản iNET rồi làm eKYC (CCCD + khuôn mặt).
3. Tìm tên `.id.vn` muốn dùng, hoàn tất bản khai chủ thể và chờ tên miền chuyển sang trạng thái hoạt động.

Mỗi người chỉ nhận được 1 tên `.id.vn` miễn phí trong 2 năm nên hãy chọn tên ngắn gọn—lưu ý URL gốc `https://api.<domain>/` không được vượt quá 31 ký tự ASCII vì giới hạn khe route trong client Android 7.3.1.

### Tên miền trả phí

Mua một tên miền ngắn, giá hợp lý ở iNET hoặc nhà đăng ký bạn quen dùng; nhớ kiểm tra cả giá năm đầu lẫn giá gia hạn.

Ghi lại domain thật vào ghi chú setup:

```text
MY_DOMAIN=____________________________
```

Đừng bao giờ đưa chuỗi mẫu `your-domain` hay `example.com` vào bản ghi DNS hoặc APK thật.

## Bước 3: nối tên miền vào Cloudflare

1. Trong Cloudflare, vào **Websites** → **Add a domain**.
2. Nhập domain vừa mua và chọn gói **Free**.
3. Qua bước quét DNS tới màn hình hiện 2 nameserver Cloudflare cấp, giữ nguyên tab này.
4. Sang trang quản lý tên miền ở iNET (hoặc nhà đăng ký của bạn), đổi nameserver hiện tại thành 2 nameserver của Cloudflare.
5. Quay lại Cloudflare và bấm **Check nameservers now**.

Nếu nhà đăng ký đang bật sẵn DNSSEC, tắt nó đi trước khi đổi nameserver; đợi domain kích hoạt xong trên Cloudflare rồi mới bật lại DNSSEC.

### Kiểm tra nameserver đã kích hoạt

Mở trang **Overview** của domain trên Cloudflare. Chờ tới khi hiện **Active** (không còn "Pending nameserver update") rồi mới tạo bản ghi DNS.

## Bước 4: tạo và bật bảo mật AWS

1. Vào `aws.amazon.com` → **Create an AWS Account** và hoàn tất xác minh email, thẻ, điện thoại.
2. Chọn gói **Free** nếu có để dùng 6 tháng credit, hoặc gói **Paid** nếu bạn muốn chạy liên tục không lo hết hạn free plan.
3. Đăng nhập AWS Console, mở menu tài khoản → **Security credentials**, bật **MFA** cho root user.
4. Mở **Billing and Cost Management** để xem số dư credit và ngày hết hạn.
5. Nếu dùng gói trả phí, vào **Budgets** → **Create budget** tạo cảnh báo 20 USD/tháng ở các mốc 50%, 80%, 100%.

Tuyệt đối không tạo access key cho AWS root user.

## Bước 5: tạo server Lightsail

1. Gõ `Lightsail` vào thanh tìm kiếm AWS Console rồi mở ra.
2. Bấm **Create instance**.
3. Ở mục **Instance location**, chọn region gần người chơi nhất (**Singapore** cho Việt Nam / Đông Nam Á).
4. Chọn **Linux/Unix** → **OS Only** → **Ubuntu 24.04 LTS**.
5. Chọn gói 2 GB:
   - public IPv4
   - 2 GB RAM, 2 vCPU, 60 GB SSD
   - giá niêm yết 12 USD/tháng
6. Đặt tên instance là `akaine-server` rồi bấm **Create instance**.

Chờ trạng thái chuyển sang **Running**, sau đó bấm vào instance một lần để xác nhận đúng blueprint **Ubuntu 24.04 LTS** và đúng region. Nếu chọn nhầm image, xóa tạo lại ngay lúc máy còn trắng.

## Bước 6: gắn static IP cố định

IPv4 mặc định của Lightsail có thể đổi sau khi stop/start máy. Gắn cho nó một IP cố định:

1. Trong Lightsail, vào **Networking** → **Create static IP**.
2. Chọn cùng region (Singapore), gắn vào `akaine-server`, đặt tên `akaine-server-ip` rồi bấm **Create**.
3. Copy IPv4 đó vào ghi chú setup:

```text
SERVER_IP=____________________________
```

Kiểm tra lại trang static IP đã hiện trạng thái gắn vào `akaine-server`.

## Bước 7: tải SSH key

1. Trong Lightsail, vào **Account** → **SSH keys**.
2. Tải default private key của đúng region (Singapore).
3. Chuyển file `.pem` vào một thư mục riêng tư trên PC. Không đẩy lên GitHub, Discord hay drive chưa mã hóa.

## Bước 8: cấu hình firewall Lightsail

Mở `akaine-server` → **Networking** → **IPv4 Firewall**. Khóa SSH chỉ cho IP của bạn thay vì mở `0.0.0.0/0`:

| Mục đích | Giao thức | Port | Nguồn được phép |
| --- | --- | --- | --- |
| Quản trị SSH | TCP | 22 | IPv4 công cộng hiện tại của bạn + `/32` |
| Redirect HTTP | TCP | 80 | All IPv4 addresses |
| API HTTPS | TCP | 443 | All IPv4 addresses |
| Link Play (multiplayer legacy, tùy chọn) | UDP | 10900 | All IPv4 addresses (bỏ qua nếu không chạy Link Play) |
| Link Play (multiplayer legacy, tùy chọn) | TCP | 10901 | All IPv4 addresses (bỏ qua nếu không chạy Link Play) |

Tìm `what is my IP` trên trình duyệt để lấy IPv4 hiện tại (ví dụ `203.0.113.10` → nhập `203.0.113.10/32`). Server 7.3.1 chơi solo không cần mở port `10900` hay `10901`. Khi mạng nhà bạn đổi IP, chỉ cần cập nhật lại rule `/32` cho port 22—đừng mở port 22 cho cả Internet.

## Bước 9: thử SSH từ Windows

Mở PowerShell và kết nối bằng file `.pem` cùng static IP:

```powershell
$sshKey = Get-Item (Read-Host "Full path to the downloaded SSH private key")
$serverIp = Read-Host "Lightsail static IPv4 address"

if ($serverIp -notmatch '^(?:\d{1,3}\.){3}\d{1,3}$') {
  throw "The server address is not an IPv4 value."
}

ssh -i $sshKey.FullName "ubuntu@$serverIp"
```

Chỉ xác nhận host fingerprint ở lần kết nối đầu khi đúng là static IP bạn vừa tạo. Nếu vào được dấu nhắc kiểu:

```text
ubuntu@ip-172-xx-xx-xx:~$
```

thì gõ `exit` để thoát về Windows. Nếu SSH bị timeout, kiểm tra lại rule `/32` của port 22 trong Lightsail Firewall.

## Bước 10: tạo các bản ghi DNS đầu tiên

Vào Cloudflare → chọn domain của bạn → **DNS** → **Records** và thêm:

| Type | Name | Content | Proxy status | TTL |
| --- | --- | --- | --- | --- |
| A | `api` | static IP Lightsail của bạn | DNS only | Auto |
| A | `link` | static IP Lightsail của bạn | DNS only (tùy chọn; chỉ cần khi chạy Link Play) | Auto |

Tạm để `api` ở **DNS only** (đám mây xám) để Certbot/nginx cấp chứng chỉ HTTPS suôn sẻ ở Chương 5a; xong TLS ta mới bật **Proxied** (đám mây cam) cho `api`. Nếu bạn giữ `link`, luôn để nó ở **DNS only** vì HTTP proxy của Cloudflare không chuyển tiếp được port TCP/UDP của Link Play. Chưa tạo `assets` vội—Chương 5 sẽ gắn trực tiếp vào R2 Custom Domain.

## Bước 11: kiểm tra DNS từ Windows

Mở cửa sổ PowerShell mới và hỏi thẳng resolver `1.1.1.1` để tránh dính cache DNS cũ của Windows hay router (nếu bạn bỏ qua bản ghi `link`, chỉ cần kiểm `api`):

```powershell
$domain = Read-Host "Your registered domain without https://"
$serverIp = Read-Host "Lightsail static IPv4 address"

$apiAnswer = nslookup "api.$domain" 1.1.1.1 2>&1 | Out-String
$linkAnswer = nslookup "link.$domain" 1.1.1.1 2>&1 | Out-String

if ($apiAnswer -notmatch [regex]::Escape($serverIp)) {
  throw "api.$domain does not resolve to the static IP."
}
if ($linkAnswer -notmatch [regex]::Escape($serverIp)) {
  throw "link.$domain does not resolve to the static IP."
}

$apiAnswer
$linkAnswer
```

Cả hai truy vấn phải trả về đúng static IP Lightsail. Nếu bản ghi chưa lên, chờ vài phút rồi thử lại—đừng tạo thêm bản ghi `A` trùng lặp.

## Checklist trước khi qua chương sau

- Domain trên Cloudflare đã ở trạng thái **Active**.
- Đã bật AWS root MFA và Cloudflare 2FA.
- Đã ghi lại hạn/số dư credit AWS (hoặc bật budget alert 20 USD nếu dùng gói trả phí).
- `akaine-server` đang **Running** trên Ubuntu 24.04 LTS (2 GB) và có static IPv4 gắn kèm.
- SSH chỉ vào được từ IP `/32` của bạn.
- `api.your-domain` phân giải đúng về static IP.

## Dọn dẹp nếu muốn dừng tại đây

Để tránh phát sinh phí:

1. Xóa instance Lightsail.
2. Vào **Networking** xóa luôn static IP (xóa instance không tự giải phóng static IP hay snapshot).
3. Xóa các bản ghi DNS trên Cloudflare.
4. Tắt tự động gia hạn tên miền nếu không có nhu cầu giữ lại.

Tiếp theo: [Chuẩn bị máy Windows](03-workstation.md).
