# 重置数据库到"干净的演示状态"：清空业务表 → 重启后端 → 自动重新灌标准与演示数据
# 用法： powershell -ExecutionPolicy Bypass -File tools\reset-db.ps1 [-KeepHistory]
param(
    [switch]$KeepHistory   # 加这个开关则保留智能体的对话历史
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

$mysql = "D:\phpEnv\server\mysql\mysql-8.0\bin\mysql.exe"
if (-not (Test-Path $mysql)) {
    $cmd = Get-Command mysql -ErrorAction SilentlyContinue
    if ($cmd) { $mysql = $cmd.Source } else { throw "找不到 mysql 客户端" }
}

Write-Host "1/3 清空 pipe_agent 业务表…" -ForegroundColor Cyan
$tables = @("segment_item_value","segment_batch","segment","draft","project_batch","project_member",
            "std_veto","std_item","std_dimension","std_version","sys_project","sys_user")
$sql = "SET FOREIGN_KEY_CHECKS=0;"
foreach ($t in $tables) { $sql += "TRUNCATE TABLE pipe_agent.$t;" }
$sql += "SET FOREIGN_KEY_CHECKS=1;"
$args1 = @("--protocol=TCP", "-h127.0.0.1", "-P3306", "-uroot", "-p123456", "-e", $sql)
$out = & $mysql @args1 2>&1 | Where-Object { $_ -notmatch "Warning" }
if ($LASTEXITCODE -ne 0) { Write-Host ($out -join "`n") -ForegroundColor Red; throw "清库失败" }

if (-not $KeepHistory) {
    Write-Host "2/3 清空智能体对话历史…" -ForegroundColor Cyan
    Get-ChildItem (Join-Path $root "agent\data") -Filter "agent.db*" -ErrorAction SilentlyContinue |
        Remove-Item -Force
} else {
    Write-Host "2/3 保留对话历史（-KeepHistory）" -ForegroundColor DarkGray
}

Write-Host "3/3 重启后端与智能体…" -ForegroundColor Cyan
& (Join-Path $root "tools\stop-all.ps1") | Out-Null
Start-Sleep -Seconds 2
& (Join-Path $root "tools\start-all.ps1")
