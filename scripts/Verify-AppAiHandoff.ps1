# MANUAL VERIFICATION GATE. Run from a clean checkout, not GitHub CI.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Archive,
    [string]$Python,
    [switch]$Preview
)
$ErrorActionPreference = 'Stop'
if (!$Python) { $Python = Join-Path $PSScriptRoot '..\.venv-xgb\Scripts\python.exe' }
$Archive = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Archive)
$Python = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Python)
$log = Join-Path ([IO.Path]::GetTempPath()) ("app-ai-gate-" + [guid]::NewGuid() + ".txt")
Write-Host "Evidence: $log"

function Write-Evidence([string]$Message) {
    Add-Content -LiteralPath $log -Value $Message -Encoding UTF8
    Write-Host $Message
}

function Get-GateRevision {
    $sha = git rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or !$sha) { throw 'Cannot read HEAD' }
    $changes = git status --porcelain
    if ($LASTEXITCODE -ne 0) { throw 'Cannot check working tree' }
    Write-Evidence "HEAD=$sha dirty=$([bool]$changes)"
    if ($changes -and !$Preview) { throw 'Clean checkout required' }
    return $sha
}

$oldZip = $env:APP_AI_ZIP
Push-Location (Join-Path $PSScriptRoot '..')
try {
    Write-Evidence "MANUAL VERIFICATION GATE | UTC=$([DateTime]::UtcNow.ToString('o')) preview=$Preview"
    $head = Get-GateRevision
    $env:APP_AI_ZIP = $Archive
    if ($env:PYTEST_ADDOPTS) { throw 'Clear PYTEST_ADDOPTS before verification' }
    Write-Evidence "Interpreter=$Python"
    $check = @'
import os, sys
from pathlib import Path
print(sys.executable, sys.version)
if sys.version_info[:3] != (3, 11, 9) or not __debug__:
    sys.exit('Expected Python 3.11.9 without optimization')
sys.path.insert(0, 'tests/api')
from ai_handoff import _snapshot
from hashlib import sha256
with _snapshot(Path(os.environ['APP_AI_ZIP'])) as snapshot:
    print('ZIP SHA256=' + sha256(snapshot.getbuffer()).hexdigest())
'@
    $output = $check | & $Python -
    $code = $LASTEXITCODE
    Write-Evidence ($output -join [Environment]::NewLine)
    Write-Evidence "preflight exit=$code"
    if ($code -ne 0) { throw 'Python or ZIP preflight failed' }

    $targets = [ordered]@{
        'check_ai_metadata.py' = 19
        'check_ai_zip_security.py' = 21
        'check_ai_zip.py' = 18
    }
    foreach ($target in $targets.Keys) {
        $arguments = @('-m','pytest',"tests/api/$target",'-q','-s','--tb=short','-x')
        Write-Evidence ("& '$Python' " + ($arguments -join ' '))
        $output = & $Python @arguments
        $code = $LASTEXITCODE
        # Retain summaries only, never request bodies or tracebacks.
        $summary = $output | Where-Object { $_ -match '^(\d+ (passed|failed|skipped|error)|[.]*((raw|prepared) \d+ max delta|WinError 1314))' }
        Write-Evidence ($summary -join [Environment]::NewLine)
        Write-Evidence "exit=$code"
        if ($code -ne 0 -or !($summary -match "^$($targets[$target]) passed\b") -or
            ($summary -match '\d+ (skipped|xfailed|xpassed|deselected)')) {
            throw "Incomplete or failed target $target"
        }
    }
    if ((Get-GateRevision) -ne $head) { throw 'HEAD changed during verification' }
    if ($Preview) { Write-Evidence 'PREVIEW ONLY - no committed acceptance' }
    else { Write-Evidence "PASS committed HEAD=$head" }
}
catch {
    Write-Evidence 'FAIL - verification stopped'
    throw
}
finally {
    $env:APP_AI_ZIP = $oldZip
    Pop-Location
}
