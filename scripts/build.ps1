<#
.SYNOPSIS
    Builds Azhar YouTube Video Downloader (Portable EXE + One-Click Windows Installer).
#>
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== [1/4] Verifying required binaries ===" -ForegroundColor Cyan
foreach ($bin in @("bin\yt-dlp.exe", "bin\ffmpeg.exe", "bin\qjs.exe", "assets\azhar.ico", "assets\logo.png")) {
    if (-not (Test-Path $bin)) {
        throw "Required file missing: $bin"
    }
}

Write-Host "=== [2/4] Building standalone application with PyInstaller ===" -ForegroundColor Cyan
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }
if (Test-Path "release\AzharYTD-Portable") { Remove-Item -Recurse -Force "release\AzharYTD-Portable" }

python -m PyInstaller --noconfirm --clean AzharYTD.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host "=== [3/4] Assembling self-contained portable package ===" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "release" | Out-Null
Move-Item -Path "dist\AzharYTD" -Destination "release\AzharYTD-Portable"
New-Item -ItemType Directory -Force -Path "release\AzharYTD-Portable\bin" | Out-Null
New-Item -ItemType Directory -Force -Path "release\AzharYTD-Portable\assets" | Out-Null

Copy-Item -Force "bin\yt-dlp.exe" "release\AzharYTD-Portable\bin\yt-dlp.exe"
Copy-Item -Force "bin\ffmpeg.exe" "release\AzharYTD-Portable\bin\ffmpeg.exe"
Copy-Item -Force "bin\qjs.exe" "release\AzharYTD-Portable\bin\qjs.exe"
Copy-Item -Force "assets\azhar.ico" "release\AzharYTD-Portable\assets\azhar.ico"
Copy-Item -Force "assets\logo.png" "release\AzharYTD-Portable\assets\logo.png"

Write-Host "=== [4/4] Compiling One-Click Windows Installer with Inno Setup ===" -ForegroundColor Cyan
$isccPaths = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    throw "Inno Setup 6 (ISCC.exe) not found!"
}

& $iscc "installer\AzharYTD.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }

Write-Host ""
Write-Host "BUILD COMPLETE!" -ForegroundColor Green
Get-ChildItem "release\*.exe" | Select-Object Name, @{Name="SizeMB";Expression={[math]::Round($_.Length/1MB, 2)}} | Format-Table -AutoSize
