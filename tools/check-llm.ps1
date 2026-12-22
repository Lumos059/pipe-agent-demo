# 验证一个 OpenAI 兼容网关能不能用（配合 agent/.env 里的 Key）
# 用法：
#   powershell -File tools\check-llm.ps1 -Base https://xxx.example.com/v1
#   powershell -File tools\check-llm.ps1 -Base https://xxx/v1 -Model deepseek-chat
param(
    [Parameter(Mandatory = $true)][string]$Base,
    [string]$Model = "deepseek-chat",
    [string]$Key = ""
)

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $Key) {
    $envFile = Join-Path $root "agent\.env"
    if (Test-Path $envFile) {
        $line = Get-Content $envFile | Where-Object { $_ -match "^WCP_LLM_KEY=" } | Select-Object -First 1
        if ($line) { $Key = ($line -split "=", 2)[1].Trim() }
    }
}
if (-not $Key) { throw "没有 Key：请写进 agent\.env 的 WCP_LLM_KEY，或用 -Key 传入" }

$Base = $Base.TrimEnd("/")
$url = "$Base/chat/completions"
Write-Host ("探测：" + $url + "  model=" + $Model) -ForegroundColor Cyan

$payload = @{
    model = $Model
    messages = @(@{ role = "user"; content = "回答两个字：可用" })
    max_tokens = 16
} | ConvertTo-Json -Depth 6 -Compress

try {
    $resp = Invoke-WebRequest -Uri $url -Method Post `
        -Headers @{ Authorization = "Bearer $Key" } `
        -Body ([System.Text.Encoding]::UTF8.GetBytes($payload)) `
        -ContentType "application/json; charset=utf-8" -UseBasicParsing -TimeoutSec 25
    $txt = [System.Text.Encoding]::UTF8.GetString([System.Text.Encoding]::GetEncoding(28591).GetBytes($resp.Content))
    Write-Host ("✅ HTTP " + $resp.StatusCode) -ForegroundColor Green
    Write-Host ($txt.Substring(0, [Math]::Min(400, $txt.Length)))
    Write-Host ""
    Write-Host "可用。把下面两行填进 agent\.env 即可：" -ForegroundColor Green
    Write-Host ("  WCP_LLM_BASE=" + $Base)
    Write-Host ("  WCP_LLM_MODEL=" + $Model)
} catch {
    $ex = $_.Exception
    Write-Host ("❌ 失败：" + $ex.Message) -ForegroundColor Red
    if ($ex.Response) {
        try {
            $sr = New-Object System.IO.StreamReader($ex.Response.GetResponseStream())
            Write-Host ($sr.ReadToEnd())
        } catch { }
    }
    exit 1
}
