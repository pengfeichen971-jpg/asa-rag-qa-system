$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = "C:\Users\xinsh\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (!(Test-Path $Python)) {
  $Python = "python"
}

Set-Location $Root

if (!$env:DEEPSEEK_API_KEY) {
  Write-Host ""
  Write-Host "请先在当前 PowerShell 窗口设置 DeepSeek API Key，例如："
  Write-Host '$env:DEEPSEEK_API_KEY="sk-你的key"'
  Write-Host ""
  Write-Host "未设置 Key 时也可以继续启动，系统会回退本地模板生成。"
  Write-Host ""
}

if (!$env:DEEPSEEK_MODEL) {
  $env:DEEPSEEK_MODEL = "deepseek-chat"
}

Write-Host "ASA-RAG 启动中..."
Write-Host "DeepSeek Enabled: $([bool]$env:DEEPSEEK_API_KEY)"
Write-Host "打开地址: http://127.0.0.1:8015"
Write-Host "关闭服务: 直接关闭这个 PowerShell 窗口，或按 Ctrl+C"
Write-Host ""

& $Python -m app.server
