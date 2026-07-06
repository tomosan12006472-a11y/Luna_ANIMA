# verify.ps1 — このrepoの検証バッテリー単一エントリポイント
#
# 使い方:
#   pwsh -File scripts/verify.ps1                     # フル検証(構文+契約+unittest)
#   pwsh -File scripts/verify.ps1 -Quick              # 構文+契約チェックのみ(sandbox安全・数秒)
#   pwsh -File scripts/verify.ps1 -PayloadBase HEAD~1 # フル+payload回帰(生成系を触った変更は必須)
#
# 終了コード: 0 = 全PASS / 1 = 失敗あり
# 「実装完了」とは、この script が exit 0 になること(詳細は AGENTS.md)。

param(
    [switch]$Quick,
    [string]$PayloadBase = ""
)

$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"

if (-not (Test-Path $py)) {
    Write-Host "[FAIL] .venv が見つかりません。setup_venv.bat で作成してください(pip/venv作成はClaude側の担当)。"
    exit 1
}

$failures = @()

function Invoke-Step {
    param([string]$Name, [scriptblock]$Body)
    Write-Host "=== $Name ==="
    & $Body
    if ($LASTEXITCODE -ne 0) {
        $script:failures += $Name
        Write-Host "[FAIL] $Name"
    } else {
        Write-Host "[PASS] $Name"
    }
}

Push-Location $repo
try {
    Invoke-Step "python syntax (compileall)" {
        & $py -m compileall -q app tools scripts
    }
    Invoke-Step "frontend js syntax" {
        node scripts/check_frontend_js.mjs
    }
    Invoke-Step "frontend contracts" {
        node scripts/check_frontend_contracts.mjs
    }
    Invoke-Step "static import tokens" {
        node scripts/check_static_import_tokens.mjs
    }

    if (-not $Quick) {
        Invoke-Step "unittest (tests/)" {
            & $py -m unittest discover -s tests -q
        }
    }

    if ($PayloadBase -ne "") {
        Invoke-Step "payload regression (base=$PayloadBase)" {
            & $py tools/payload_regression_check.py --base $PayloadBase
        }
    }
} finally {
    Pop-Location
}

Write-Host ""
if ($failures.Count -gt 0) {
    Write-Host ("VERIFY FAILED: " + ($failures -join ", "))
    exit 1
}
$mode = if ($Quick) { "quick" } else { "full" }
Write-Host "VERIFY OK ($mode$(if ($PayloadBase) { " + payload vs $PayloadBase" }))"
exit 0
