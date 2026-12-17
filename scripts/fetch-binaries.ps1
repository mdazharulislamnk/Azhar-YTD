<#
.SYNOPSIS
    Downloads the required standalone Windows binaries (yt-dlp.exe, qjs.exe, ffmpeg.exe)
    into bin/ so you can run or build Azhar YouTube Video Downloader from a fresh Git clone.
#>
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BinDir = Join-Path $ProjectRoot "bin"
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

# 1. Official standalone yt-dlp.exe
Write-Host "[1/3] Downloading latest standalone yt-dlp.exe..." -ForegroundColor Cyan
Invoke-WebRequest -Uri "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe" `
    -OutFile (Join-Path $BinDir "yt-dlp.exe") -UseBasicParsing

# 2. Official QuickJS-NG Windows binary (qjs.exe) for YouTube JS challenge solving
Write-Host "[2/3] Downloading latest QuickJS-NG (qjs.exe)..." -ForegroundColor Cyan
$qjsRedirect = Invoke-WebRequest -Uri "https://github.com/quickjs-ng/quickjs/releases/latest" `
    -UseBasicParsing -MaximumRedirection 5
$qjsTag = ($qjsRedirect.BaseResponse.ResponseUri.AbsolutePath -split '/')[-1]
Invoke-WebRequest -Uri "https://github.com/quickjs-ng/quickjs/releases/download/$qjsTag/qjs-windows-x86_64.exe" `
    -OutFile (Join-Path $BinDir "qjs.exe") -UseBasicParsing

# 3. Static FFmpeg essentials build (gyan.dev)
$ffmpegDest = Join-Path $BinDir "ffmpeg.exe"
if (-not (Test-Path $ffmpegDest)) {
    Write-Host "[3/3] Downloading static FFmpeg essentials build (~85 MB zip)..." -ForegroundColor Cyan
    $tmpZip = Join-Path $env:TEMP "ffmpeg-release-essentials.zip"
    $tmpExtract = Join-Path $env:TEMP "ffmpeg-extract"
    if (Test-Path $tmpExtract) { Remove-Item -Recurse -Force $tmpExtract }

    Invoke-WebRequest -Uri "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" `
        -OutFile $tmpZip -UseBasicParsing
    Expand-Archive -Path $tmpZip -DestinationPath $tmpExtract -Force

    $found = Get-ChildItem -Path $tmpExtract -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
    if (-not $found) { throw "ffmpeg.exe was not found inside downloaded archive." }
    Copy-Item -Force $found.FullName $ffmpegDest

    Remove-Item -Force $tmpZip -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force $tmpExtract -ErrorAction SilentlyContinue
} else {
    Write-Host "[3/3] ffmpeg.exe already present — skipping." -ForegroundColor Green
}

Write-Host ""
Write-Host "All binaries are ready in bin\:" -ForegroundColor Green
Get-ChildItem "$BinDir\*.exe" | Select-Object Name, @{Name="SizeMB";Expression={[math]::Round($_.Length/1MB, 2)}} | Format-Table -AutoSize
