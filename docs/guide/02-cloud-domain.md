# Create the cloud server and connect a domain

English | [Tiếng Việt](vi/02-cloud-domain.md)

Here we set up the cloud accounts, spin up an Ubuntu 24.04 VPS on Lightsail, and wire your domain through Cloudflare. At the end of this chapter, you can SSH into a fixed public IP and resolve `api.your-domain` via Cloudflare.

![Chapter 02 cloud and domain roadmap](../images/guides/02-cloud-domain-roadmap.svg)

## Time and cost

Budget 45 to 90 minutes, plus any waiting time for account verification.

If you are opening a fresh AWS account, pick the Free plan during sign-up if it is offered. AWS currently gives new accounts USD 100 in starter credits (with up to USD 100 more earnable) valid for up to six months or until spent. The 2 GB Lightsail instance used here lists at USD 12/month, so credits easily cover the initial build and testing phase.

Vietnamese citizens aged 18–23 can claim one free `.id.vn` domain for two years through participating `.vn` registrars like iNET (requires eKYC). Otherwise, pick a cheap domain around 40,000 VND+, and check the **renewal** price before paying—promo first-year rates jump sharply on some TLDs.

Cloudflare DNS, CDN, and SSL are free. R2 Standard includes 10 GB-month of storage, 1M writes, and 10M reads per month with zero egress fees; extra storage is USD 0.015/GB-month. A small Akaine instance usually stays under USD 1/month on R2.

Before an AWS Free plan expires, export your server config and SQLite database—an expired free-plan account can lock you out.

## What you need

- an email address you control
- a phone number for verification
- a payment card accepted by AWS and your domain registrar
- a password manager

## Working through this chapter

Steps 1–8 and Step 10 are browser clicks; Steps 9 and 11 run in Windows PowerShell. Keep a small non-secret note in your password manager to avoid retyping hostnames later:

```text
MY_DOMAIN=
SERVER_IP=
LIGHTSAIL_REGION=
LIGHTSAIL_INSTANCE=akaine-server
```

Do not put passwords, recovery codes, SSH private keys, or AWS keys in that note. Wait for every `Pending`, `Creating`, or `Verifying` banner to finish before moving on.

## Step 1: create and lock down Cloudflare

1. Go to `dash.cloudflare.com` and select **Sign up**.
2. Use your project email and a unique password, then verify your email.
3. Open your profile menu → **My Profile** → **Authentication**.
4. Turn on two-factor authentication (prefer an authenticator app over SMS) and store the recovery codes safely.

Sign out and back in once with 2FA before continuing.

## Step 2: register your domain

### Free `.id.vn` through iNET (Vietnam, ages 18–23)

1. Open iNET OnePortal and choose the free `.id.vn` registration flow.
2. Sign in or create an iNET account and finish eKYC (ID + face check).
3. Search for your `.id.vn` name, complete the owner declaration, and wait until the domain shows active.

You only get one free `.id.vn` per person for two years, so pick a short name—remember your final `https://api.<domain>/` base URL must stay within 31 ASCII characters for the 7.3.1 Android route slot.

### Paid domain

Buy a short, affordable domain from iNET or another registrar, checking both year-one and renewal pricing.

Jot your real domain down in your setup note:

```text
MY_DOMAIN=____________________________
```

Never put literal `your-domain` or `example.com` into a real DNS record or APK.

## Step 3: connect the domain to Cloudflare

1. In Cloudflare, go to **Websites** → **Add a domain**.
2. Enter your domain and select the **Free** plan.
3. Continue past the DNS scan to the assigned nameserver screen and leave that tab open.
4. At iNET or your registrar, replace the existing nameservers with the two Cloudflare nameservers.
5. Back in Cloudflare, click **Check nameservers now**.

If DNSSEC was already on at the registrar, turn it off before swapping nameservers; you can turn it back on in Cloudflare once the zone is active.

### Verify nameserver activation

Check the domain's **Overview** page in Cloudflare. Wait until it says **Active** (not "Pending nameserver update") before adding records.

## Step 4: create and lock down AWS

1. Go to `aws.amazon.com` → **Create an AWS Account** and finish email, card, and phone verification.
2. Pick the **Free** plan if offered for the 6-month credit period, or **Paid** if you already want uninterrupted billing.
3. Sign in to the AWS Console, open your account menu → **Security credentials**, and enable **MFA** on the root user.
4. Open **Billing and Cost Management** to check your credit balance and expiry date.
5. On a paid account, open **Budgets** → **Create budget** and add a USD 20/month alert at 50%, 80%, and 100%.

Never create an access key for the AWS root user.

## Step 5: create the Lightsail server

1. Search `Lightsail` in the AWS Console and open it.
2. Click **Create instance**.
3. Under **Instance location**, pick the region closest to your players (**Singapore** for Vietnam / SEA).
4. Pick **Linux/Unix** → **OS Only** → **Ubuntu 24.04 LTS**.
5. Pick the 2 GB plan:
   - public IPv4
   - 2 GB RAM, 2 vCPUs, 60 GB SSD
   - USD 12/month list price
6. Set the instance name to `akaine-server` and click **Create instance**.

Wait until the status turns **Running**, then open the instance once to double-check that the blueprint is **Ubuntu 24.04 LTS** in your chosen region. If you picked the wrong image, delete and recreate it now while it is empty.

## Step 6: attach a static IP

A default Lightsail IPv4 can change across stop/start cycles. Give it a fixed address:

1. In Lightsail, open **Networking** → **Create static IP**.
2. Pick the same region (Singapore), attach it to `akaine-server`, name it `akaine-server-ip`, and click **Create**.
3. Save the IPv4 address in your setup note:

```text
SERVER_IP=____________________________
```

Verify the static IP page shows it attached to `akaine-server`.

## Step 7: download the SSH key

1. In Lightsail, open **Account** → **SSH keys**.
2. Download the default private key for your region (Singapore).
3. Move the `.pem` file into a private folder on your PC. Never upload it to GitHub, Discord, or unencrypted cloud drives.

## Step 8: configure the Lightsail firewall

Open `akaine-server` → **Networking** → **IPv4 Firewall**. Restrict SSH to your own IP instead of `0.0.0.0/0`:

| Purpose | Protocol | Port | Allowed source |
| --- | --- | --- | --- |
| SSH admin | TCP | 22 | Your current public IPv4 + `/32` |
| HTTP redirect | TCP | 80 | All IPv4 addresses |
| HTTPS API | TCP | 443 | All IPv4 addresses |
| Link Play (optional legacy multiplayer) | UDP | 10900 | All IPv4 addresses (skip unless running Link Play) |
| Link Play (optional legacy multiplayer) | TCP | 10901 | All IPv4 addresses (skip unless running Link Play) |

Search `what is my IP` to grab your current IPv4 (for example `203.0.113.10` → enter `203.0.113.10/32`). Standard 7.3.1 single-player setups do not need ports `10900` or `10901`. When your home IP rotates, update the port 22 rule instead of opening SSH to the whole Internet.

## Step 9: test SSH from Windows

Open PowerShell and connect using the `.pem` key and static IP:

```powershell
$sshKey = Get-Item (Read-Host "Full path to the downloaded SSH private key")
$serverIp = Read-Host "Lightsail static IPv4 address"

if ($serverIp -notmatch '^(?:\d{1,3}\.){3}\d{1,3}$') {
  throw "The server address is not an IPv4 value."
}

ssh -i $sshKey.FullName "ubuntu@$serverIp"
```

Accept the host fingerprint prompt only if the IP matches your new static IP. Once you land on a prompt like:

```text
ubuntu@ip-172-xx-xx-xx:~$
```

type `exit` to return to Windows. If SSH times out, check your port 22 `/32` firewall rule first.

## Step 10: create the initial DNS records

In Cloudflare, open your domain → **DNS** → **Records** and add:

| Type | Name | Content | Proxy status | TTL |
| --- | --- | --- | --- | --- |
| A | `api` | your Lightsail static IP | DNS only | Auto |
| A | `link` | your Lightsail static IP | DNS only (optional; only needed for Link Play) | Auto |

Leave `api` on **DNS only** (grey cloud) for now so Certbot/nginx can issue HTTPS cleanly in Chapter 5a; we flip `api` to **Proxied** (orange cloud) right after TLS is working. Leave `link` as **DNS only** if you keep it, because Cloudflare's HTTP proxy cannot carry raw TCP/UDP Link Play ports. Do not add `assets` yet—Chapter 5 wires it directly as an R2 Custom Domain.

## Step 11: verify DNS from Windows

Open a fresh PowerShell window and check directly against `1.1.1.1` (bypassing stale local DNS cache). If you skipped the optional `link` record, only check `api`:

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

Both lookups should return your Lightsail static IP. If a record is not visible yet, wait a few minutes and check the existing entry—do not create duplicate `A` records.

## Check your work

- Cloudflare shows the zone as **Active**.
- AWS root MFA and Cloudflare 2FA are enabled.
- Credit balance/expiry is noted (or a USD 20 paid budget alert is active).
- `akaine-server` is **Running** on Ubuntu 24.04 LTS (2 GB) with an attached static IPv4.
- SSH works from your `/32` IP only.
- `api.your-domain` resolves to the static IP.

## Tearing down the cloud setup

If you decide to stop here without ongoing charges:

1. Delete the Lightsail instance.
2. Delete the static IP under **Networking** (deleting the instance does not always free a reserved static IP or snapshot).
3. Delete the DNS records in Cloudflare.
4. Disable auto-renewal on the domain if you do not want to keep it.

Next: [Prepare your Windows workstation](03-workstation.md).
