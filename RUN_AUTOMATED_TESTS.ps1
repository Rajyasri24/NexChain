# Run from the NexChain root with Docker Desktop running.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$project = 'nexchain-test'
$compose = 'compose.test.yml'
New-Item -ItemType Directory -Force test-reports | Out-Null
$results = [ordered]@{}
function Invoke-TestSuite([string]$Name, [string[]]$Arguments) {
    Write-Host "`n=== $Name ===" -ForegroundColor Cyan
    & docker compose -p $project -f $compose @Arguments
    $results[$Name] = $LASTEXITCODE
}
& docker info | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop first.' }
# Only remove the isolated test project; never touch the normal app or its named database volume.
& docker compose -p $project -f $compose down --remove-orphans
if ($LASTEXITCODE -ne 0) { throw 'Could not reset the isolated test project.' }
try {
    Invoke-TestSuite 'Backend Pytest' @('run','--build','--rm','--no-deps','backend-tests')
    Invoke-TestSuite 'Frontend unit/component tests and build' @('run','--build','--rm','--no-deps','frontend-tests')
    Invoke-TestSuite 'Browser environment startup' @('up','-d','--build','backend','frontend')
    if ($results['Browser environment startup'] -eq 0) {
        Invoke-TestSuite 'Playwright browser tests' @('run','--build','--rm','--no-deps','browser')
    } else { $results['Playwright browser tests'] = 125 }
} finally {
    & docker compose -p $project -f $compose logs --no-color backend frontend | Out-File -Encoding utf8 test-reports/browser-services.log
    & docker compose -p $project -f $compose down --remove-orphans
    $results | ConvertTo-Json | Set-Content -Encoding utf8 test-reports/suite-exit-codes.json
}
$results.GetEnumerator() | Format-Table -AutoSize
Write-Host 'Reports are in test-reports.'
if (@($results.Values | Where-Object { $_ -ne 0 }).Count -gt 0) { exit 1 }
