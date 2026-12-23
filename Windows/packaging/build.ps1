# Builds dist\Tanko\Tanko.exe, dist\Tanko-<version>-windows-portable.zip and, with Inno Setup 6, dist\Tanko-<version>-windows-setup.exe.
#
#     powershell -ExecutionPolicy Bypass -File Windows\packaging\build.ps1 [-RequireInstaller]
#
# Needs a Python with:  pip install -r Windows\requirements-dev.txt
param([switch]$RequireInstaller)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

python -m PyInstaller packaging\tanko.spec --noconfirm --log-level WARN --distpath dist
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$version = (Select-String -Path tanko\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
$zip = "dist\Tanko-$version-windows-portable.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path dist\Tanko -DestinationPath $zip
Write-Host "Built $zip"

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc /Q "/DAppVersion=$version" packaging\tanko.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
    Write-Host "Built dist\Tanko-$version-windows-setup.exe"
} elseif ($RequireInstaller) {
    throw "Inno Setup 6 not found: no installer"
}
