# 停止本项目占用的三个端口（5174 管理端 / 8000 智能体 / 18080 业务后端）
$ErrorActionPreference = "SilentlyContinue"

foreach ($port in @(5174, 8000, 18080)) {
    $owner = $null
    foreach ($r in (netstat -ano | Select-String "LISTENING")) {
        $cols = ($r.Line -split "\s+") | Where-Object { $_ -ne "" }
        if ($cols.Count -ge 5 -and $cols[1] -match (":{0}$" -f $port)) { $owner = [int]$cols[$cols.Count - 1] }
    }
    if ($owner) {
        $p = Get-Process -Id $owner -ErrorAction SilentlyContinue
        if ($p) {
            Write-Host ("停止端口 {0} 上的进程 {1} (PID {2})" -f $port, $p.ProcessName, $p.Id) -ForegroundColor Yellow
            Stop-Process -Id $p.Id -Force
            Start-Sleep -Milliseconds 700
        }
    }
}
Write-Host "已停止。" -ForegroundColor Green
