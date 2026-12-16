<#
Builds dist\MASSAB-Setup-<version>.exe: MASSAB with its own copy of Python, so
the PC it's installed on needs nothing else.

    powershell -ExecutionPolicy Bypass -File installer\build.ps1
    powershell -ExecutionPolicy Bypass -File installer\build.ps1 -SkipTests

It needs .venv (MASSAB.bat makes it) and Inno Setup 6. Steps:
  1. Python's embeddable package from python.org, checked against its SHA-256
  2. the pinned packages from requirements.txt, as prebuilt wheels only
  3. app\ without anything MASSAB writes (settings, the AI)
  4. the test suite, run on that bundle's own Python
  5. Inno Setup, which packs it all into one setup program

To publish a release that installed copies update to, upload the setup and its checksum:
    gh release create v<version> dist\MASSAB-Setup-<version>.exe dist\MASSAB-Setup-<version>.exe.sha256
The tag must be the version in app\version.py with a "v" in front.
#>
param([switch]$SkipTests)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = Split-Path $PSScriptRoot -Parent
$PythonVersion = "3.14.10"
$EmbedSha256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
$Build = Join-Path $Root "build"
$Cache = Join-Path $Build "cache"
$Stage = Join-Path $Build "stage"
$Runtime = Join-Path $Stage "runtime"
$SitePackages = Join-Path $Runtime "Lib\site-packages"
$Venv = Join-Path $Root ".venv\Scripts\python.exe"

function Step($text) { Write-Host "`n== $text" -ForegroundColor White }

if (-not (Test-Path $Venv)) { throw "No .venv. Run MASSAB.bat once first." }
$VenvVersion = (& $Venv -c "import platform; print(platform.python_version())").Trim()
if ($VenvVersion -ne $PythonVersion) {
    throw ".venv has Python $VenvVersion; the bundle is $PythonVersion. Their packages have to match."
}
$Version = (& $Venv -c "import sys; sys.path.insert(0, r'$Root\app'); import version; print(version.VERSION)").Trim()
Write-Host "MASSAB $Version with Python $PythonVersion"

Step "Python $PythonVersion embeddable package"
$Zip = Join-Path $Cache "python-$PythonVersion-embed-amd64.zip"
function Test-Zip { (Test-Path $Zip) -and (Get-FileHash $Zip -Algorithm SHA256).Hash -eq $EmbedSha256 }
if (-not (Test-Zip)) {
    New-Item -ItemType Directory -Force $Cache | Out-Null
    Invoke-WebRequest "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $Zip
    if (-not (Test-Zip)) { Remove-Item $Zip -ErrorAction SilentlyContinue; throw "The Python download failed its SHA-256 check." }
}
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
Expand-Archive $Zip $Runtime
# Where this Python looks for modules: its own library, the packages, and MASSAB.
$Pth = Get-ChildItem $Runtime -Filter "python3*._pth" | Select-Object -First 1
$Library = (Get-ChildItem $Runtime -Filter "python3*.zip" | Select-Object -First 1).Name
Set-Content $Pth.FullName -Encoding ascii -Value @($Library, ".", "Lib\site-packages", "..\app", "import site")

Step "Packages"
& $Venv -m pip install --disable-pip-version-check --no-warn-script-location --only-binary=:all: `
    --target $SitePackages -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE) { throw "pip couldn't install the packages." }
# Qt's developer tools, QML and translations: MASSAB uses none of them.
$PySide = Join-Path $SitePackages "PySide6"
Get-ChildItem $PySide -Filter *.exe | Remove-Item -Force
foreach ($name in "translations", "qml", "include", "typesystems", "glue", "scripts", "examples", "doc") {
    $path = Join-Path $PySide $name
    if (Test-Path $path) { Remove-Item -Recurse -Force $path }
}
Remove-Item -Recurse -Force (Join-Path $SitePackages "bin") -ErrorAction SilentlyContinue
# The C++ runtime onnxruntime and OpenCV need, from the copy Qt ships, for PCs that don't have it.
foreach ($dll in Get-ChildItem $PySide -Filter "msvcp140*.dll") {
    if (-not (Test-Path (Join-Path $Runtime $dll.Name))) { Copy-Item $dll.FullName $Runtime }
}

Step "MASSAB $Version"
$App = Join-Path $Stage "app"
$Skip = @("settings.json", "bin", "models", "updates", "__pycache__", "installed.txt")
Copy-Item (Join-Path $Root "app") $App -Recurse
Get-ChildItem $App -Recurse -Force | Where-Object { $Skip -contains $_.Name -or $_.Name -like "*.part" } |
    Sort-Object FullName -Descending | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
# This file is how MASSAB knows it was installed (see app\paths.py).
Set-Content (Join-Path $App "installed.txt") -Encoding ascii -Value "Installed by MASSAB-Setup-$Version.exe"

$Python = Join-Path $Runtime "python.exe"
Step "Checking the bundle starts"
$env:QT_QPA_PLATFORM = "offscreen"
& $Python -c "import gui, onnxruntime, cv2, rapidocr_onnxruntime, paths; assert paths.INSTALLED; print('imports fine; data goes to', paths.DATA_DIR)"
if ($LASTEXITCODE) { throw "The bundled Python couldn't load MASSAB." }

if (-not $SkipTests -and (Test-Path (Join-Path $Root "tests"))) {
    Step "Tests, on the bundle's own Python"
    $TestDeps = Join-Path $Cache "testdeps"
    if (-not (Test-Path (Join-Path $TestDeps "pytest"))) {
        & $Venv -m pip install --disable-pip-version-check -q --target $TestDeps pytest
    }
    $env:MASSAB_APP_DIR = $App
    $env:MASSAB_DATA = Join-Path $Build "test-data"
    & $Python -c "import sys; sys.path[:0] = [r'$TestDeps']; import pytest; sys.exit(pytest.main([r'$Root\tests', '-q', '-p', 'no:cacheprovider']))"
    $failed = $LASTEXITCODE
    Remove-Item Env:MASSAB_APP_DIR, Env:MASSAB_DATA
    if ($failed) { throw "Tests failed on the bundle." }
    Get-ChildItem $App -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
}

Step "Setup program"
$Iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup 6 isn't installed: winget install JRSoftware.InnoSetup" }
& $Iscc /Q "/DAppVersion=$Version" "/DStageDir=$Stage" (Join-Path $PSScriptRoot "massab.iss")
if ($LASTEXITCODE) { throw "Inno Setup couldn't build the installer." }

$Setup = Join-Path $Root "dist\MASSAB-Setup-$Version.exe"
$Size = [math]::Round((Get-Item $Setup).Length / 1MB, 1)
$Hash = (Get-FileHash $Setup -Algorithm SHA256).Hash.ToLower()
# Published beside the setup, so an update can be checked even when GitHub's API won't answer.
Set-Content "$Setup.sha256" -Encoding ascii -NoNewline -Value "$Hash  MASSAB-Setup-$Version.exe`n"
Write-Host "`nBuilt $Setup ($Size MB)"
Write-Host "SHA-256 $Hash"
Write-Host "Publish: gh release create v$Version `"$Setup`" `"$Setup.sha256`" --title `"MASSAB $Version`""
