# 一键启动三个服务：Java 业务后端(18080) + FastAPI 智能体(8000) + PC 管理端预览(5174)
# 用法： powershell -ExecutionPolicy Bypass -File tools\start-all.ps1
# 停止： powershell -ExecutionPolicy Bypass -File tools\stop-all.ps1
# 说明：  全部用绝对路径，不依赖 PATH；日志写到 logs\ 下

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Get-PortPid([int]$port) {
    foreach ($r in (netstat -ano | Select-String "LISTENING")) {
        $cols = ($r.Line -split "\s+") | Where-Object { $_ -ne "" }
        if ($cols.Count -ge 5 -and $cols[1] -match (":{0}$" -f $port)) {
            return [int]$cols[$cols.Count - 1]
        }
    }
    return $null
}

function Start-One([string]$title, [int]$port, [string]$exe, [string[]]$procArgs, [string]$workdir, [string]$outLog) {
    if (Get-PortPid $port) {
        Write-Host ("  {0} 已在监听 :{1}，跳过" -f $title, $port) -ForegroundColor DarkGray
        return
    }
    Start-Process -FilePath $exe -ArgumentList $procArgs -WorkingDirectory $workdir `
        -RedirectStandardOutput (Join-Path $logDir $outLog) `
        -RedirectStandardError (Join-Path $logDir ($outLog -replace '\.log$', '.err.log')) `
        -WindowStyle Hidden | Out-Null
    Write-Host ("  {0} 启动中 → logs\{1}" -f $title, $outLog) -ForegroundColor DarkGray
}

Write-Host "=== 1/3 Java 业务后端（18080）===" -ForegroundColor Cyan
$jar = Join-Path $root "backend\target\wcp-backend-0.1.0-SNAPSHOT.jar"
if (-not (Test-Path $jar)) { throw "缺少 jar：先执行 tools\build-backend.ps1" }
$javaExe = "C:\jdk-17.0.1\bin\java.exe"
if (-not (Test-Path $javaExe)) { $javaExe = (Get-Command java -ErrorAction SilentlyContinue).Source }
if (-not $javaExe) { throw "找不到 java：请安装 JDK 17，或把 java 加到 PATH" }
Start-One "业务后端" 18080 $javaExe @("-jar", $jar, "--server.port=18080") $root "backend.out.log"

Write-Host "=== 2/3 Python 智能体（8000）===" -ForegroundColor Cyan
$py = Join-Path $root "agent\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "缺少 agent\.venv：先在 agent 目录建虚拟环境" }
Start-One "智能体" 8000 $py @("run.py") (Join-Path $root "agent") "agent.out.log"

Write-Host "=== 3/3 PC 管理端预览（5174）===" -ForegroundColor Cyan
$dist = Join-Path $root "admin-web\dist\index.html"
if (-not (Test-Path $dist)) {
    Write-Host "  未找到 admin-web\dist，先构建：cd admin-web; npx vite build" -ForegroundColor Yellow
} else {
    Start-One "管理端" 5174 $py @("tools\serve-admin.py", "5174") $root "admin.out.log"
}

Write-Host ""
Write-Host "等待就绪（最多 60 秒）…" -ForegroundColor DarkGray
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    try {
        $h = Invoke-RestMethod "http://127.0.0.1:8000/api/health" -TimeoutSec 2
        $page = Invoke-WebRequest "http://127.0.0.1:5174/" -UseBasicParsing -TimeoutSec 2
        if ($h.java -and $page.StatusCode -eq 200) { $ok = $true; break }
    } catch { }
}

if ($ok) {
    Write-Host "三个服务均已就绪。" -ForegroundColor Green
} else {
    Write-Host "未完全就绪，看 logs\*.err.log 与 logs\*.out.log" -ForegroundColor Yellow
}
Write-Host ""
Write-Host "  PC 管理端      http://127.0.0.1:5174/     ← 演示从这里进" -ForegroundColor Green
Write-Host "  智能体（独立）  http://127.0.0.1:8000/" -ForegroundColor Green
Write-Host "  业务接口       http://127.0.0.1:18080/api/health" -ForegroundColor Green
Write-Host ""
Write-Host "  演示账号（密码 123456）：13800000001 管理员 / ..002 负责人 / ..003 录入员 / ..004 只读" -ForegroundColor DarkGray
