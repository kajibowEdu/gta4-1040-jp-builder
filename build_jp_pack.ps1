# GTA IV 1.0.4.0 日本語化パック ビルダー (PowerShell ラッパー)
# 例: powershell -ExecutionPolicy Bypass -File .\build_jp_pack.ps1 build --game 'D:\GTAIV-1040'
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'
$script = Join-Path $PSScriptRoot 'build_jp_pack.py'
$py = $null
if (Get-Command py -ErrorAction SilentlyContinue) { $py = @('py', '-3') }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $py = @('python') }
if (-not $py) {
    Write-Host 'Python 3 が見つかりません。https://www.python.org/ からインストールしてください。'
    exit 1
}
$exe = $py[0]
$pre = @()
if ($py.Count -gt 1) { $pre = $py[1..($py.Count - 1)] }
& $exe @pre $script @args
exit $LASTEXITCODE
