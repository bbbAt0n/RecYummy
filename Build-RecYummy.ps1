param(
    [string]$TargetExe = "",
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "=== Rec:yummy Build & Package ===" -ForegroundColor Cyan

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$venvPytest = Join-Path $PSScriptRoot ".venv\Scripts\pytest.exe"
$venvPyInstaller = Join-Path $PSScriptRoot ".venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $venvPython)) {
    throw "Virtual environment not found at .venv\Scripts\python.exe"
}
if (-not (Test-Path $venvPyInstaller)) {
    throw "PyInstaller not found at .venv\Scripts\pyinstaller.exe. Run: .\.venv\Scripts\pip install pyinstaller"
}

$wingetFfmpeg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin" -ErrorAction SilentlyContinue |
    Select-Object -First 1 -ExpandProperty FullName

$extraBins = @(
    $wingetFfmpeg,
    "$env:LOCALAPPDATA\Microsoft\WinGet\Links",
    "$env:ProgramFiles\nodejs",
    "$env:ProgramFiles\ffmpeg\bin",
    "C:\ffmpeg\bin"
)
foreach ($dir in $extraBins) {
    if ($dir -and (Test-Path $dir) -and ($env:PATH -notlike "*$dir*")) {
        $env:PATH = "$dir;$env:PATH"
    }
}

foreach ($tool in @("ffmpeg", "ffprobe", "node")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "Required tool '$tool' not found on PATH. Install it and re-run."
    }
}

if (-not $SkipTests -and (Test-Path $venvPytest)) {
    Write-Host "`n[1/3] Running test suite..." -ForegroundColor Yellow
    & $venvPytest -q
    if ($LASTEXITCODE -ne 0) {
        throw "Tests failed with exit code $LASTEXITCODE. Build aborted."
    }
}

$running = Get-Process -Name "RecYummy" -ErrorAction SilentlyContinue
if ($running) {
    Write-Host "`nStopping running RecYummy.exe process..." -ForegroundColor Yellow
    $running | Stop-Process -Force
    Start-Sleep -Milliseconds 600
}

Write-Host "`n[2/3] Building release-single\RecYummy.exe..." -ForegroundColor Yellow
& $venvPyInstaller --noconfirm --clean --distpath release-single RecYummy-onefile.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE."
}

$builtExe = Join-Path $PSScriptRoot "release-single\RecYummy.exe"
if (-not (Test-Path $builtExe)) {
    throw "Expected build output not found: $builtExe"
}

Write-Host "`n[3/3] Checking output..." -ForegroundColor Yellow
if ($TargetExe) {
    Copy-Item -Path $builtExe -Destination $TargetExe -Force
    Write-Host "Updated: $TargetExe" -ForegroundColor Green
} else {
    Write-Host "Built exe is ready at: $builtExe" -ForegroundColor Green
}
