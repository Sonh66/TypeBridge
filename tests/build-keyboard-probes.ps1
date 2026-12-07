$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$frameworkDir = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$compilerPath = Join-Path $frameworkDir 'csc.exe'
$runtimeFacade = Join-Path $env:WINDIR 'Microsoft.NET\assembly\GAC_MSIL\System.Runtime\v4.0_4.0.0.0__b03f5f7f11d50a3a\System.Runtime.dll'
$windowsMetadata = 'C:\Program Files (x86)\Windows Kits\10\UnionMetadata\10.0.26100.0\Windows.winmd'
$outputDir = Join-Path $PSScriptRoot 'artifacts'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
& $compilerPath /nologo /target:exe /codepage:65001 /r:System.Web.Extensions.dll "/r:$frameworkDir\System.Runtime.WindowsRuntime.dll" "/r:$runtimeFacade" "/r:$windowsMetadata" "/out:$outputDir\ProbeInputInjector.exe" (Join-Path $PSScriptRoot 'ProbeInputInjector.cs')
if ($LASTEXITCODE -ne 0) { throw 'InputInjector capability probe build failed' }
& $compilerPath /nologo /target:exe /main:TypeBridge.KeyboardInjectionProbe /codepage:65001 /r:System.Web.Extensions.dll "/r:$frameworkDir\System.Runtime.WindowsRuntime.dll" "/r:$runtimeFacade" "/r:$windowsMetadata" "/out:$outputDir\KeyboardInjectionProbe.exe" (Join-Path $PSScriptRoot 'KeyboardInjectionProbe.cs') (Join-Path $projectRoot 'src\Native.cs') (Join-Path $projectRoot 'src\TypingEngine.cs') (Join-Path $projectRoot 'src\TargetProfile.cs') (Join-Path $projectRoot 'src\ImeScope.cs')
if ($LASTEXITCODE -ne 0) { throw 'Keyboard backend probe build failed' }
& $compilerPath /nologo /target:winexe /codepage:65001 /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll "/out:$outputDir\RawKeyboardReceiver.exe" (Join-Path $PSScriptRoot 'RawKeyboardReceiver.cs')
if ($LASTEXITCODE -ne 0) { throw 'Raw keyboard receiver build failed' }
