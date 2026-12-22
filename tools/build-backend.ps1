# 构建 Java 后端（离线模式下也能跑：依赖来自本机 ~/.m2）
# 用法： powershell -ExecutionPolicy Bypass -File tools\build-backend.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

$mvn = "mvn"
$cached = Get-ChildItem "$env:USERPROFILE\.m2\wrapper\dists" -Recurse -Filter "mvn.cmd" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match "3\.9\.\d" } | Select-Object -First 1
if ($cached) { $mvn = $cached.FullName }
Write-Output "使用 Maven: $mvn"

& $mvn -o -B -s "$root\tools\maven-settings-offline.xml" -f "$root\backend\pom.xml" -DskipTests package
if ($LASTEXITCODE -ne 0) { throw "构建失败（退出码 $LASTEXITCODE）" }
Write-Output "构建完成：backend\target\wcp-backend-0.1.0-SNAPSHOT.jar"
