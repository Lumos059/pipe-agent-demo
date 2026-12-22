# ============================================================================
# M1 冒烟验收脚本：标准内核 + 评分引擎 + 动态表单 + 提交评分
# 用法：
#   1) 先起服务：java -jar backend/target/wcp-backend-0.1.0-SNAPSHOT.jar --server.port=18080
#   2) 再跑：    pwsh -File tools/verify-m1.ps1 [-Base http://127.0.0.1:18080]
# 退出码 0 = 全部通过。
# ============================================================================
param([string]$Base = "http://127.0.0.1:18080")

$script:pass = 0
$script:fail = 0

function Check($name, $actual, $expected) {
    if ($actual -eq $expected) {
        $script:pass++
        Write-Host ("  [PASS] {0} = {1}" -f $name, $actual) -ForegroundColor Green
    } else {
        $script:fail++
        Write-Host ("  [FAIL] {0}: 期望 {1}，实际 {2}" -f $name, $expected, $actual) -ForegroundColor Red
    }
}

function Get-Json($path) {
    $r = Invoke-WebRequest -Uri ($Base + $path) -UseBasicParsing -TimeoutSec 20
    # 服务端返回 application/json 未带 charset，老版 PowerShell 会按 Latin-1 解，这里手工按 UTF-8 还原
    $raw = [System.Text.Encoding]::GetEncoding(28591).GetBytes($r.Content)
    $txt = [System.Text.Encoding]::UTF8.GetString($raw)
    return $txt | ConvertFrom-Json
}

function Post-Json($path, $payload) {
    $body = $payload | ConvertTo-Json -Depth 12 -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
    $r = Invoke-WebRequest -Uri ($Base + $path) -Method Post -Body $bytes `
        -ContentType "application/json; charset=utf-8" -UseBasicParsing -TimeoutSec 20
    $raw = [System.Text.Encoding]::GetEncoding(28591).GetBytes($r.Content)
    $txt = [System.Text.Encoding]::UTF8.GetString($raw)
    return $txt | ConvertFrom-Json
}

# 与 Java ValueSampler 同口径：按判定档反推一个落在档内的值
function Sample($lv, $unit) {
    if ($null -ne $lv.label) { return $lv.label }
    $ge = $lv.ge; $gt = $lv.gt; $le = $lv.le; $lt = $lv.lt
    if ($null -ne $ge -and $null -ne $le) { return ($ge + $le) / 2 }
    if ($null -ne $gt -and $null -ne $le) { return ($gt + $le) / 2 }
    if ($null -ne $ge -and $null -ne $lt) { return ($ge + $lt) / 2 }
    if ($null -ne $gt -and $null -ne $lt) { return ($gt + $lt) / 2 }
    if ($null -ne $ge) { if ($unit -eq '%' -and $ge -ge 90) { return [Math]::Min(100, $ge + 1) } else { return $ge * 1.02 } }
    if ($null -ne $gt) { return $gt * 1.02 }
    if ($null -ne $le) { return $le * 0.98 }
    if ($null -ne $lt) { return $lt * 0.98 }
    throw "判定档既无数值边界也无文案"
}

Write-Host "`n=== 1. 服务健康 ===" -ForegroundColor Cyan
$health = Get-Json "/api/health"
Check "status" $health.status "UP"

Write-Host "`n=== 2. 标准已入库（五类） ===" -ForegroundColor Cyan
$cats = Get-Json "/api/standards/categories"
Check "类别数" $cats.Count 5
$mw = $cats | Where-Object { $_.category -eq "MUNICIPAL_WATER" }
Check "市政供水管 维度数" $mw.dimCount 6
Check "市政供水管 细项数" $mw.itemCount 18
Check "市政供水管 pending" $mw.pending $false

$detail = Get-Json ("/api/standards/versions/" + $mw.id)
$weightSum = ($detail.dimensions | Measure-Object -Property weight -Sum).Sum
Check "维度权重合计" $weightSum 100
$itemTotal = ($detail.dimensions | ForEach-Object { $_.items.Count } | Measure-Object -Sum).Sum
Check "维度树里的细项合计" $itemTotal 18
$badLevels = @($detail.dimensions | ForEach-Object { $_.items } | Where-Object { $_.levels.Count -ne 4 })
Check "不是 4 档的细项数" $badLevels.Count 0
Check "一票否决条款数" $detail.vetoClauses.Count 4

Write-Host "`n=== 3. 台账与演示数据 ===" -ForegroundColor Cyan
$batches = Get-Json "/api/projects/2/batches"
$batchId = $batches[0].id
Check "批次管段数" $batches[0].segmentCount 8
Check "已提交管段数" $batches[0].submittedCount 6

$segs = Get-Json ("/api/segments?batchId=" + $batchId)
$levels = $segs | Where-Object { $_.levelCode } | Select-Object -ExpandProperty levelCode -Unique
foreach ($lv in @("IV", "III", "II", "I")) {
    Check ("出现过 " + $lv + " 级") ($levels -contains $lv) $true
}
$vetoSeg = $segs | Where-Object { $_.veto -eq $true } | Select-Object -First 1
Check "存在一票否决管段" ($null -ne $vetoSeg) $true
Check "未填报管段细项总数" ($segs | Where-Object { $_.status -ne "SUBMITTED" } | Select-Object -First 1).itemCount 18

Write-Host "`n=== 4. 一票否决：分数照算、判定强制 Ⅰ 级 ===" -ForegroundColor Cyan
$vr = Get-Json ("/api/segments/" + $vetoSeg.id + "/result?batchId=" + $batchId)
Check "否决标记" $vr.veto $true
Check "按分数应为" $vr.scoreLevelCode "II"
Check "最终判定" $vr.levelCode "I"
Check "命中否决条款数" $vr.vetoHits.Count 1

Write-Host "`n=== 5. 动态表单由标准驱动 ===" -ForegroundColor Cyan
$pending = $segs | Where-Object { $_.status -ne "SUBMITTED" } | Select-Object -First 1
$form = Get-Json ("/api/segments/" + $pending.id + "/form?batchId=" + $batchId)
Check "表单维度数" $form.standard.dimensions.Count 6
$firstItem = $form.standard.dimensions[0].items[0]
Check "首细项档位数" $firstItem.levels.Count 4
Check "首细项默认来源" $firstItem.defaultSource "MANUAL"

Write-Host "`n=== 6. 全部 4 档提交 → 100 分 / Ⅳ 级 ===" -ForegroundColor Cyan
$items = @()
foreach ($d in $form.standard.dimensions) {
    foreach ($it in $d.items) {
        $items += @{ code = $it.code; source = "MANUAL"; value = (Sample $it.levels[0] $it.unit); missing = $false }
    }
}
$r1 = Post-Json ("/api/segments/" + $pending.id + "/submit?batchId=" + $batchId) @{ items = $items }
Check "综合分" $r1.total 100
Check "判定" $r1.levelCode "IV"
Check "计分细项数" $r1.filledItems 18
Check "维度数" $r1.dims.Count 6

Write-Host "`n=== 7. 缺失值两条策略同时生效 ===" -ForegroundColor Cyan
$form2 = Get-Json ("/api/segments/" + $pending.id + "/form?batchId=" + $batchId)
$items2 = @()
foreach ($d in $form2.standard.dimensions) {
    foreach ($it in $d.items) {
        # MW-02 = 档案缺失类（SCORE_2）；MW-07 = 监测缺失类（EXCLUDE）；其余都取 4 档
        if ($it.code -eq "MW-02" -or $it.code -eq "MW-07") { continue }
        $items2 += @{ code = $it.code; source = "MANUAL"; value = (Sample $it.levels[0] $it.unit); missing = $false }
    }
}
$r2 = Post-Json ("/api/segments/" + $pending.id + "/submit?batchId=" + $batchId) @{ items = $items2 }
Check "计分细项数（18-1 剔除）" $r2.filledItems 17
$mw02 = $r2.items | Where-Object { $_.code -eq "MW-02" }
Check "MW-02 档案缺失保守分" $mw02.score 2
$mw07 = $r2.items | Where-Object { $_.code -eq "MW-07" }
Check "MW-07 监测缺失是否剔除" ($null -eq $mw07.score) $true
# D1 均分 (4+2+4)/3 = 3.333 → 83.3；其余维度 100
$expect = [Math]::Round(83.3 * 0.25 + 100 * 0.75, 1)
Check "综合分（权重归一化后仍为百分制）" $r2.total $expect
$d3 = $r2.dims | Where-Object { $_.code -eq "D3" }
Check "漏损维度有效权重" $d3.effectiveWeight 20
Check "漏损维度得分（剔除后仍 100）" $d3.score100 100

Write-Host "`n=== 8. 暂存不评分 ===" -ForegroundColor Cyan
$dr = Post-Json ("/api/segments/" + $pending.id + "/draft?batchId=" + $batchId) @{ items = @(@{ code = "MW-01"; source = "MANUAL"; value = "未发现淘汰管材" }) }
Check "草稿已保存" $dr.saved $true
Check "草稿不评分" $dr.scored $false

Write-Host ""
if ($script:fail -eq 0) {
    Write-Host ("全部通过：{0} 项断言" -f $script:pass) -ForegroundColor Green
    exit 0
} else {
    Write-Host ("存在失败：{0} 通过 / {1} 失败" -f $script:pass, $script:fail) -ForegroundColor Red
    exit 1
}
