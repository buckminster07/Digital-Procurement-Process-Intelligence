$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$stateFile = Join-Path $projectRoot '.runtime/processes.json'
if (-not (Test-Path -LiteralPath $stateFile)) { Write-Output 'No recorded services.'; exit }
$services = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
foreach ($service in $services.PSObject.Properties) {
    $record = $service.Value
    $process = Get-Process -Id $record.id -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.ToUniversalTime().Ticks -eq ([datetime]$record.started).ToUniversalTime().Ticks) {
        Stop-Process -Id $process.Id
        Write-Output "Stopped $($service.Name)"
    }
}
