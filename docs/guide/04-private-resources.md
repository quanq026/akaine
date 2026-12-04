# Get and verify the private resource kit

English | [Tiếng Việt](vi/04-private-resources.md)

GitHub carries the source code and this guide, not commercial game assets. You get the stock Arcaea `7.3.1` (`1210500`) XAPK separately in [Chapter 6](06-build-android-client.md), and you supply your own 7.3.1 content baseline here (matching manifest, bundle parts, catalogues, and per-song files).

![Chapter 04 private resource chain of trust](../images/guides/04-private-resources-chain-of-trust.svg)

## Obtain the archive

Get the private resource archive and its 64-character SHA-256 hash over a private channel—never ask for or post commercial/private game assets in public GitHub issues, Discussions, or public chat. Save the archive somewhere completely outside your Git repo.

## Verify the archive hash

Do not unpack the archive until its SHA-256 matches character for character:

```powershell
$kitArchive = Get-Item (Read-Host "Full path to the downloaded kit archive")
$expectedKitHash = (Read-Host "Expected 64-character SHA-256 from the provider").Trim().ToLowerInvariant()
$actualKitHash = (Get-FileHash -Algorithm SHA256 $kitArchive.FullName).Hash.ToLowerInvariant()

if ($expectedKitHash -notmatch '^[0-9a-f]{64}$') {
    throw "The expected SHA-256 is not 64 hexadecimal characters."
}
if ($actualKitHash -ne $expectedKitHash) {
    throw "The private resource archive does not match its expected SHA-256."
}

$kitArchive | Select-Object Name, Length, FullName
$actualKitHash
```

If the hash differs, delete the archive and get a clean copy. File size or filename alone does not prove integrity.

## Extract into an empty folder and check the manifest

Extract into a fresh empty folder so files from an older release never mix in:

```powershell
$kitRoot = Read-Host "Full path for the extracted kit"
$kitRoot = [IO.Path]::GetFullPath($kitRoot)

if (Test-Path $kitRoot) {
    if (Get-ChildItem -Force $kitRoot | Select-Object -First 1) {
        throw "The extraction folder is not empty. Choose a new folder."
    }
} else {
    New-Item -ItemType Directory -Force $kitRoot | Out-Null
}

Expand-Archive `
  -LiteralPath $kitArchive.FullName `
  -DestinationPath $kitRoot

[Environment]::SetEnvironmentVariable("AKAINE_KIT_ROOT", $kitRoot, "User")
Get-Item (Join-Path $kitRoot "README.txt")
```

Read `README.txt` first before running anything inside the archive:

```powershell
Get-Content (Join-Path $kitRoot "README.txt")
```

Run the manifest verification command listed in `README.txt` and make sure every declared file exists with the exact expected size and SHA-256. Stop here if anything is missing or mismatched.

## Check the 7.3.1 baseline files

Confirm your kit contains the matching set from the same 7.3.1 content release:

- bundle manifest (`<version>.json`) and its `.cb` part files
- `songs/songlist` and `songs/packlist`
- `song_metadata.json` and the per-song downloadable assets

[Chapter 6](06-build-android-client.md) handles the stock XAPK and APK merge separately.

## Keep the kit private

- Never commit it to Git or upload it to a public file host.
- Do not redistribute commercial assets unless you have explicit permission from the owners.
- Keep live production credentials and player SQLite databases in a separate folder from the resource kit.

## Check your work

- Archive SHA-256 matched before extraction.
- Inner manifest check passed with zero missing or mismatched files.
- `AKAINE_KIT_ROOT` points to the verified folder outside the Git repo.

Next: [Store and deliver bundles, songs and protected charts](05-cloudflare-content.md).
