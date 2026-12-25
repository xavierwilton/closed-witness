# Grace 每日全量验收 —— Windows 计划任务入口
#
# 为什么不用豆包定时任务：那一层的运行环境是云电脑，看不到本机
# C:\Users\Administrator\Grace_Chess。它每天只会报「路径不存在」。
# 这个脚本跑在本机，python、git、工作区都在，失败记录一定落盘。
#
# 它只做三件事：跑、记录、留现场。不做任何修复 —— 归因是人的活。
# 想让它自己改代码，等于把「判据」和「被验对象」交给同一只手。

$ErrorActionPreference = "Continue"
chcp 65001 > $null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"

$Root  = "C:\Users\Administrator\Grace_Chess\logic0"
$Docs  = "C:\Users\Administrator\Grace_Chess\docs"
$Tsv   = Join-Path $Docs "AUTOCHECK.tsv"
$Inc   = Join-Path $Docs "AUTOCHECK_INCIDENTS.md"
$Stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
$Utf8  = New-Object System.Text.UTF8Encoding($false)

Set-Location -LiteralPath $Root

# ---------- 1) 全量验收 ----------
$out  = (& py -3.12 run_all.py 2>&1 | Out-String)
$code = $LASTEXITCODE
$joined = [string]$out

# ---------- 2) 指纹 ----------
$fz   = (& py -3.12 freeze.py 2>&1 | Out-String)
$head = (& git rev-parse --short HEAD 2>&1 | Out-String).Trim()
if ($head -notmatch '^[0-9a-f]{6,}$') { $head = "nogit" }

$sha = ""; $bytes = ""
foreach ($l in ([string]$fz -split "`r?`n")) {
    if ($l -match 'engine\.py\s+(\d+)\s+B\s+([0-9A-Fa-f]{16})') {
        $bytes = $Matches[1]; $sha = $Matches[2]; break
    }
}

# ---------- 3) 判定 ----------
$result = "通过"
if ($code -ne 0) {
    $result = "失败"
    # 未提交改动不是缺陷，是「还没落盘」。单列一类，别和真失败混。
    if ($joined -match '未提交改动') { $result = "待提交" }
}

$failed = ""
# 只在真失败时列脚本名。「待提交」时 freeze.py 也会红，但那是「还没落盘」，
# 写进失败列会让人以为验收挂了 —— 两件事必须分开显示。
if ($result -eq "失败") {
    foreach ($l in ($joined -split "`r?`n")) {
        if ($l -match '❌\s*(\S+\.py|freeze\.py)') {
            $name = $Matches[1]
            if ($failed -notlike "*$name*") { $failed += "$name;" }
        }
    }
}

# ---------- 4) 追加一行 ----------
if (-not (Test-Path -LiteralPath $Tsv)) {
    [System.IO.File]::WriteAllText($Tsv,
        "时间`t结果`trun_all`tengine_sha`tengine_bytes`tHEAD`t失败脚本`t备注`r`n", $Utf8)
}
$line = "$Stamp`t$result`texit=$code`t$sha`t$bytes`t$head`t$failed`t`r`n"
[System.IO.File]::AppendAllText($Tsv, $line, $Utf8)

# ---------- 5) 真失败留现场 ----------
if ($result -eq "失败") {
    $logDir = Join-Path $Docs "autocheck_logs"
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $safe = ($Stamp -replace '[: ]', '-')
    $logPath = Join-Path $logDir "$safe.log"
    [System.IO.File]::WriteAllText($logPath, $joined, $Utf8)

    $prevSame = ""
    if (Test-Path -LiteralPath $Inc) {
        $prev = [System.IO.File]::ReadAllText($Inc)
        if ($prev -match "失败脚本：$([regex]::Escape($failed))") {
            $prevSame = "`r`n> ⚠ 重复失败：上一份记录里也是同一组脚本。需人判断。`r`n"
        }
    }

    $entry = @"

## $Stamp   HEAD=$head

- run_all exit=$code
- 失败脚本：$failed
- 现场日志：docs/autocheck_logs/$safe.log
- 归因（待填）：此处由人在下次对话时判定，脚本不猜。
$prevSame
``````
$joined
``````

"@
    [System.IO.File]::AppendAllText($Inc, $entry, $Utf8)
}

# ---------- 6) 输出 ----------
Write-Output "Grace 验收 $Stamp  ->  $result  (exit=$code, engine=$sha/$bytes B, HEAD=$head)"
if ($failed) { Write-Output "失败脚本：$failed" }
exit $code