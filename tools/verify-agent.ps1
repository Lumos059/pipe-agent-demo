# ============================================================================
# 智能体验收脚本（对着真实服务的 HTTP 断言）
# 覆盖：引导填报 / 中途插问 / 否决优先 / 断点续录 / 报告 / 播报 / 比对 / 待办 / 历史
# 前置：Java 后端 18080 + 智能体服务 8000 已启动
# 用法： powershell -ExecutionPolicy Bypass -File tools\verify-agent.ps1
# 说明：脚本会真实写入演示数据（提交评分），建议在服务重启后跑，数据最干净。
# ============================================================================
param([string]$Base = "http://127.0.0.1:8000")

$script:pass = 0
$script:fail = 0
$script:sid = $null

function Check($name, $cond, $detail = "") {
    if ($cond) { $script:pass++; Write-Host ("  [PASS] " + $name) -ForegroundColor Green }
    else { $script:fail++; Write-Host ("  [FAIL] " + $name + " " + $detail) -ForegroundColor Red }
}

# 服务端返回 application/json 未带 charset，老版 PowerShell 会按 Latin-1 解，统一还原
function Decode($resp) {
    $raw = [System.Text.Encoding]::GetEncoding(28591).GetBytes($resp.Content)
    return [System.Text.Encoding]::UTF8.GetString($raw)
}

function PostJson($path, $obj) {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Compress -Depth 8))
    $resp = Invoke-WebRequest -Uri ($Base + $path) -Method Post -Body $bytes `
        -ContentType "application/json; charset=utf-8" -UseBasicParsing -TimeoutSec 40
    return (Decode $resp) | ConvertFrom-Json
}

function GetJson($path) {
    $resp = Invoke-WebRequest -Uri ($Base + $path) -UseBasicParsing -TimeoutSec 20
    return (Decode $resp) | ConvertFrom-Json
}

function Say($text, [switch]$Quiet) {
    $r = PostJson "/api/chat" @{ session_id = $script:sid; text = $text }
    $script:sid = $r.session_id
    if (-not $Quiet) {
        Write-Host ("  我 > " + $text) -ForegroundColor Yellow
        Write-Host ("  AI > " + ($r.reply -replace "`r?`n", "`n        ")) -ForegroundColor Gray
    }
    return $r
}

Write-Host "`n=== 0. 开场白 ===" -ForegroundColor Cyan
$null = PostJson "/api/reset" @{}
$g = Say ""
Check "开场白提到开始填报" ($g.reply -like "*开始填报*")
Check "开场白给了入口按钮" (@($g.options).Count -ge 3)

Write-Host "`n=== 1. 引导填报：选管段 → 逐项 → 出分 ===" -ForegroundColor Cyan
$r = Say "我的待办"
$pendingCount = 0
if ($r.reply -match "待录 (\d+)") { $pendingCount = [int]$Matches[1] }
Check "待办能读到待录数" ($r.reply -like "*待录*")

$r = Say "开始填报"
Check "进入选管段" ($r.step -eq "S1_PICK_SEGMENT") ("实际 " + $r.step)
$opts = @($r.options)
Check "列出了可填报管段" ($opts.Count -ge 1)

$r = Say ($opts[0].value)
Check "进入逐项填报" ($r.step -eq "S2_FILL") ("实际 " + $r.step)
Check "任务卡细项 18 项" ($r.card.total -eq 18) ("实际 " + $r.card.total)

$r = Say "4"
Check "答一档后进度 +1" ($r.card.done -eq 1)

Write-Host "`n  --- 中途插问标准，验证任务不丢 ---" -ForegroundColor Magenta
$r = Say "漏损率标准是多少"
Check "回答带判定线" ($r.reply -like "*判定线*")
Check "回答带依据条款" ($r.reply -like "*CJJ 92-2016*")
Check "答题后仍停在填报" ($r.step -eq "S2_FILL")
Check "答题后进度没丢" ($r.card.done -eq 1)

$r = Say "跳过"
Check "跳过也算已处理" ($r.card.done -eq 2)

Write-Host "`n  --- 剩余细项按 4 级填完 ---" -ForegroundColor Magenta
$guard = 0
while ($r.step -eq "S2_FILL" -and $guard -lt 40) { $r = Say "4" -Quiet; $guard++ }
Check "填完进入待提交" ($r.step -eq "S3_SUBMIT") ("实际 " + $r.step)
Check "18 项全部已录" ($r.card.done -eq 18)

$r = Say "提交并评分"
Check "出分成功" ($r.step -eq "S4_DONE") ("实际 " + $r.step)
Check "任务卡回填分数" ($null -ne $r.card.score)
Write-Host ("  本次得分：" + $r.card.score + " / " + $r.card.level + " 级") -ForegroundColor Cyan

Write-Host "`n=== 2. 一票否决优先于分数 ===" -ForegroundColor Cyan
$r = Say "开始填报"
if (@($r.options).Count -gt 0) {
    $r = Say (@($r.options)[0].value)
    $r = Say "1"
    $guard = 0
    while ($r.step -eq "S2_FILL" -and $guard -lt 40) { $r = Say "4" -Quiet; $guard++ }
    $r = Say "提交并评分"
    Check "最终判定 Ⅰ 级" ($r.card.level -eq "I")
    Check "命中一票否决" ($r.card.veto -eq $true)
    Check "回复解释了否决优先" ($r.reply -like "*一票否决*")
} else {
    Write-Host "  跳过（本批次已无待录管段）" -ForegroundColor DarkGray
}

Write-Host "`n=== 3. 报告生成 + 播报 ===" -ForegroundColor Cyan
$r = Say "生成项目报告"
Check "返回报告卡片" ($null -ne $r.report)
Check "报告编号规范" ($r.report.reportNo -like "RPT-PRJ-*")
Check "结论含分数与等级" (($null -ne $r.report.score) -and ($null -ne $r.report.levelCode))
Check "报告带播报稿" ($r.speak.Length -gt 20)
Check "报告可跳完整页" ($r.report.url -like "/reports/project*")
Check "报告含重点问题" (@($r.report.issues).Count -ge 1)

$r = Say "播报报告"
Check "播报标记 autoSpeak" ($r.autoSpeak -eq $true)
Check "播报稿非空" ($r.speak.Length -gt 20)
Write-Host ("  播报稿：" + $r.speak.Substring(0, [Math]::Min(60, $r.speak.Length)) + "…") -ForegroundColor DarkGray

$r = Say "生成管段报告"
Check "返回管段报告" ($r.report.kind -eq "SEGMENT")
Check "管段报告可跳转" ($r.report.url -like "/segments/*/result")

Write-Host "`n=== 4. 批次比对 / 待办 / 台账 ===" -ForegroundColor Cyan
$r = Say "看批次比对"
Check "比对返回 8 行" (@($r.compare.rows).Count -eq 8) ("实际 " + @($r.compare.rows).Count)
$types = ($r.compare.rows | ForEach-Object { $_.type }) -join ","
Check "标注了新增管段" ($types -like "*新增*")
Check "标注了未变化管段" ($types -like "*未变化*")
Write-Host ("  类型分布：" + $types) -ForegroundColor DarkGray

$r = Say "台账概览"
Check "台账给出四级分布" ($r.reply -like "*Ⅳ*")

Write-Host "`n=== 5. 历史记录 ===" -ForegroundColor Cyan
$hist = GetJson "/api/sessions"
Check "历史会话已落库" (@($hist).Count -ge 1)
$first = $hist[0]
Check "会话有自动标题" (-not [string]::IsNullOrWhiteSpace($first.title))
Check "会话消息数 > 1" ($first.message_count -gt 1)
$detail = GetJson ("/api/sessions/" + $first.id)
Check "历史消息可回看" (@($detail.messages).Count -ge 2)
Check "消息带意图标签" (-not [string]::IsNullOrWhiteSpace($detail.messages[-1].intent))
$caps = GetJson "/api/capabilities"
Check "能力清单接口可用" (@($caps.groups).Count -ge 3)

Write-Host "`n=== 6. 自然语言录入 / 模糊提问兜底 ===" -ForegroundColor Cyan
$r = Say "帮我录一下 S007 的漏损率 12.5"
Check "自然语言录入生效" ($r.reply -like "*漏损率*") ("实际：" + ($r.reply -split "`n")[0])
$r = Say "S007 的结构性状况填成 2 级"
Check "按档位录入定性细项" ($r.reply -like "*结构性状况*")
$r = Say "剩下的都按 4 级"
Check "批量按档位填充" ($r.reply -like "*已按 4 级*")

$r = Say "余氯多少算达标"
Check "口语指标映射到标准细项" ($r.reply -like "*游离氯*")
$r = Say "去年比今年怎么样"
Check "口语触发批次比对" ($r.reply -like "*B-2025*")
$r = Say "你们能接 GIS 吗"
Check "答不了时不装懂" ($r.reply -like "*不编不猜*")

Write-Host "`n=== 7. 健壮性：未识别输入不能报错 ===" -ForegroundColor Cyan
foreach ($t in @("你好", "在吗", "随便聊聊", "你们能接 GIS 吗")) {
    $r = Say $t -Quiet
    Check ("「" + $t + "」有可读回复") (-not [string]::IsNullOrWhiteSpace($r.reply))
}

Write-Host "`n=== 8. 「下一步该干什么」必须按状态给具体动作 ===" -ForegroundColor Cyan
foreach ($t in @("下一步该干什么", "接下来做什么", "然后呢")) {
    $r = Say $t -Quiet
    Check ("「" + $t + "」有具体建议") (($r.reply -like "*下一步*") -or ($r.reply -like "*当前*") -or ($r.reply -like "*进度*"))
}
$r = Say "开始填报"
if (@($r.options).Count -gt 0) {
    $r = Say (@($r.options)[0].value)
    $r = Say "4" -Quiet
    $r = Say "下一步该干什么" -Quiet
    Check "填报中问下一步会指出当前项" ($r.reply -like "*第*项*" -or $r.reply -like "*【*")
} else {
    Write-Host "  跳过（无待录管段）" -ForegroundColor DarkGray
}

Write-Host "`n=== 9. 口语宽容度（这几句以前全掉兜底） ===" -ForegroundColor Cyan
$r = Say "S005 那根怎么样" -Quiet
Check "问某根管能给出该管报告" ($r.reply -like "*RPT-SEG*")
$r = Say "这东西能帮我干啥" -Quiet
Check "问能干啥给能力清单" (@($r.options).Count -ge 3)
$r = Say "你是谁" -Quiet
Check "自我介绍" ($r.reply -like "*助手*")

$r = Say "开始填报"
if (@($r.options).Count -gt 0) {
    $r = Say (@($r.options)[0].value) -Quiet
    Check "任务卡显示维度权重（不是“—”）" (-not ($r.reply -like "*权重 —%*"))
    $r = Say "这一项我需要填写什么" -Quiet
    Check "填报中问填什么→解释四档" (($r.reply -like "*分 =*") -and ($r.reply -like "*当前项*"))
    $r = Say "这一项怎么判断" -Quiet
    Check "问怎么判断→给线上/现场手段" (($r.reply -like "*现场怎么判*") -or ($r.reply -like "*线上怎么取*"))
}

Write-Host "`n=== 10. 对话式提问走模型（不能被命令分支吃掉） ===" -ForegroundColor Cyan
$r = Say "帮我看看这个项目现在什么水平" -Quiet
Check "长句不当成“看进度”" (-not ($r.reply -like "*没有进行中的填报任务*")) ("实际：" + ($r.reply -split "`n")[0])
Check "长句有实质回答" ($r.reply.Length -gt 60)
$r = Say "为什么 S005 得分这么低" -Quiet
Check "能解释指定管段为什么低" (($r.reply -like "*S005*") -and ($r.reply.Length -gt 60))
$r = Say "如果我是领导，你会怎么跟我汇报" -Quiet
Check "能给出汇报思路" ($r.reply.Length -gt 60)
$r = Say "我的待办" -Quiet
Check "短命令仍走规则（秒回待办）" ($r.reply -like "*待录*")

Write-Host ""
if ($script:fail -eq 0) {
    Write-Host ("全部通过：{0} 项断言" -f $script:pass) -ForegroundColor Green
    exit 0
} else {
    Write-Host ("存在失败：{0} 通过 / {1} 失败" -f $script:pass, $script:fail) -ForegroundColor Red
    exit 1
}
