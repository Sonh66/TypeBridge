$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$compilerPath = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$outputDir = Join-Path $PSScriptRoot 'artifacts'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$sourceFiles = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'src') -Filter '*.cs' | ForEach-Object { $_.FullName })
& $compilerPath /nologo /target:exe /main:AutoRoutingTests /codepage:65001 /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Core.dll /r:System.Web.Extensions.dll "/out:$outputDir\AutoRoutingTests.exe" $sourceFiles (Join-Path $PSScriptRoot 'AutoRoutingTests.cs')
if ($LASTEXITCODE -ne 0) { throw 'Routing test build failed.' }
& (Join-Path $outputDir 'AutoRoutingTests.exe') $outputDir
if ($LASTEXITCODE -ne 0) { throw 'Routing tests failed. See tests/artifacts/auto-routing.json.' }
