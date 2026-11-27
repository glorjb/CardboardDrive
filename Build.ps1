$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Run Install.cmd first.' }
& $pythonExe -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Build dependency installation failed.' }
& $pythonExe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed; build stopped.' }
$appVersion = & $pythonExe -c 'from cardboarddrive import __version__; print(__version__)'
$versionDist = Join-Path 'dist' $appVersion
$appFolder = Join-Path $versionDist 'DriveBoard'
& $pythonExe -m PyInstaller --noconfirm --distpath $versionDist DriveBoard.spec
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
Copy-Item -LiteralPath 'README.md' -Destination (Join-Path $appFolder 'README.md') -Force
Copy-Item -LiteralPath 'LICENSE' -Destination (Join-Path $appFolder 'LICENSE.txt') -Force
& $pythonExe tools/third_party_notices.py --out (Join-Path $appFolder 'THIRD_PARTY_NOTICES.txt')
if ($LASTEXITCODE -ne 0) { throw 'Third-party notices failed.' }
Copy-Item -LiteralPath 'docs' -Destination (Join-Path $appFolder 'docs') -Recurse -Force
Copy-Item -LiteralPath 'output\markers' -Destination (Join-Path $appFolder 'printables') -Recurse -Force
Copy-Item -LiteralPath 'profiles' -Destination (Join-Path $appFolder 'profiles') -Recurse -Force
Copy-Item -LiteralPath 'tools\start_here.txt' -Destination (Join-Path $appFolder 'START HERE.txt') -Force
Copy-Item -LiteralPath 'tools\launch_demo_portable.cmd' -Destination (Join-Path $appFolder 'Launch Demo.cmd') -Force
Write-Host "Portable application: $appFolder\DriveBoard.exe" -ForegroundColor Green
Write-Host 'Keep the complete DriveBoard folder together. The EXE is unsigned.'

