$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$researchDir = Join-Path $projectRoot 'tests\artifacts\hid-research'
$dotnetPath = Join-Path $researchDir 'dotnet\dotnet.exe'
$env:DOTNET_CLI_HOME = Join-Path $researchDir 'dotnet-home'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:DOTNET_SKIP_FIRST_TIME_EXPERIENCE = '1'
$env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
$env:DOTNET_NOLOGO = '1'
$env:DOTNET_ADD_GLOBAL_TOOLS_TO_PATH = 'false'
if (!(Test-Path -LiteralPath $dotnetPath)) { throw 'Prepare a verified portable .NET 10 SDK under tests/artifacts/hid-research/dotnet first' }
& $dotnetPath build (Join-Path $PSScriptRoot 'PhysicalKeyboardProbe.csproj') --configuration Release --configfile (Join-Path $PSScriptRoot 'NuGet.Config') --nologo
if ($LASTEXITCODE -ne 0) { throw 'Physical keyboard research probe build failed' }
