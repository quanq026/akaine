# Prepare your Windows workstation

English | [Tiếng Việt](vi/03-workstation.md)

This chapter sets up your Windows 10/11 PC with Git, Python 3.12, Java 17, Android SDK tools, and a clean local checkout of Akaine.

![Chapter 03 Windows workstation blueprint](../images/guides/03-workstation-blueprint.svg)

## Time, disk space, and permissions

- Time: 30–60 minutes (mostly downloads).
- Free disk space: 30 GB minimum; 60 GB feels much better once you unpack APKs and keep an emulator image.
- Permissions: administrator account for installers.

Run every code block here in **Windows PowerShell**, not `cmd.exe` and not the Linux SSH shell. Whenever a step updates user environment variables, close and reopen PowerShell before running the next check.

## Step 1: pick separate public and private folders

Choose two separate folders on any drive with plenty of space: one for this public Git repo, and one completely outside it for private resources (keys, stock XAPK, content baseline). Keeping them strictly separate stops an accidental `git add .` from leaking private files.

```powershell
$repoRoot = Read-Host "Full path for the Akaine source folder"
$privateRoot = Read-Host "Full path for the private resource folder"

$repoRoot = [IO.Path]::GetFullPath($repoRoot)
$privateRoot = [IO.Path]::GetFullPath($privateRoot)

if ($repoRoot -eq $privateRoot) {
    throw "The public repository and private-resource folder must be different."
}
$repoPrefix = $repoRoot.TrimEnd('\') + '\'
$privatePrefix = $privateRoot.TrimEnd('\') + '\'
if ($repoPrefix.StartsWith($privatePrefix, [StringComparison]::OrdinalIgnoreCase) -or
    $privatePrefix.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Neither folder may be inside the other."
}

New-Item -ItemType Directory -Force (Split-Path -Parent $repoRoot) | Out-Null
New-Item -ItemType Directory -Force $privateRoot | Out-Null
[Environment]::SetEnvironmentVariable("AKAINE_REPO_ROOT", $repoRoot, "User")
[Environment]::SetEnvironmentVariable("AKAINE_PRIVATE_ROOT", $privateRoot, "User")

[pscustomobject]@{
    PublicRepository = $repoRoot
    PrivateResources = $privateRoot
}
```

Later chapters read `AKAINE_REPO_ROOT` and `AKAINE_PRIVATE_ROOT` so you do not have to hardcode drive letters. Note that the script creates the parent directory of `$repoRoot` so `git clone` can create the repo folder itself in Step 4.

## Step 2: install Git, Python 3.12, and Java 17

```powershell
winget install --exact --id Git.Git
if ($LASTEXITCODE -ne 0) { throw "Git installation failed." }
winget install --exact --id Python.Python.3.12
if ($LASTEXITCODE -ne 0) { throw "Python installation failed." }
winget install --exact --id EclipseAdoptium.Temurin.17.JDK
if ($LASTEXITCODE -ne 0) { throw "Java installation failed." }
```

Close and reopen PowerShell so the updated `PATH` loads, then verify:

```powershell
git --version
if ($LASTEXITCODE -ne 0) { throw "Git is not available in PATH." }
python --version
if ($LASTEXITCODE -ne 0) { throw "Python is not available in PATH." }
java -version
if ($LASTEXITCODE -ne 0) { throw "Java is not available in PATH." }
```

Python should print `3.12.x` and Java should report `17`.

If typing `python` launches the Microsoft Store instead, open Windows **Settings** → **Apps** → **Advanced app settings** → **App execution aliases**, switch off the Store aliases for `python.exe` and `python3.exe`, and reopen PowerShell.

## Step 3: install Android Studio and SDK tools

1. Download and install Android Studio with the standard options.
2. Open Android Studio. From the welcome screen pick **More Actions** → **SDK Manager** (or **Tools** → **SDK Manager** if a project is open).
3. On **SDK Platforms**, install at least one stable Android API level.
4. On **SDK Tools**, check:
   - **Android SDK Build-Tools** (34+ or 35.0.0)
   - **Android SDK Platform-Tools**
   - **Android SDK Command-line Tools (latest)**
   - **Android Emulator** (if you are testing on an emulator instead of a physical phone)
5. Click **Apply**, accept the licenses, and wait for the download to finish.
6. Copy the **Android SDK Location** path shown at the top of SDK Manager.

Save `ANDROID_HOME` / `ANDROID_SDK_ROOT` and add `platform-tools` + `emulator` to your user `PATH`:

```powershell
$sdk = Read-Host "Android SDK Location shown by Android Studio"
$sdk = [IO.Path]::GetFullPath($sdk)
[Environment]::SetEnvironmentVariable("ANDROID_HOME", $sdk, "User")
[Environment]::SetEnvironmentVariable("ANDROID_SDK_ROOT", $sdk, "User")
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$wanted = @("$sdk\platform-tools", "$sdk\emulator")
$parts = @($userPath -split ';' | Where-Object { $_ })
foreach ($path in $wanted) {
    if ($parts -notcontains $path) { $parts += $path }
}
[Environment]::SetEnvironmentVariable("Path", ($parts -join ';'), "User")

Get-Item (Join-Path $sdk "platform-tools\adb.exe")
```

Make sure `Get-Item` finds `adb.exe`, then close and reopen PowerShell and run:

```powershell
adb version
if ($LASTEXITCODE -ne 0) { throw "adb is not available after reopening PowerShell." }
```

## Step 4: clone the Akaine repo

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
git clone https://github.com/quanq026/akaine.git $repoRoot
if ($LASTEXITCODE -ne 0) { throw "Repository clone failed." }
Set-Location $repoRoot
git remote get-url origin
```

Confirm the top-level layout (`README.md`, `server`, `scripts`, `akaine_build`, `akaine_cli`, `docs`):

```powershell
Get-ChildItem
```

If `$repoRoot` already had unrelated files in it, pick a clean empty folder rather than wiping something by mistake.

## Step 5: double-check folder isolation

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
$privateRoot = [Environment]::GetEnvironmentVariable("AKAINE_PRIVATE_ROOT", "User")
Get-Item $repoRoot, $privateRoot

$repoPrefix = [IO.Path]::GetFullPath($repoRoot).TrimEnd('\') + '\'
$privatePrefix = [IO.Path]::GetFullPath($privateRoot).TrimEnd('\') + '\'
if ($repoPrefix.StartsWith($privatePrefix, [StringComparison]::OrdinalIgnoreCase) -or
    $privatePrefix.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "The public and private folders overlap."
}
```

Both directories must exist and must not nest inside each other.

## Step 6: run the workstation doctor

Reopen PowerShell and check what tools are detected:

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
Set-Location $repoRoot
python scripts\doctor.py
if ($LASTEXITCODE -ne 0) { throw "Core workstation check failed." }
```

A clean baseline prints `OK` for `git` and `python`, plus status lines for optional Android and Node tools:

```text
git
python
node
java
adb
zipalign
apksigner
```

If `zipalign` or `apksigner` shows missing, check **Android SDK Build-Tools** in Android Studio's SDK Manager. Chapter 6 passes the NDK, Build-Tools, Java, and JADX paths explicitly when compiling the 7.3.1 APK.

## Step 7: set up the local Python venv and run baseline checks

```powershell
$repoRoot = [Environment]::GetEnvironmentVariable("AKAINE_REPO_ROOT", "User")
Set-Location $repoRoot
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed." }
.\.venv\Scripts\python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
.\.venv\Scripts\python -m pip install -r server\requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed." }
```

Run the public repo guard and syntax check across all four Python packages:

```powershell
.\.venv\Scripts\python scripts\ci_public_repo_check.py
if ($LASTEXITCODE -ne 0) { throw "Public repository check failed." }
.\.venv\Scripts\python -m compileall -q server scripts akaine_build akaine_cli
if ($LASTEXITCODE -ne 0) { throw "Python source compilation check failed." }
```

The first command should finish with `Public repository check passed`; `compileall -q` stays silent on success.

## Check your work

- Public repo and private resource folders exist and do not overlap.
- `git`, `python` (3.12), `java` (17), and `adb` all respond in PowerShell.
- `scripts\doctor.py` passes cleanly.
- `.venv` installs `server\requirements.txt`, `ci_public_repo_check.py` passes, and `compileall` exits `0`.

## Removing the local setup

1. Delete `.venv` inside the repo to drop local Python packages.
2. Delete the repo checkout if you no longer need it.
3. Keep or securely wipe your private resource folder according to your own rules.
4. Uninstall Android Studio, Git, Python, or Java from Windows Settings if you do not need them elsewhere.

Next: [Get and verify the private resource kit](04-private-resources.md).
