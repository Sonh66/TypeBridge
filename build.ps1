$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$compilerPath = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $compilerPath)) { throw 'The Windows .NET Framework 4.x C# compiler is required.' }
$outputDir = Join-Path $projectRoot 'dist'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$sourceFiles = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'src') -Filter '*.cs' | ForEach-Object { $_.FullName })
& $compilerPath /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Core.dll /r:System.Web.Extensions.dll "/win32manifest:$projectRoot\app.manifest" "/out:$outputDir\TypeBridge.exe" $sourceFiles
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
Copy-Item -LiteralPath (Join-Path $projectRoot 'README.md') -Destination $outputDir -ErrorAction SilentlyContinue
if (Test-Path -LiteralPath (Join-Path $projectRoot 'VALIDATION.md')) { Copy-Item -LiteralPath (Join-Path $projectRoot 'VALIDATION.md') -Destination $outputDir -Force }
Copy-Item -LiteralPath (Join-Path $projectRoot 'THIRD_PARTY') -Destination $outputDir -Recurse -Force
Write-Output (Join-Path $outputDir 'TypeBridge.exe')
