$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$researchDir = Join-Path $projectRoot 'tests\artifacts\hid-research'
New-Item -ItemType Directory -Force -Path $researchDir | Out-Null

# Download/extract only. This script never runs a vendor installer, creates a
# device, trusts a certificate, changes boot options or elevates a process.
$hidArchive = Join-Path $researchDir 'HIDMaestro-v2.4.2.zip'
$hidHash = '3ad70c8e93a8984eb340faab3cbc72549432971cb8677b9c5eae5faa51a15f36'
if (!(Test-Path -LiteralPath $hidArchive)) {
    Invoke-WebRequest -Uri 'https://github.com/hifihedgehog/HIDMaestro/releases/download/v2.4.2/HIDMaestro-v2.4.2.zip' -OutFile $hidArchive
}
if ((Get-FileHash -LiteralPath $hidArchive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hidHash) { throw 'HIDMaestro archive SHA256 mismatch' }
Expand-Archive -LiteralPath $hidArchive -DestinationPath (Join-Path $researchDir 'maestro') -Force
$corePath = Join-Path $researchDir 'maestro\HIDMaestro.Core.dll'
if ((Get-FileHash -LiteralPath $corePath -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'ad4ca788f37a29cc4ef23e4d43e71f7352712cf7593afeee69580c2ead6072b0') { throw 'HIDMaestro assembly SHA256 mismatch' }

$sdkVersion = '10.0.404'
$metadata = Invoke-RestMethod -Uri 'https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json'
$sdk = @($metadata.releases | ForEach-Object { $_.sdks } | Where-Object { $_.version -eq $sdkVersion }) | Select-Object -First 1
$sdkFile = $sdk.files | Where-Object { $_.rid -eq 'win-x64' -and $_.name.EndsWith('.zip') } | Select-Object -First 1
if (!$sdkFile -or ([Uri]$sdkFile.url).Host -ne 'builds.dotnet.microsoft.com') { throw 'Pinned SDK not found in Microsoft release metadata' }
$sdkArchive = Join-Path $researchDir 'dotnet-sdk.zip'
if (!(Test-Path -LiteralPath $sdkArchive)) { Invoke-WebRequest -Uri $sdkFile.url -OutFile $sdkArchive }
if ((Get-FileHash -LiteralPath $sdkArchive -Algorithm SHA512).Hash.ToLowerInvariant() -ne $sdkFile.hash) { throw 'SDK archive SHA512 mismatch' }
$dotnetPath = Join-Path $researchDir 'dotnet\dotnet.exe'
if (!(Test-Path -LiteralPath $dotnetPath)) { Expand-Archive -LiteralPath $sdkArchive -DestinationPath (Join-Path $researchDir 'dotnet') -Force }
$signature = Get-AuthenticodeSignature -LiteralPath $dotnetPath
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Microsoft Corporation') { throw 'Portable SDK host signature is not valid Microsoft signing' }
[pscustomobject]@{hid_version='2.4.2';hid_archive_sha256=$hidHash;sdk_version=$sdkVersion;sdk_archive_sha512=$sdkFile.hash;installed_driver=$false} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $researchDir 'prepared-manifest.json') -Encoding UTF8
Write-Output 'Verified research dependencies ready in tests/artifacts/hid-research. No driver installed.'
