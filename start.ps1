# stem-tab をまとめて起動する（Windows の PowerShell で実行）
#
#   .\start.cmd            AI モデルを使って起動（既定）
#   .\start.cmd light      AI なしの軽量版で起動（動作確認用）
#
# バックエンド（WSL）とフロントエンド（Windows）を別ウィンドウで立ち上げ、ブラウザを開く。
# 止めるときは、開いた 2 つのウィンドウでそれぞれ Ctrl + C を押すか、ウィンドウを閉じる。
param(
    [ValidateSet('ai', 'light')]
    [string]$Mode = 'ai'
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
    Write-Host 'WSL が見つかりません。docs/USER_GUIDE.md の「初回の準備」を確認してください。' -ForegroundColor Red
    exit 1
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host 'Node.js (npm) が見つかりません。https://nodejs.org から LTS 版を入れてください。' -ForegroundColor Red
    exit 1
}

# Windows のパスを WSL のパスに変換（例: C:\Users\me\stem-tab → /mnt/c/Users/me/stem-tab）
$wslRoot = (wsl -e wslpath -a ($root -replace '\\', '/')).Trim()

Write-Host 'バックエンドを起動しています（WSL）...'
Start-Process powershell -ArgumentList '-NoExit', '-Command',
    "`$host.UI.RawUI.WindowTitle = 'stem-tab backend'; wsl -e bash '$wslRoot/backend/scripts/start-backend.sh' $Mode"

if (-not (Test-Path "$root\frontend\node_modules")) {
    Write-Host '初回のため画面側の部品をインストールしています...'
    npm --prefix "$root\frontend" install --no-audit --no-fund
}

Write-Host '画面（フロントエンド）を起動しています...'
Start-Process powershell -ArgumentList '-NoExit', '-Command',
    "`$host.UI.RawUI.WindowTitle = 'stem-tab frontend'; npm --prefix '$root\frontend' run dev"

# バックエンドの準備ができるまで待ってからブラウザを開く（初回は AI ライブラリの確認で時間がかかる）
Write-Host 'バックエンドの準備を待っています（最大 3 分）...'
$deadline = (Get-Date).AddMinutes(3)
do {
    Start-Sleep -Seconds 2
    try { $ok = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://localhost:8000/api/health).StatusCode -eq 200 }
    catch { $ok = $false }
} until ($ok -or (Get-Date) -gt $deadline)

if ($ok) {
    Start-Process 'http://localhost:5173'
    Write-Host '起動しました: http://localhost:5173' -ForegroundColor Green
} else {
    Write-Host 'バックエンドが起動しませんでした。「stem-tab backend」ウィンドウのメッセージを確認してください。' -ForegroundColor Yellow
}
